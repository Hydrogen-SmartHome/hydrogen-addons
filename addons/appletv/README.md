# Apple TV & HomePod

[All add-ons](../../) &nbsp; | &nbsp; [Settings fields](addon.json) &nbsp; | &nbsp; [Source](appletv.py)

Devices push playback changes directly to Hydrogen on the local network.

| Device | Playback | Pairing |
| --- | --- | --- |
| HomePod | Now playing, play, pause, next, previous and volume | Automatic |
| Apple TV | All HomePod controls plus power and app launching | One PIN per TV |

## Pair an Apple TV

1. In the hydrogen-home folder, install the dependencies once:
   `.venv/bin/pip install ./sdk/python pyatv`
2. HomePods work straight away. **Each Apple TV needs pairing once:** from the
   installed add-on folder run `../../.venv/bin/python appletv.py pair` and type
   the PIN your TV shows. Credentials are saved to
   `~/.config/hydrogen/appletv/credentials.json`, readable only by you.
3. Open **Settings > Add-ons > Apple TV & HomePod** and enable it. Devices are
   found automatically; list IP addresses only if mDNS doesn't reach them.

On the Apple TV, **Settings > AirPlay and HomeKit > Allow Access** must allow
devices on the same network.

## Verify the bridge

Run tests with `python3 -m unittest discover -s addons/appletv` from the add-ons repository.
