# Cosori air fryer

For each basket: status (idle, preheating, cooking, paused, basket out, done…),
minutes left and temperature. When food is ready the status sensor fires a
`done` event, so an automation can say "Fries are ready" on a speaker or send a
notification. The **cooking** switch ends a cook when turned off.

Starting a cook from Hydrogen is deliberately not possible: a heating appliance
shouldn't be switched on remotely without someone checking the basket.

Supports single-basket fryers and the dual fryers (TwinFry, Dual Blaze) that
[pyvesync](https://github.com/webdjoe/pyvesync) 3.6 knows. Cosori fryers only
talk to the VeSync cloud, so this add-on uses your Cosori app login and needs
internet.

## Setup

pyvesync 3 needs Python 3.11 or newer, so this add-on has its own environment.
In the installed add-on folder (`integrations/cosori` in hydrogen-home):

```sh
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt ../../sdk/python
```

Then open **Settings → Add-ons → Cosori air fryer**, enter your Cosori app
email and password, save and enable. Hydrogen uses the add-on's `.venv`
automatically.

Run tests with `python3 -m unittest discover -s addons/cosori` from the add-ons repository.
