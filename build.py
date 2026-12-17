"""Build the UTF-8 release catalog from reviewed source files only."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent
LIMIT = 2 * 1024 * 1024
PACKAGES = {
    "appletv": ("1.0.1", ["appletv.py", "README.md"]),
    "audiobookshelf": ("1.0.1", ["bridge.py", "README.md"]),
    "bambulab": ("1.0.1", ["bambu.py", "README.md"]),
    "cosori": ("1.0.1", ["cosori.py", "requirements.txt", "README.md"]),
    "fritzbox": ("1.0.1", ["fritzbox.py", "README.md"]),
    "homeassistant": ("1.0.1", ["bridge.py", "README.md"]),
    "hpprinter": ("1.0.1", ["hpprinter.py", "README.md"]),
    "homekit": ("1.0.2", ["accessories.js", "bridge.js", "package.json", "package-lock.json", "README.md"]),
    "jellyfin": ("1.0.1", ["bridge.py", "README.md"]),
    "mac": ("1.0.1", ["mac.py", "README.md"]),
    "proxmox": ("1.0.1", ["proxmox.py", "README.md"]),
    "ps4": ("1.0.1", ["remote.py", "requirements.txt"]),
    "samsungtv": ("1.0.1", ["remote.py", "requirements.txt"]),
    "wiiu": ("1.0.1", ["remote.py", "requirements.txt"]),
    "uptime": ("1.0.0", ["uptime.py"]),
}


def build():
    catalog = {}
    for key, (version, names) in PACKAGES.items():
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", key):
            raise ValueError(f"Invalid ID {key}")
        files = {}
        for name in ["addon.json", *names]:
            if not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,99}", name):
                raise ValueError(f"Invalid filename {name}")
            folder = ROOT / "addons" / key
            if key in ("jellyfin", "audiobookshelf", "ps4", "samsungtv", "wiiu") and name != "addon.json":
                folder = ROOT / "shared"
            files[name] = (folder / name).read_text(encoding="utf-8")
        manifest = json.loads(files["addon.json"])
        if not all(isinstance(manifest.get(k), str) and manifest[k]
                   for k in ("name", "description", "command")):
            raise ValueError(f"Invalid manifest for {key}")
        if len(files) > 100 or manifest["args"][0] not in files:
            raise ValueError(f"Invalid package for {key}")
        catalog[key] = {"version": version, "files": files}
    data = (json.dumps(catalog, indent=2) + "\n").encode()
    if len(data) > LIMIT:
        raise ValueError("Catalog exceeds Hydrogen's 2 MiB limit")
    return data


if __name__ == "__main__":
    (ROOT / "catalog.json").write_bytes(build())
