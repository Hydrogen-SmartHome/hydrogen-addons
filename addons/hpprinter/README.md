# HP printer

[All add-ons](../../) &nbsp; | &nbsp; [Settings fields](addon.json) &nbsp; | &nbsp; [Source](hpprinter.py)

Reads ink or toner levels, status (ready, printing, sleeping, needs attention)
and the page count straight from the printer's built-in web service. No HP
account, no cloud, no login. Works with most OfficeJet, ENVY, DeskJet and
LaserJet printers from the last decade.

## When to send a refill alert

"Printer needs attention" turns on when a cartridge drops below the low level
(15% by default) or the printer reports a problem such as an empty tray or a
jam, so an automation can notify you. When the printer is switched off its
sensors show as unavailable.

## Set up the printer

Open **Settings > Add-ons > HP printer**, enter the printer's IP address
(give it a fixed address in your router), save and enable.

## Verify the bridge

Run tests with `python3 -m unittest discover -s addons/hpprinter` from the add-ons repository.
