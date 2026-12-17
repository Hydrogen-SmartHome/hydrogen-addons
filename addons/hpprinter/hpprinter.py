"""HP printers: ink or toner levels, status and page count from the printer's own web service.

Works with HP printers that serve LEDM status pages (/DevMgmt/*.xml), which covers most
OfficeJet, ENVY, DeskJet and LaserJet models of the last decade. No login, no cloud.

Environment:
    HP_HOST  printer IP address or hostname
    HP_LOW   percentage counted as low (default 15)
    HP_POLL  seconds between reads (default 60)
"""
from __future__ import annotations

import logging
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional

NAME = "hpprinter"
COLOURS = {"C": "Cyan", "M": "Magenta", "Y": "Yellow", "K": "Black"}
INFO = {"genuineHP", "newGenuineHP", "usedGenuineHP", "", "ready"}
STATUS = {"ready": "ready", "processing": "printing", "inPowerSave": "sleeping", "inPowersave": "sleeping",
          "scanProcessing": "scanning", "copying": "copying", "initializing": "starting"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(el: ET.Element, name: str) -> List[ET.Element]:
    return [c for c in el.iter() if _local(c.tag) == name]


def _text(el: ET.Element, name: str) -> Optional[str]:
    found = _children(el, name)
    return (found[0].text or "").strip() if found else None


def parse_consumables(xml: bytes) -> List[Dict[str, Any]]:
    """Ink or toner cartridges with their remaining percentage."""
    out = []
    for info in _children(ET.fromstring(xml), "ConsumableInfo"):
        label = _text(info, "ConsumableLabelCode") or ""
        level = _text(info, "ConsumablePercentageLevelRemaining")
        kind = _text(info, "ConsumableTypeEnum") or ""
        if kind not in ("ink", "toner") or level is None:
            continue
        for code in label:  # tri-colour cartridges are labelled "CMY"
            out.append({"code": code, "name": COLOURS.get(code, code), "level": int(level),
                        "cartridge": _text(info, "ConsumableSelectibilityNumber"), "kind": kind})
    return out


def parse_status(xml: bytes) -> Dict[str, Any]:
    cats = [c for c in (_text(s, "StatusCategory") for s in _children(ET.fromstring(xml), "Status")) if c is not None]
    problems = [c for c in cats if c not in INFO and c not in STATUS]
    main = next((STATUS[c] for c in cats if c in STATUS), "ready")
    if problems:
        main = "attention"
    return {"state": main, "problems": problems}


def parse_pages(xml: bytes) -> Optional[int]:
    total = _text(ET.fromstring(xml), "TotalImpressions")
    return int(float(total)) if total else None


def parse_model(xml: bytes) -> Dict[str, Optional[str]]:
    root = ET.fromstring(xml)
    return {"model": _text(root, "MakeAndModel"), "serial": _text(root, "SerialNumber")}


def humanise(problem: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", " ", problem).lower()


class Printer:
    def __init__(self, hub, host: str, low: int) -> None:
        self.hub, self.host, self.low = hub, host, low
        self.inks: List[str] = []
        self.announced = False

    def get(self, path: str) -> bytes:
        with urllib.request.urlopen(f"http://{self.host}{path}", timeout=8) as r:
            return r.read()

    def announce(self, inks: List[Dict[str, Any]]) -> None:
        from hydrogen_sdk import Device, Entity

        info = parse_model(self.get("/DevMgmt/ProductConfigDyn.xml"))
        ents = [Entity("status", "sensor", "Printer status"),
                Entity("attention", "binary_sensor", "Printer needs attention", device_class="problem"),
                Entity("pages", "sensor", "Pages printed", unit="pages")]
        ents += [Entity(f"ink_{i['code'].lower()}", "sensor", f"{i['name']} {i['kind']}", unit="%", device_class="ink")
                 for i in inks]
        self.hub.announce(Device("printer", info["model"] or "HP printer", manufacturer="HP", model=info["model"]), ents)
        self.inks = [i["code"] for i in inks]
        self.announced = True

    def poll(self) -> None:
        try:
            inks = parse_consumables(self.get("/DevMgmt/ConsumableConfigDyn.xml"))
            if not self.announced or [i["code"] for i in inks] != self.inks:
                self.announce(inks)
            status = parse_status(self.get("/DevMgmt/ProductStatusDyn.xml"))
            try:
                pages = parse_pages(self.get("/DevMgmt/ProductUsageDyn.xml"))
            except (urllib.error.URLError, OSError, ET.ParseError):
                pages = None
        except (urllib.error.URLError, OSError, ET.ParseError) as e:
            # Printers that are switched off simply aren't there.
            logging.info("printer not reachable: %s", e)
            for uid in ["status", "attention", "pages", *[f"ink_{c.lower()}" for c in self.inks]]:
                self.hub.set_state(uid, "unavailable")
            return
        low = [i["name"] for i in inks if i["level"] <= self.low]
        problems = [humanise(p) for p in status["problems"]]
        self.hub.set_state("status", status["state"], {"problems": problems or None})
        self.hub.set_state("attention", "on" if problems or low else "off",
                           {"reasons": problems + [f"{n} low" for n in low] or None})
        if pages is not None:
            self.hub.set_state("pages", pages)
        for i in inks:
            self.hub.set_state(f"ink_{i['code'].lower()}", i["level"], {"cartridge": i["cartridge"]})


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s hpprinter: %(message)s")
    from hydrogen_sdk import Integration

    host = os.environ.get("HP_HOST", "").strip()
    if not host:
        raise SystemExit("HP_HOST is required")
    hub = Integration.from_env(NAME)
    printer = Printer(hub, host, int(os.environ.get("HP_LOW") or 15))
    hub.connect()
    interval = max(15.0, float(os.environ.get("HP_POLL") or 60))
    while True:
        printer.poll()
        time.sleep(interval)


if __name__ == "__main__":
    main()
