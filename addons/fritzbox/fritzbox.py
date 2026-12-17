"""FRITZ!Box: who's home, internet status and speed, guest Wi-Fi, FRITZ!DECT and calls.

Talks to the box over its local APIs only:
- UPnP IGD (no login): internet connection and current up/down rates
- TR-064 (login): connected devices, guest Wi-Fi
- AHA HTTP interface (login): FRITZ!DECT plugs, thermostats, temperature sensors
- call monitor on TCP 1012 (enable once by dialling #96*5* on a connected phone)

Environment:
    FRITZ_HOST      default fritz.box
    FRITZ_USER      FRITZ!Box user (needs "Smart Home" and "FRITZ!Box settings" rights)
    FRITZ_PASSWORD
    FRITZ_TRACK     comma-separated device names or MAC addresses to show as home/away
    FRITZ_POLL      seconds between polls (default 10)
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

NAME = "fritzbox"
SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"

# ---------------------------------------------------------------- pure helpers


def envelope(service: str, action: str, args: Dict[str, Any]) -> bytes:
    body = "".join(f"<{k}>{_xml_escape(str(v))}</{k}>" for k, v in args.items())
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        f'<s:Envelope xmlns:s="{SOAP_NS}" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        f'<s:Body><u:{action} xmlns:u="{service}">{body}</u:{action}></s:Body></s:Envelope>'
    ).encode()


def _xml_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def soap_values(xml: bytes) -> Dict[str, str]:
    """All <NewX> values of a SOAP response, without the New prefix."""
    out: Dict[str, str] = {}
    for el in ET.fromstring(xml).iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag.startswith("New"):
            out[tag[3:]] = el.text or ""
    return out


def parse_hosts(xml: bytes) -> List[Dict[str, Any]]:
    """The X_AVM-DE_GetHostListPath document."""
    hosts = []
    for item in ET.fromstring(xml).iter("Item"):
        get = lambda k: (item.findtext(k) or "").strip()
        hosts.append({
            "name": get("HostName"),
            "mac": get("MACAddress").lower(),
            "ip": get("IPAddress"),
            "active": get("Active") == "1",
            "interface": get("InterfaceType"),
        })
    return hosts


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_") or "device"


def match_tracked(hosts: List[Dict[str, Any]], tracked: List[str]) -> Dict[str, bool]:
    """tracked name/MAC -> home. A name matches any host with that name (phones can have several entries)."""
    out = {}
    for t in tracked:
        key = t.strip().lower()
        if not key:
            continue
        found = [h for h in hosts if h["mac"] == key or h["name"].lower() == key]
        out[t.strip()] = any(h["active"] for h in found)
    return out


def login_response(challenge: str, password: str) -> str:
    """Answer the AHA login challenge: PBKDF2 (FRITZ!OS 7.24+) or MD5 fallback."""
    if challenge.startswith("2$"):
        _, iter1, salt1, iter2, salt2 = challenge.split("$")
        h1 = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt1), int(iter1))
        h2 = hashlib.pbkdf2_hmac("sha256", h1, bytes.fromhex(salt2), int(iter2))
        return f"{salt2}${h2.hex()}"
    md5 = hashlib.md5(f"{challenge}-{password}".encode("utf-16-le")).hexdigest()
    return f"{challenge}-{md5}"


# AHA function bits.
BIT_THERMOSTAT, BIT_ENERGY, BIT_TEMPERATURE, BIT_SWITCH, BIT_BLIND = 1 << 6, 1 << 7, 1 << 8, 1 << 9, 1 << 18


def hkr_to_celsius(v: Optional[str]) -> Tuple[Optional[float], Optional[str]]:
    """Thermostat set point: 16..56 half degrees, 253 = off, 254 = on (max)."""
    if v is None or v == "":
        return None, None
    n = int(v)
    if n == 253:
        return None, "off"
    if n == 254:
        return 28.0, "heat"
    return n / 2, "heat"


def celsius_to_hkr(t: float) -> int:
    return max(16, min(56, round(float(t) * 2)))


def parse_aha(xml: bytes) -> List[Dict[str, Any]]:
    """getdevicelistinfos -> plain dicts. Groups are skipped."""
    out = []
    for d in ET.fromstring(xml).findall("device"):
        bits = int(d.get("functionbitmask") or 0)
        dev: Dict[str, Any] = {
            "ain": (d.get("identifier") or "").replace(" ", ""),
            "name": d.findtext("name") or "FRITZ!DECT",
            "model": d.get("productname"),
            "fw": d.get("fwversion"),
            "present": d.findtext("present") == "1",
            "bits": bits,
        }
        if bits & BIT_SWITCH:
            dev["switch"] = d.findtext("switch/state") == "1"
        if bits & BIT_ENERGY:
            p = d.findtext("powermeter/power")
            e = d.findtext("powermeter/energy")
            dev["power_w"] = int(p) / 1000 if p else None
            dev["energy_kwh"] = int(e) / 1000 if e else None
        if bits & BIT_TEMPERATURE:
            c = d.findtext("temperature/celsius")
            o = d.findtext("temperature/offset") or "0"
            dev["temperature"] = (int(c) + int(o)) / 10 if c else None
        if bits & BIT_THERMOSTAT:
            ist = d.findtext("hkr/tist")
            dev["current"] = int(ist) / 2 if ist and int(ist) < 253 else None
            dev["target"], dev["mode"] = hkr_to_celsius(d.findtext("hkr/tsoll"))
            dev["battery"] = int(d.findtext("hkr/battery") or 0) or None
        out.append(dev)
    return out


def parse_call(line: str) -> Optional[Dict[str, str]]:
    """Call monitor line -> event. Formats:
    date;RING;id;caller;callee;line;   date;CALL;id;ext;caller;callee;line;
    date;CONNECT;id;ext;number;        date;DISCONNECT;id;seconds;"""
    parts = line.strip().split(";")
    if len(parts) < 3:
        return None
    kind = parts[1]
    if kind == "RING" and len(parts) >= 5:
        return {"event": "ring", "id": parts[2], "number": parts[3] or "unknown", "to": parts[4]}
    if kind == "CALL" and len(parts) >= 6:
        return {"event": "call", "id": parts[2], "number": parts[5], "from": parts[4]}
    if kind == "CONNECT" and len(parts) >= 5:
        return {"event": "connect", "id": parts[2], "number": parts[4]}
    if kind == "DISCONNECT":
        return {"event": "disconnect", "id": parts[2], "seconds": parts[3] if len(parts) > 3 else "0"}
    return None


# ---------------------------------------------------------------- box access


class Box:
    def __init__(self, host: str, user: str, password: str) -> None:
        self.host, self.user, self.password = host, user, password
        self.base = f"http://{host}:49000"
        mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
        mgr.add_password(None, self.base, user, password)
        self.auth = urllib.request.build_opener(urllib.request.HTTPDigestAuthHandler(mgr))
        self.plain = urllib.request.build_opener()
        self.sid: Optional[str] = None

    def soap(self, path: str, service: str, action: str, args: Optional[Dict[str, Any]] = None, auth: bool = True) -> Dict[str, str]:
        req = urllib.request.Request(self.base + path, data=envelope(service, action, args or {}), headers={
            "Content-Type": 'text/xml; charset="utf-8"', "SoapAction": f"{service}#{action}"})
        with (self.auth if auth else self.plain).open(req, timeout=6) as r:
            return soap_values(r.read())

    # no login needed
    def internet(self) -> Dict[str, Any]:
        st = self.soap("/igdupnp/control/WANIPConn1", "urn:schemas-upnp-org:service:WANIPConnection:1", "GetStatusInfo", auth=False)
        rates = self.soap("/igdupnp/control/WANCommonIFC1", "urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1", "GetAddonInfos", auth=False)
        return {
            "online": st.get("ConnectionStatus") == "Connected",
            "uptime": int(st.get("Uptime") or 0),
            "down_mbit": round(int(rates.get("ByteReceiveRate") or 0) * 8 / 1e6, 2),
            "up_mbit": round(int(rates.get("ByteSendRate") or 0) * 8 / 1e6, 2),
        }

    def hosts(self) -> List[Dict[str, Any]]:
        path = self.soap("/upnp/control/hosts", "urn:dslforum-org:service:Hosts:1", "X_AVM-DE_GetHostListPath")["X_AVM-DE_HostListPath"]
        with self.plain.open(self.base + path, timeout=8) as r:
            return parse_hosts(r.read())

    def guest_wifi(self) -> Dict[str, str]:
        return self.soap("/upnp/control/wlanconfig3", "urn:dslforum-org:service:WLANConfiguration:3", "GetInfo")

    def set_guest_wifi(self, on: bool) -> None:
        self.soap("/upnp/control/wlanconfig3", "urn:dslforum-org:service:WLANConfiguration:3", "SetEnable", {"NewEnable": int(on)})

    # AHA
    def _login(self) -> str:
        with self.plain.open(f"http://{self.host}/login_sid.lua?version=2", timeout=6) as r:
            root = ET.fromstring(r.read())
        challenge = root.findtext("Challenge") or ""
        q = urllib.parse.urlencode({"username": self.user, "response": login_response(challenge, self.password)})
        with self.plain.open(f"http://{self.host}/login_sid.lua?version=2", data=q.encode(), timeout=6) as r:
            sid = ET.fromstring(r.read()).findtext("SID") or ""
        if set(sid) == {"0"}:
            raise PermissionError("FRITZ!Box refused the login")
        return sid

    def aha(self, cmd: str, **params: Any) -> bytes:
        for attempt in (0, 1):
            if not self.sid:
                self.sid = self._login()
            q = urllib.parse.urlencode({"switchcmd": cmd, "sid": self.sid, **params})
            try:
                with self.plain.open(f"http://{self.host}/webservices/homeautoswitch.lua?{q}", timeout=8) as r:
                    return r.read()
            except urllib.error.HTTPError as e:
                if e.code == 403 and attempt == 0:
                    self.sid = None  # session expired
                    continue
                raise
        raise RuntimeError("unreachable")


# ---------------------------------------------------------------- bridge


class Bridge:
    def __init__(self, hub, box: Box, tracked: List[str]) -> None:
        self.hub, self.box, self.tracked = hub, box, tracked
        self.dect_announced: Dict[str, str] = {}
        self.ains: Dict[str, str] = {}  # slug -> AIN as the box expects it
        self.calls = 0
        from hydrogen_sdk import Device, Entity

        ents = [
            Entity("internet", "binary_sensor", "Internet", device_class="connectivity"),
            Entity("download", "sensor", "Download", unit="Mbit/s", device_class="data_rate"),
            Entity("upload", "sensor", "Upload", unit="Mbit/s", device_class="data_rate"),
        ]
        if box.user:
            ents += [
                Entity("guest_wifi", "switch", "Guest Wi-Fi", icon="wifi"),
                Entity("devices_online", "sensor", "Devices online"),
                Entity("phone", "sensor", "Phone"),
            ]
        hub.announce(Device("box", "FRITZ!Box", manufacturer="AVM"), ents)
        for t in tracked:
            hub.announce(Device("track_" + slug(t), t, manufacturer="AVM", model="Wi-Fi presence"),
                         [Entity("track_" + slug(t), "binary_sensor", f"{t} on Wi-Fi", device_class="presence")])

    def poll(self) -> None:
        try:
            net = self.box.internet()
            self.hub.set_state("internet", "on" if net["online"] else "off", {"uptime_s": net["uptime"]})
            self.hub.set_state("download", net["down_mbit"])
            self.hub.set_state("upload", net["up_mbit"])
        except (OSError, ET.ParseError) as e:
            logging.warning("FRITZ!Box unreachable: %s", e)
            for uid in ("internet", "download", "upload"):
                self.hub.set_state(uid, "unavailable")
            return
        if not self.box.user:
            return
        self._guarded("devices", self.poll_hosts)
        self._guarded("guest Wi-Fi", self.poll_guest)
        self._guarded("FRITZ!DECT", self.poll_dect)

    def _guarded(self, what: str, fn) -> None:
        try:
            fn()
        except PermissionError as e:
            logging.error("%s: %s", what, e)
        except urllib.error.HTTPError as e:
            logging.warning("%s: HTTP %s (check the user's rights)", what, e.code)
        except (OSError, ET.ParseError, KeyError, ValueError) as e:
            logging.warning("%s: %s", what, e)

    def poll_guest(self) -> None:
        info = self.box.guest_wifi()
        self.hub.set_state("guest_wifi", "on" if info.get("Enable") == "1" else "off", {"ssid": info.get("SSID")})

    def poll_hosts(self) -> None:
        hosts = self.box.hosts()
        self.hub.set_state("devices_online", sum(h["active"] for h in hosts))
        for name, home in match_tracked(hosts, self.tracked).items():
            self.hub.set_state("track_" + slug(name), "on" if home else "off")

    def poll_dect(self) -> None:
        from hydrogen_sdk import Device, Entity

        for d in parse_aha(self.box.aha("getdevicelistinfos")):
            ain = slug(d["ain"])
            self.ains[ain] = d["ain"]
            ents = []
            if "switch" in d:
                ents.append(Entity(f"{ain}_switch", "switch", d["name"], device_class="outlet"))
            if "power_w" in d:
                ents += [Entity(f"{ain}_power", "sensor", f"{d['name']} power", unit="W", device_class="power"),
                         Entity(f"{ain}_energy", "sensor", f"{d['name']} energy", unit="kWh", device_class="energy")]
            if "target" in d or "current" in d:
                ents.append(Entity(f"{ain}_climate", "climate", d["name"], unit="°C",
                                   capabilities={"modes": ["off", "heat"], "min_temp": 8, "max_temp": 28, "step": 0.5}))
            elif d.get("temperature") is not None:
                ents.append(Entity(f"{ain}_temperature", "sensor", f"{d['name']} temperature", unit="°C", device_class="temperature"))
            if not ents:
                continue
            fp = repr([(e.unique_id, e.name) for e in ents])
            if self.dect_announced.get(ain) != fp:
                self.hub.announce(Device(f"dect_{ain}", d["name"], manufacturer="AVM", model=d["model"], sw_version=d["fw"]), ents)
                self.dect_announced[ain] = fp
            if not d["present"]:
                for e in ents:
                    self.hub.set_state(e.unique_id, "unavailable")
                continue
            if "switch" in d:
                self.hub.set_state(f"{ain}_switch", "on" if d["switch"] else "off")
            if "power_w" in d:
                self.hub.set_state(f"{ain}_power", d["power_w"])
                self.hub.set_state(f"{ain}_energy", d["energy_kwh"])
            if "target" in d or "current" in d:
                self.hub.set_state(f"{ain}_climate", d["mode"] or "heat", {
                    "temperature": d["target"], "current_temperature": d.get("current") or d.get("temperature"),
                    "hvac_action": "heating" if d["mode"] == "heat" and (d.get("current") or 99) < (d["target"] or 0) else "idle"})
            elif d.get("temperature") is not None:
                self.hub.set_state(f"{ain}_temperature", d["temperature"])

    def command(self, cmd) -> None:
        uid, svc, data = cmd.unique_id, cmd.service, cmd.data or {}
        if uid == "guest_wifi" and svc in ("turn_on", "turn_off"):
            self.box.set_guest_wifi(svc == "turn_on")
            self.hub.set_state("guest_wifi", "on" if svc == "turn_on" else "off")
            return
        ain_slug, _, what = uid.rpartition("_")
        raw_ain = self.ains.get(ain_slug)
        if raw_ain is None:
            raise ValueError(f"{svc} is not supported for {uid}")
        if what == "switch" and svc in ("turn_on", "turn_off"):
            self.box.aha("setswitchon" if svc == "turn_on" else "setswitchoff", ain=raw_ain)
            self.hub.set_state(uid, "on" if svc == "turn_on" else "off")
        elif what == "climate" and svc == "set_temperature":
            self.box.aha("sethkrtsoll", ain=raw_ain, param=celsius_to_hkr(data["temperature"]))
        elif what == "climate" and svc in ("set_mode", "turn_off", "turn_on"):
            mode = data.get("mode") or ("off" if svc == "turn_off" else "heat")
            self.box.aha("sethkrtsoll", ain=raw_ain, param=253 if mode == "off" else 40)
        else:
            raise ValueError(f"{svc} is not supported for {uid}")
        threading.Timer(1.0, lambda: self._guarded("FRITZ!DECT", self.poll_dect)).start()

    def call_monitor(self) -> None:
        """Follow the call monitor; reconnect quietly when it's off or the box restarts."""
        warned = False
        active: Dict[str, str] = {}
        while True:
            try:
                with socket.create_connection((self.box.host, 1012), timeout=10) as s:
                    s.settimeout(None)
                    logging.info("call monitor connected")
                    buf = b""
                    while True:
                        chunk = s.recv(4096)
                        if not chunk:
                            break
                        buf += chunk
                        while b"\n" in buf:
                            line, buf = buf.split(b"\n", 1)
                            ev = parse_call(line.decode(errors="replace"))
                            if not ev:
                                continue
                            self.hub.event("phone", ev["event"], ev)
                            if ev["event"] in ("ring", "call", "connect"):
                                active[ev["id"]] = {"ring": "ringing", "call": "calling", "connect": "talking"}[ev["event"]]
                            else:
                                active.pop(ev["id"], None)
                            state = "talking" if "talking" in active.values() else next(iter(active.values()), "idle")
                            self.hub.set_state("phone", state, {"number": ev.get("number")})
            except OSError:
                if not warned:
                    logging.info("call monitor is off; dial #96*5* on a phone connected to the FRITZ!Box to enable it")
                    warned = True
                self.hub.set_state("phone", "idle")
            time.sleep(60)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s fritzbox: %(message)s")
    from hydrogen_sdk import Integration

    box = Box(os.environ.get("FRITZ_HOST") or "fritz.box", os.environ.get("FRITZ_USER", "").strip(), os.environ.get("FRITZ_PASSWORD", ""))
    tracked = [t.strip() for t in os.environ.get("FRITZ_TRACK", "").split(",") if t.strip()]
    interval = max(5.0, float(os.environ.get("FRITZ_POLL") or 10))
    hub = Integration.from_env(NAME)
    bridge = Bridge(hub, box, tracked)
    hub.on_command(bridge.command)
    hub.connect()
    if box.user:
        threading.Thread(target=bridge.call_monitor, daemon=True).start()
    while True:
        bridge.poll()
        time.sleep(interval)


if __name__ == "__main__":
    main()
