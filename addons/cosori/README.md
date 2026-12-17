# Cosori air fryer

[All add-ons](../../) &nbsp; | &nbsp; [Settings fields](addon.json) &nbsp; | &nbsp; [Source](cosori.py)

| Basket reading | What it tells you |
| --- | --- |
| Status | Idle, preheating, cooking, paused, drawer out or done |
| Time | Minutes left in the current program |
| Temperature | The reading reported by the model |

Use the status sensor's `done` event to send a notification or announce "Fries are ready" on a speaker.

> [!IMPORTANT]
> Turning off the **cooking** switch ends the cook. Check the basket and press Start on the appliance. Hydrogen cannot start a cook.

Supports single-basket fryers and the dual fryers (TwinFry, Dual Blaze) that
[pyvesync](https://github.com/webdjoe/pyvesync) 3.6 knows. Cosori fryers only
talk to the VeSync cloud, so this add-on uses your Cosori app login and needs
internet.

## Connect VeSync

pyvesync 3 needs Python 3.11 or newer, so this add-on has its own environment.
In the installed add-on folder (`integrations/cosori` in hydrogen-home):

```sh
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt ../../sdk/python
```

Then open **Settings > Add-ons > Cosori air fryer**, enter your Cosori app
email and password, save and enable. Hydrogen uses the add-on's `.venv`
automatically.

## Verify the bridge

Run tests with `python3 -m unittest discover -s addons/cosori` from the add-ons repository.
