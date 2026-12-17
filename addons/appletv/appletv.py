"""Apple TV and HomePod: now playing, play/pause, volume, apps and power, on the local network.

Uses pyatv. HomePods work without pairing. An Apple TV needs pairing once:

    .venv/bin/python appletv.py pair            # pairs every Apple TV that asks for it

Credentials are stored in ~/.config/hydrogen/appletv/credentials.json (readable by you only).

Environment:
    APPLE_HOSTS  optional comma-separated IP addresses; without it devices are found by mDNS
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

NAME = "appletv"
STORE = Path.home() / ".config" / "hydrogen" / "appletv" / "credentials.json"

# pyatv DeviceState name -> Hydrogen media_player state
STATES = {"Idle": "idle", "Stopped": "idle", "Loading": "buffering", "Paused": "paused", "Playing": "playing", "Seeking": "playing"}


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def media_state(power_off: bool, device_state: Optional[str]) -> str:
    if power_off:
        return "off"
    return STATES.get(device_state or "", "idle")


def load_credentials(path: Path = STORE) -> Dict[str, Dict[str, str]]:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def save_credentials(identifier: str, protocol: str, credentials: str, path: Path = STORE) -> None:
    data = load_credentials(path)
    data.setdefault(identifier, {})[protocol] = credentials
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.chmod(0o600)
    tmp.replace(path)


def describe(conf) -> Dict[str, Any]:
    info = conf.device_info
    return {
        "uid": "atv_" + slug(conf.identifier),
        "name": conf.name,
        "model": info.model_str,
        "sw": f"{info.operating_system.name} {info.version}" if info.version else None,
        "homepod": "HomePod" in (info.model_str or ""),
    }


class Player:
    """One Apple TV or HomePod: keeps a connection, mirrors state, runs commands."""

    def __init__(self, hub, conf, loop) -> None:
        self.hub, self.conf, self.loop = hub, conf, loop
        self.d = describe(conf)
        self.atv = None
        self.apps: Dict[str, str] = {}  # name -> bundle id
        self.lost = asyncio.Event()
        self.announce()

    def announce(self) -> None:
        from hydrogen_sdk import Device, Entity

        caps: Dict[str, Any] = {"volume": True}
        if self.apps:
            caps["sources"] = sorted(self.apps)
        self.hub.announce(
            Device(self.d["uid"], self.d["name"], manufacturer="Apple", model=self.d["model"], sw_version=self.d["sw"]),
            [Entity(self.d["uid"], "media_player", self.d["name"], device_class="speaker" if self.d["homepod"] else "tv", capabilities=caps)],
        )

    async def run(self) -> None:
        import pyatv

        delay = 5
        while True:
            try:
                for proto, creds in load_credentials().get(self.conf.identifier, {}).items():
                    svc = next((s for s in self.conf.services if s.protocol.name == proto), None)
                    if svc:
                        svc.credentials = creds
                self.atv = await pyatv.connect(self.conf, self.loop)
                self.lost.clear()
                self.atv.listener = self
                self.atv.push_updater.listener = self
                self.atv.push_updater.start()
                try:
                    self.atv.power.listener = self
                except Exception:  # noqa: BLE001 - power isn't available on every device
                    pass
                await self.load_apps()
                logging.info("connected to %s", self.d["name"])
                delay = 5
                while not self.lost.is_set():
                    await self.refresh()
                    try:
                        await asyncio.wait_for(self.lost.wait(), 15)
                    except asyncio.TimeoutError:
                        pass
            except Exception as e:  # noqa: BLE001 - keep retrying whatever goes wrong
                msg = str(e) or type(e).__name__
                if "pair" in msg.lower() or "auth" in msg.lower():
                    msg += " (run: python appletv.py pair)"
                logging.warning("%s: %s", self.d["name"], msg)
            if self.atv:
                self.atv.close()
                self.atv = None
            self.hub.set_state(self.d["uid"], "unavailable")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 120)

    async def load_apps(self) -> None:
        try:
            apps = await self.atv.apps.app_list()
        except Exception:  # noqa: BLE001 - HomePods and unpaired devices have no app list
            return
        self.apps = {a.name: a.identifier for a in apps if a.name}
        self.announce()

    async def refresh(self, playing=None) -> None:
        if not self.atv:
            return
        try:
            playing = playing or await self.atv.metadata.playing()
        except Exception as e:  # noqa: BLE001
            logging.debug("metadata: %s", e)
            return
        power_off = False
        try:
            power_off = self.atv.power.power_state.name == "Off"
        except Exception:  # noqa: BLE001
            pass
        attrs: Dict[str, Any] = {
            "title": playing.title, "artist": playing.artist, "album": playing.album,
            "position": playing.position, "duration": playing.total_time,
        }
        try:
            attrs["volume"] = round(self.atv.audio.volume / 100, 2)
        except Exception:  # noqa: BLE001
            pass
        try:
            app = self.atv.metadata.app
            attrs["source"] = app.name if app else None
        except Exception:  # noqa: BLE001
            pass
        self.hub.set_state(self.d["uid"], media_state(power_off, playing.device_state.name), attrs)

    # pyatv listener callbacks (called on the asyncio loop)
    def playstatus_update(self, updater, playstatus) -> None:
        asyncio.ensure_future(self.refresh(playstatus))

    def playstatus_error(self, updater, exception) -> None:
        logging.debug("push error: %s", exception)

    def powerstate_update(self, old_state, new_state) -> None:
        asyncio.ensure_future(self.refresh())

    def connection_lost(self, exception) -> None:
        logging.info("%s disconnected: %s", self.d["name"], exception)
        self.lost.set()

    def connection_closed(self) -> None:
        self.lost.set()

    async def command(self, service: str, data: Dict[str, Any]) -> None:
        if not self.atv:
            raise RuntimeError(f"{self.d['name']} is not connected")
        rc = self.atv.remote_control
        simple = {"play": rc.play, "pause": rc.pause, "stop": rc.stop, "next": rc.next, "previous": rc.previous}
        if service in simple:
            await simple[service]()
        elif service == "turn_on":
            await self.atv.power.turn_on()
        elif service == "turn_off":
            await self.atv.power.turn_off()
        elif service == "set_volume":
            await self.atv.audio.set_volume(max(0.0, min(100.0, float(data["volume"]) * 100)))
        elif service == "select_source":
            bundle = self.apps.get(data["source"])
            if not bundle:
                raise ValueError(f"unknown app {data['source']}")
            await self.atv.apps.launch_app(bundle)
        else:
            raise ValueError(f"{service} is not supported")
        await asyncio.sleep(0.3)
        await self.refresh()


async def discover(loop, hosts):
    import pyatv

    found = await pyatv.scan(loop, hosts=hosts or None, timeout=8)
    return [c for c in found if any(s.protocol.name in ("AirPlay", "Companion", "MRP") for s in c.services)]


async def serve() -> None:
    from hydrogen_sdk import Integration

    loop = asyncio.get_running_loop()
    hosts = [h.strip() for h in os.environ.get("APPLE_HOSTS", "").split(",") if h.strip()]
    hub = Integration.from_env(NAME)
    players: Dict[str, Player] = {}

    def on_command(cmd) -> None:
        player = players.get(cmd.unique_id)
        if not player:
            raise ValueError("unknown device")
        fut = asyncio.run_coroutine_threadsafe(player.command(cmd.service, cmd.data or {}), loop)
        fut.result(timeout=15)

    hub.on_command(on_command)
    hub.connect()
    while True:
        for conf in await discover(loop, hosts):
            uid = describe(conf)["uid"]
            if uid not in players:
                players[uid] = Player(hub, conf, loop)
                loop.create_task(players[uid].run())
                logging.info("found %s (%s)", conf.name, conf.device_info.model_str)
        await asyncio.sleep(600)  # look for new devices now and then


async def pair(target: Optional[str]) -> None:
    import pyatv

    loop = asyncio.get_running_loop()
    for conf in await discover(loop, [target] if target else []):
        known = load_credentials().get(conf.identifier, {})
        for svc in conf.services:
            if svc.protocol.name not in ("Companion", "AirPlay") or svc.pairing.name != "Mandatory" or svc.protocol.name in known:
                continue
            print(f"\nPairing {conf.name} ({svc.protocol.name})")
            handler = await pyatv.pair(conf, svc.protocol, loop, name="Hydrogen")
            try:
                await handler.begin()
                if handler.device_provides_pin:
                    handler.pin(int(input("PIN shown on the TV: ").strip()))
                await handler.finish()
                if handler.has_paired:
                    save_credentials(conf.identifier, svc.protocol.name, handler.service.credentials)
                    print("Paired.")
                else:
                    print("Pairing failed.")
            finally:
                await handler.close()
    print(f"\nCredentials are in {STORE}. Restart the add-on to use them.")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s appletv: %(message)s")
    logging.getLogger("pyatv").setLevel(logging.WARNING)
    if len(sys.argv) > 1 and sys.argv[1] == "pair":
        asyncio.run(pair(sys.argv[2] if len(sys.argv) > 2 else None))
        return
    asyncio.run(serve())


if __name__ == "__main__":
    main()
