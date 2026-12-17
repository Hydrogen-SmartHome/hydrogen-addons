"""Proxmox VE: status, CPU and memory of every VM and container, with start and shut down.

Uses an API token, never a password. Proxmox uses its own certificate authority, so the
certificate is trusted on first contact and pinned: if it changes, the token isn't sent.

Environment:
    PVE_HOST     host or IP, optionally with :port (default port 8006)
    PVE_TOKEN    API token as USER@REALM!NAME=SECRET
    PVE_POLL     seconds between reads (default 15)
"""
from __future__ import annotations

import hashlib
import http.client
import json
import logging
import os
import re
import socket
import ssl
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

NAME = "proxmox"
PINS = Path.home() / ".config" / "hydrogen" / "proxmox"
TOKEN = re.compile(r"^[^@\s]+@[^!\s]+![^=\s]+=[0-9a-fA-F-]{36}$")


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def split_host(host: str) -> Tuple[str, int]:
    if host.count(":") == 1:
        h, p = host.split(":")
        return h, int(p)
    return host, 8006


def guest_uid(g: Dict[str, Any]) -> str:
    return f"{g['type']}_{g['vmid']}"


def guest_state(g: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """cluster/resources entry -> switch state and attributes."""
    running = g.get("status") == "running"
    maxmem = g.get("maxmem") or 0
    return ("on" if running else "off"), {
        "status": g.get("status"),
        "node": g.get("node"),
        "cpu_percent": round((g.get("cpu") or 0) * 100, 1) if running else 0,
        "memory_percent": round(100 * (g.get("mem") or 0) / maxmem, 1) if running and maxmem else 0,
        "memory_gb": round((g.get("mem") or 0) / 2**30, 2) if running else 0,
        "uptime_h": round((g.get("uptime") or 0) / 3600, 1),
    }


class Client:
    def __init__(self, host: str, token: str, pin: Path) -> None:
        self.host, self.port = split_host(host)
        self.token, self.pin = token, pin

    def _context(self) -> ssl.SSLContext:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE  # we check the pinned fingerprint ourselves, before sending anything
        return ctx

    def request(self, method: str, path: str) -> Any:
        conn = http.client.HTTPSConnection(self.host, self.port, timeout=10, context=self._context())
        try:
            conn.connect()
            digest = hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest()
            self.check_pin(digest)
            conn.request(method, "/api2/json" + path, headers={"Authorization": f"PVEAPIToken={self.token}"})
            res = conn.getresponse()
            body = res.read()
            if res.status == 401:
                raise PermissionError("Proxmox refused the API token")
            if res.status >= 400:
                raise RuntimeError(f"Proxmox said {res.status}: {body[:200].decode(errors='replace')}")
            return json.loads(body).get("data")
        finally:
            conn.close()

    def check_pin(self, digest: str) -> None:
        try:
            with self.pin.open("x") as f:
                f.write(digest)
            logging.info("trusted Proxmox certificate %s… (saved in %s)", digest[:16], self.pin)
        except FileExistsError:
            if self.pin.read_text().strip() != digest:
                raise ssl.SSLError(f"Proxmox certificate changed; verify the server, then delete {self.pin}")


class Bridge:
    def __init__(self, hub, client: Client) -> None:
        self.hub, self.client = hub, client
        self.guests: Dict[str, Dict[str, Any]] = {}
        self.nodes: List[str] = []

    def poll(self) -> None:
        try:
            res = self.client.request("GET", "/cluster/resources")
        except (OSError, ssl.SSLError, PermissionError, RuntimeError, ValueError) as e:
            logging.warning("%s", e)
            for uid in [*self.guests, *[f"node_{n}_{m}" for n in self.nodes for m in ("cpu", "memory")]]:
                self.hub.set_state(uid, "unavailable")
            return
        guests = {guest_uid(g): g for g in res if g.get("type") in ("qemu", "lxc") and not g.get("template")}
        nodes = [r for r in res if r.get("type") == "node"]
        if set(guests) != set(self.guests) or [n["node"] for n in nodes] != self.nodes:
            self.announce(guests, nodes)
        self.guests = guests
        for uid, g in guests.items():
            state, attrs = guest_state(g)
            self.hub.set_state(uid, state, attrs)
        for n in nodes:
            k = slug(n["node"])
            online = n.get("status") == "online"
            self.hub.set_state(f"node_{k}_cpu", round((n.get("cpu") or 0) * 100, 1) if online else "unavailable")
            mem = 100 * (n.get("mem") or 0) / (n.get("maxmem") or 1)
            self.hub.set_state(f"node_{k}_memory", round(mem, 1) if online else "unavailable")

    def announce(self, guests: Dict[str, Dict[str, Any]], nodes: List[Dict[str, Any]]) -> None:
        from hydrogen_sdk import Device, Entity

        for n in nodes:
            k = slug(n["node"])
            self.hub.announce(Device(f"node_{k}", n["node"], manufacturer="Proxmox", model="Proxmox VE node"), [
                Entity(f"node_{k}_cpu", "sensor", f"{n['node']} CPU", unit="%"),
                Entity(f"node_{k}_memory", "sensor", f"{n['node']} memory", unit="%"),
            ])
        for uid, g in guests.items():
            label = g.get("name") or f"{g['type']} {g['vmid']}"
            kind = "Virtual machine" if g["type"] == "qemu" else "Container"
            self.hub.announce(Device(uid, label, manufacturer="Proxmox", model=f"{kind} {g['vmid']}"),
                              [Entity(uid, "switch", label, icon="server")])
        for gone in set(self.guests) - set(guests):
            self.hub.remove_device(gone)
        self.nodes = [n["node"] for n in nodes]

    def command(self, cmd) -> None:
        g = self.guests.get(cmd.unique_id)
        if not g:
            raise ValueError("unknown VM or container")
        action = {"turn_on": "start", "turn_off": "shutdown"}.get(cmd.service)
        if not action:
            raise ValueError(f"{cmd.service} is not supported")
        self.client.request("POST", f"/nodes/{g['node']}/{g['type']}/{g['vmid']}/status/{action}")
        threading.Timer(3, self.poll).start()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s proxmox: %(message)s")
    from hydrogen_sdk import Integration

    host, token = os.environ.get("PVE_HOST", "").strip(), os.environ.get("PVE_TOKEN", "").strip()
    if not host or not TOKEN.match(token):
        raise SystemExit("PVE_HOST and PVE_TOKEN (USER@REALM!NAME=SECRET) are required")
    PINS.mkdir(mode=0o700, parents=True, exist_ok=True)
    client = Client(host, token, PINS / (slug(host) + ".sha256"))
    hub = Integration.from_env(NAME)
    bridge = Bridge(hub, client)
    lock = threading.Lock()
    inner = bridge.poll

    def poll() -> None:
        with lock:
            inner()

    bridge.poll = poll  # type: ignore[method-assign]
    hub.on_command(bridge.command)
    hub.connect()
    interval = max(5.0, float(os.environ.get("PVE_POLL") or 15))
    while True:
        poll()
        time.sleep(interval)


if __name__ == "__main__":
    main()
