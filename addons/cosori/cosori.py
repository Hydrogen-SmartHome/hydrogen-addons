"""Cosori air fryers (single and dual basket) through the VeSync cloud.

Shows each basket's status, time left and temperature, fires a "done" event when food is
ready, and can end a cook. It deliberately can't start one: a heating appliance shouldn't
be switched on from afar without someone checking the basket.

Needs Python 3.11+ and pyvesync 3 in the add-on's own environment (see README).

Environment:
    VESYNC_EMAIL, VESYNC_PASSWORD   your VeSync (Cosori app) login
    VESYNC_COUNTRY                  two-letter country of the account (default DE)
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from typing import Any, Dict, Optional

NAME = "cosori"
STATUS = {
    "standby": "idle", "heating": "preheating", "preheatEnd": "preheated", "preheatStop": "paused",
    "cooking": "cooking", "cookStop": "paused", "cookEnd": "done", "pullOut": "basket out",
    "ready": "ready to start", "appointing": "scheduled", "hold": "waiting for other basket",
}
RUNNING = {"preheating", "preheated", "cooking", "paused", "basket out", "scheduled", "waiting for other basket"}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def status_name(raw: Any) -> str:
    value = getattr(raw, "value", raw)
    return STATUS.get(str(value), "idle") if value else "idle"


def minutes(seconds: Optional[int]) -> Optional[int]:
    return None if seconds is None else (int(seconds) + 59) // 60


def chamber_view(state: Any) -> Dict[str, Any]:
    st = status_name(getattr(state, "cook_status", None))
    return {
        "status": st,
        "running": st in RUNNING,
        "left_min": minutes(getattr(state, "total_time_remaining", None)) if st in RUNNING else 0,
        "temperature": getattr(state, "current_temp", None),
        "target": getattr(state, "cook_set_temp", None),
        "mode": getattr(state, "cook_mode", None),
    }


def online(dev: Any) -> bool:
    status = getattr(getattr(dev, "state", None), "connection_status", None)
    return str(getattr(status, "value", status) or "online").lower() != "offline"


class Fryer:
    def __init__(self, hub, dev) -> None:
        from hydrogen_sdk import Device, Entity

        self.hub, self.dev = hub, dev
        self.key = slug(getattr(dev, "cid", None) or dev.device_name)
        self.dual = getattr(dev, "state_chamber_2", None) is not None
        self.last: Dict[int, str] = {}
        ents = []
        for n in self.chambers():
            label = f"{dev.device_name} basket {n}" if self.dual else dev.device_name
            p = f"{self.key}_{n}"
            ents += [
                Entity(f"{p}_status", "sensor", f"{label} status"),
                Entity(f"{p}_left", "sensor", f"{label} time left", unit="min"),
                Entity(f"{p}_temp", "sensor", f"{label} temperature", unit="°C", device_class="temperature"),
                Entity(f"{p}_cooking", "switch", f"{label} cooking"),
            ]
        hub.announce(Device(self.key, dev.device_name, manufacturer="Cosori", model=getattr(dev, "device_type", None)), ents)

    def chambers(self):
        return (1, 2) if self.dual else (1,)

    def state(self, n: int):
        return getattr(self.dev, "state_chamber_2") if n == 2 else getattr(self.dev, "state_chamber_1", None) or self.dev.state

    def publish(self, online: bool) -> None:
        for n in self.chambers():
            p = f"{self.key}_{n}"
            if not online:
                for s in ("status", "left", "temp", "cooking"):
                    self.hub.set_state(f"{p}_{s}", "unavailable")
                continue
            v = chamber_view(self.state(n))
            self.hub.set_state(f"{p}_status", v["status"], {"mode": v["mode"], "target_temperature": v["target"]})
            self.hub.set_state(f"{p}_left", v["left_min"])
            self.hub.set_state(f"{p}_temp", v["temperature"])
            self.hub.set_state(f"{p}_cooking", "on" if v["running"] else "off")
            if v["status"] == "done" and self.last.get(n) not in (None, "done"):
                self.hub.event(f"{p}_status", "done", {"basket": n})
            self.last[n] = v["status"]

    async def end(self, n: int) -> None:
        from pyvesync.const import AirFryerChamber

        chamber = AirFryerChamber.CHAMBER_2 if n == 2 else AirFryerChamber.CHAMBER_1
        if not await self.dev.end(chamber):
            raise RuntimeError("the fryer didn't accept the command")


async def serve() -> None:
    from hydrogen_sdk import Integration
    from pyvesync import VeSync

    email, password = os.environ.get("VESYNC_EMAIL", "").strip(), os.environ.get("VESYNC_PASSWORD", "")
    if not email or not password:
        raise SystemExit("VESYNC_EMAIL and VESYNC_PASSWORD are required")
    loop = asyncio.get_running_loop()
    hub = Integration.from_env(NAME)
    fryers: Dict[str, Fryer] = {}

    def on_command(cmd) -> None:
        m = re.fullmatch(r"(.+)_([12])_cooking", cmd.unique_id)
        fryer = fryers.get(m.group(1)) if m else None
        if not fryer:
            raise ValueError("unknown fryer")
        if cmd.service == "turn_on":
            raise ValueError("Start cooking at the fryer, so someone checks the basket")
        if cmd.service != "turn_off":
            raise ValueError(f"{cmd.service} is not supported")
        asyncio.run_coroutine_threadsafe(fryer.end(int(m.group(2))), loop).result(timeout=20)

    hub.on_command(on_command)
    hub.connect()
    async with VeSync(email, password, country_code=os.environ.get("VESYNC_COUNTRY") or "DE") as manager:
        await manager.login()
        await manager.get_devices()
        for dev in manager.devices.air_fryers:
            f = Fryer(hub, dev)
            fryers[f.key] = f
            logging.info("found %s (%s)", dev.device_name, getattr(dev, "device_type", "?"))
        if not fryers:
            logging.warning("no air fryers on this VeSync account")
        while True:
            busy = False
            for f in fryers.values():
                try:
                    await f.dev.get_details()
                    f.publish(online(f.dev))
                    busy |= any(chamber_view(f.state(n))["running"] for n in f.chambers())
                except Exception as e:  # noqa: BLE001 - cloud hiccups shouldn't stop the loop
                    logging.warning("%s: %s", f.dev.device_name, e)
            await asyncio.sleep(10 if busy else 30)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s cosori: %(message)s")
    asyncio.run(serve())


if __name__ == "__main__":
    main()
