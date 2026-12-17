# FRITZ!Box

[All add-ons](../../) &nbsp; | &nbsp; [Settings fields](addon.json) &nbsp; | &nbsp; [Source](fritzbox.py)

Everything runs over the box's local APIs; nothing goes through AVM's cloud.

## Guest access

Without a login you get internet online/offline and the current download and
upload rates.

## With a router account

- **Who's home:** list phones by their name in the FRITZ!Box device list (or
  MAC address). Each becomes a "*name* on Wi-Fi" presence sensor. Add them as
  trackers to people on the People page.
- **Devices online** count.
- **Guest Wi-Fi** on/off switch.
- **FRITZ!DECT** plugs (switch, power, energy), thermostats and temperature
  sensors.
- **Phone:** idle / ringing / calling / talking, plus ring and call events for
  automations. Turn the box's call monitor on once by dialling `#96*5*` on a
  phone connected to it (`#96*4*` turns it off again).

## Enable router access

1. In the FRITZ!Box, open **System > FRITZ!Box Users** and add a user for
   Hydrogen with the rights **FRITZ!Box settings** and **Smart Home**.
2. Check **Home Network > Network > Network Settings > Allow access for
   applications** (TR-064) is on.
3. In Hydrogen, open **Settings > Add-ons > FRITZ!Box**, enter the user,
   password and the phones to track, then save and enable.

## Verify the bridge

Run tests with `python3 -m unittest discover -s addons/fritzbox` from the add-ons repository.
