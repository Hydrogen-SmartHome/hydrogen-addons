<div align="center">
<img src="https://raw.githubusercontent.com/Hydrogen-SmartHome/hydrogen-home/main/web/static/assets/hydrogen-180.png" width="72" alt="Hydrogen">
<h1>Hydrogen add-ons</h1>

Connect a console, track a print or bring an existing home into Hydrogen.

[Media](#media-and-consoles) &nbsp; | &nbsp; [Home](#home-and-network) &nbsp; | &nbsp; [Computers](#computers-and-printers) &nbsp; | &nbsp; [Publish](#contributing)

</div>

[![Catalog tests](https://img.shields.io/github/actions/workflow/status/Hydrogen-SmartHome/hydrogen-addons/publish.yml?branch=main&label=catalog&labelColor=14006e&color=0046ff)](https://github.com/Hydrogen-SmartHome/hydrogen-addons/actions/workflows/publish.yml)
[![Catalog](https://img.shields.io/badge/packages-15-0046ff?labelColor=14006e)](https://github.com/Hydrogen-SmartHome/hydrogen-addons/releases/download/marketplace/catalog.json)

1. Open **Settings > Add-ons > Browse** in [Hydrogen](https://github.com/Hydrogen-SmartHome/hydrogen-home) and choose **Install**.
2. Install the runtime listed for the package on the machine running Hydrogen.
3. Return to **Installed**, open **Set up** and select **Save and enable**.

> [!IMPORTANT]
> Only install trusted code. Add-ons run with Hydrogen's operating system permissions.

## Media and consoles

| Add-on | Features | Runtime |
| --- | --- | --- |
| [Apple TV & HomePod](addons/appletv/) | Now playing, play and pause, volume, apps and power on the LAN | Hydrogen Python SDK and `pyatv` |
| [Audiobookshelf](shared/README.md#audiobookshelf) | Latest unfinished audiobook and listening progress | Hydrogen Python SDK |
| [Jellyfin](shared/README.md#jellyfin) | Remote playback controls | Hydrogen Python SDK |
| [PlayStation 4](addons/ps4/) | Game status, Second Screen remote and Rest Mode | Hydrogen Python SDK and `pyps4-2ndscreen` |
| [Samsung TV](addons/samsungtv/) | Tizen remote, volume, input and wake | Hydrogen Python SDK and `websocket-client` |
| [Nintendo Wii U](addons/wiiu/) | Current title, game launching and shutdown | Hydrogen Python SDK, Aroma and Ristretto |

## Home and network

| Add-on | Features | Runtime |
| --- | --- | --- |
| [Apple Home & Siri](addons/homekit/) | Share selected accessories with Apple Home | Node.js 22 and `npm ci` in the installed homekit directory |
| [Cosori air fryer](addons/cosori/) | Basket status, time left, ready notification, stop cooking (VeSync cloud) | Python 3.11+, Hydrogen Python SDK and `pyvesync` in the add-on's own `.venv` |
| [FRITZ!Box](addons/fritzbox/) | Who's home by Wi-Fi, internet status and speed, guest Wi-Fi, FRITZ!DECT and calls | Hydrogen Python SDK |
| [Home Assistant](addons/homeassistant/) | Import rooms, device states and controls | Hydrogen Python SDK |

## Computers and printers

| Add-on | Features | Runtime |
| --- | --- | --- |
| [Bambu Lab](addons/bambulab/) | Print progress, time remaining and temperatures on the LAN | Hydrogen Python SDK |
| [HP printer](addons/hpprinter/) | Ink or toner levels, status and page count | Hydrogen Python SDK |
| [Mac](addons/mac/) | Battery, in use, screen lock and sleep for each Mac | Hydrogen Python SDK, macOS |
| [Proxmox](addons/proxmox/) | VM and container status, CPU and memory, start and shut down | Hydrogen Python SDK |
| [Uptime log](addons/uptime/) | Record local availability every minute in uptime.csv | Python 3 and Hydrogen on localhost port 8123 |

## Shared Python environment

For Python SDK bridges, run `python3 -m venv .venv` and `.venv/bin/pip install ./sdk/python` once from the **hydrogen-home** repository root using Python 3.9 or newer. Start Hydrogen from that directory. MQTT must be enabled.

See the [remote setup guide](https://github.com/Hydrogen-SmartHome/hydrogen-home/blob/main/docs/remotes.md). Each remote package includes the shared bridge and a requirements file.

## Distribution

The [marketplace release](https://github.com/Hydrogen-SmartHome/hydrogen-addons/releases/download/marketplace/catalog.json) distributes a single catalog. Servers supporting custom sources can use `H2_MARKETPLACE_REPO=Hydrogen-SmartHome/hydrogen-addons`. Hydrogen needs curl and a writable add-on directory. The catalog contains all source files required by each package, including separate copies of the shared media bridge. Dependencies are installed separately.

## Contributing

Start with the [add-on template](https://github.com/Hydrogen-SmartHome/hydrogen-addon-template). Add a folder under `addons/` with a unique ID, an `addon.json` manifest and the source. Register the version and public filenames in `build.py`. Increment the version of every affected package when changing shared files. Use flat UTF-8 files only. Keep secrets and runtime state out of the repository.

Run `python3 build.py`, review the diff including `catalog.json`, and commit it alongside the source. The catalog must stay within 2 MiB. The workflow tests pull requests and publishes after tests pass on the default branch. The workflow can also be run manually from that branch.

<details>
<summary>Test the catalog and bridges</summary>

Run the tests from this repository with the SDK installed in the active Python environment.

```sh
python3 -m unittest test_catalog
python3 -m unittest discover -s addons/appletv
python3 -m unittest discover -s addons/bambulab
python3 -m unittest discover -s addons/cosori
python3 -m unittest discover -s addons/fritzbox
python3 -m unittest discover -s addons/homeassistant
python3 -m unittest discover -s addons/hpprinter
python3 -m unittest discover -s addons/mac
python3 -m unittest discover -s addons/proxmox
python3 -m pip install -r shared/requirements.txt
python3 -m unittest discover -s shared
npm ci --prefix addons/homekit
npm test --prefix addons/homekit
```

</details>
