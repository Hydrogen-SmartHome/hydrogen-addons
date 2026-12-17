"""Mac helper: battery, charging, whether someone is using the Mac, screen lock and sleep.

Run it on each Mac. On the Mac that runs Hydrogen, enable it as an add-on. On other Macs,
run it in the background with the broker address and a broker login (see README).

Environment:
    MAC_NAME       name shown in Hydrogen (default: the Mac's computer name)
    MAC_IDLE       seconds without keyboard or mouse before "in use" turns off (default 120)
    MAC_ALLOW_SLEEP  "1" to allow Hydrogen to put the Mac to sleep (default off)
    H2_MQTT_HOST / H2_MQTT_PORT / H2_MQTT_USER / H2_MQTT_PASSWORD   set automatically as an add-on
"""
from __future__ import annotations

import logging
import os
import plistlib
import re
import subprocess
import time
from typing import Any, Dict, Optional


def run(*cmd: str) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout


def parse_battery(out: str) -> Optional[Dict[str, Any]]:
    """`pmset -g batt` -> percent and charging; None on Macs without a battery."""
    m = re.search(r"InternalBattery[^\t]*\t(\d+)%;\s*([^;]+);", out)
    if not m:
        return None
    state = m.group(2).strip()
    return {
        "percent": int(m.group(1)),
        "charging": state == "charging",
        "on_power": "AC Power" in out,
        "state": state,
    }


def parse_idle(out: str) -> Optional[float]:
    """`ioreg -c IOHIDSystem` -> seconds since the last keyboard, mouse or trackpad input."""
    m = re.search(r'"HIDIdleTime" = (\d+)', out)
    return int(m.group(1)) / 1e9 if m else None


def parse_locked(raw: bytes) -> Optional[bool]:
    """`ioreg -n Root -d1 -a` -> whether the console session's screen is locked."""
    try:
        root = plistlib.loads(raw)
    except Exception:  # noqa: BLE001 - unexpected output means "don't know"
        return None
    users = root.get("IOConsoleUsers") or []
    console = next((u for u in users if u.get("kCGSSessionOnConsoleKey")), None)
    if console is None:
        return True  # nobody logged in at the screen: the login window is showing
    return bool(console.get("CGSSessionScreenIsLocked", False))


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower().replace("’", "")).strip("-") or "mac"


class Mac:
    def __init__(self, hub, name: str, idle_limit: float, allow_sleep: bool) -> None:
        from hydrogen_sdk import Device, Entity

        self.hub, self.idle_limit, self.allow_sleep = hub, idle_limit, allow_sleep
        self.battery = parse_battery(run("pmset", "-g", "batt")) is not None
        ents = [
            Entity("in_use", "binary_sensor", f"{name} in use", device_class="occupancy"),
            Entity("screen", "lock", f"{name} screen"),
        ]
        if self.battery:
            ents += [Entity("battery", "sensor", f"{name} battery", unit="%", device_class="battery"),
                     Entity("charging", "binary_sensor", f"{name} charging", device_class="battery_charging")]
        if allow_sleep:
            ents.append(Entity("awake", "switch", f"{name} awake"))
        model = run("sysctl", "-n", "hw.model").strip() or None
        version = run("sw_vers", "-productVersion").strip()
        hub.announce(Device("mac", name, manufacturer="Apple", model=model, sw_version=f"macOS {version}" if version else None), ents)

    def poll(self) -> None:
        idle = parse_idle(run("ioreg", "-c", "IOHIDSystem", "-d", "4"))
        locked = parse_locked(subprocess.run(["ioreg", "-n", "Root", "-d1", "-a"], capture_output=True, timeout=10).stdout)
        if idle is not None:
            in_use = idle < self.idle_limit and not locked
            self.hub.set_state("in_use", "on" if in_use else "off", {"idle_s": round(idle)})
        if locked is not None:
            self.hub.set_state("screen", "locked" if locked else "unlocked")
        if self.battery:
            b = parse_battery(run("pmset", "-g", "batt"))
            if b:
                self.hub.set_state("battery", b["percent"], {"state": b["state"], "on_power": b["on_power"]})
                self.hub.set_state("charging", "on" if b["charging"] else "off")
        if self.allow_sleep:
            self.hub.set_state("awake", "on")

    def command(self, cmd) -> None:
        if cmd.unique_id == "screen" and cmd.service == "lock":
            # Turns the display off; the Mac locks when "require password immediately" is set.
            subprocess.run(["pmset", "displaysleepnow"], check=True, timeout=10)
            self.hub.set_state("screen", "locked")
        elif cmd.unique_id == "screen" and cmd.service in ("unlock", "open"):
            raise ValueError("A Mac can only be unlocked at the Mac")
        elif cmd.unique_id == "awake" and cmd.service == "turn_off" and self.allow_sleep:
            self.hub.set_state("awake", "off")
            subprocess.Popen(["pmset", "sleepnow"])
        elif cmd.unique_id == "awake" and cmd.service == "turn_on":
            raise ValueError("A sleeping Mac can't be woken from Hydrogen")
        else:
            raise ValueError(f"{cmd.service} is not supported")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s mac: %(message)s")
    from hydrogen_sdk import Integration

    name = os.environ.get("MAC_NAME", "").strip() or run("scutil", "--get", "ComputerName").strip() or "Mac"
    # Each Mac is its own integration, so one going to sleep doesn't affect the others.
    hub = Integration.from_env("mac-" + slug(name)[:56])
    mac = Mac(hub, name, float(os.environ.get("MAC_IDLE") or 120), os.environ.get("MAC_ALLOW_SLEEP") == "1")
    hub.on_command(mac.command)
    hub.connect()
    while True:
        mac.poll()
        time.sleep(10)


if __name__ == "__main__":
    main()
