# Proxmox guests and nodes

[All add-ons](../../) &nbsp; | &nbsp; [Settings fields](addon.json) &nbsp; | &nbsp; [Source](proxmox.py)

| Resource | Dashboard | Controls |
| --- | --- | --- |
| Virtual machine or container | CPU, memory, uptime and running state | Switch on to start or off to request a clean shutdown |
| Node | CPU and memory | Monitoring only |

## Create an API token

1. In Proxmox, open **Datacenter > Permissions > API Tokens > Add**. Pick a
   user, name the token `hydrogen` and untick **Privilege Separation**, or give
   the token the **PVEVMUser** role on `/` (and **PVEAuditor** for node stats).
2. Copy the token as `USER@REALM!hydrogen=SECRET`, for example
   `root@pam!hydrogen=0f3c...`.
3. In Hydrogen, open **Settings > Add-ons > Proxmox**, enter the address and
   token, then save and enable.

## Certificate changes

Proxmox signs its own certificate. The add-on trusts it on first contact and
saves its fingerprint in `~/.config/hydrogen/proxmox/`. If the certificate
changes later, the token is not sent until you delete that file.

## Verify the bridge

Run tests with `python3 -m unittest discover -s addons/proxmox` from the add-ons repository.
