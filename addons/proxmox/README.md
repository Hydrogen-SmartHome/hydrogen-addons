# Proxmox

Each virtual machine and container becomes a switch: on means running. Turning
it off asks the guest to shut down cleanly; turning it on starts it. The CPU,
memory and uptime of each guest are shown with it, and every node gets CPU and
memory sensors.

## Setup

1. In Proxmox, open **Datacenter → Permissions → API Tokens → Add**. Pick a
   user, name the token `hydrogen` and untick **Privilege Separation**, or give
   the token the **PVEVMUser** role on `/` (and **PVEAuditor** for node stats).
2. Copy the token as `USER@REALM!hydrogen=SECRET`, for example
   `root@pam!hydrogen=0f3c…`.
3. In Hydrogen, open **Settings → Add-ons → Proxmox**, enter the address and
   token, then save and enable.

Proxmox signs its own certificate. The add-on trusts it on first contact and
saves its fingerprint in `~/.config/hydrogen/proxmox/`. If the certificate
changes later, the token is not sent until you delete that file.

Run tests with `python3 -m unittest discover -s addons/proxmox` from the add-ons repository.
