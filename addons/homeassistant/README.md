# Home Assistant bridge

[All add-ons](../../) &nbsp; | &nbsp; [Settings fields](addon.json) &nbsp; | &nbsp; [Source](bridge.py)

Brings the devices, rooms and live states from an existing Home Assistant into
Hydrogen, and sends Hydrogen's commands back as Home Assistant service calls.
Rooms come from Home Assistant areas.

## Connect the two servers

1. In Home Assistant, open your profile, then **Security > Long-lived access
   tokens > Create token**.
2. In Hydrogen, open **Settings > Add-ons > Home Assistant**, enter the URL
   (for example `http://192.168.1.10:8123`) and the token, then save and enable.

## Choose what to import

Lights, switches, input booleans, fans, climate, covers, locks, media players,
cameras and people come across. Sensors are limited to useful measurements
(temperature, humidity, power, energy, light level, air quality, battery and
similar). List entity IDs or prefixes such as `light., sensor.kitchen_` to
choose exactly what to import.

States are polled every 2 seconds (`HA_POLL`). Python dependencies come from the
hydrogen-home repository's `.venv` (`python3 -m venv .venv && .venv/bin/pip install ./sdk/python`).

[Run the bridge tests](../../#contributing) from the add-ons repository.
