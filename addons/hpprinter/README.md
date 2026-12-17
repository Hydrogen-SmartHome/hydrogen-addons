# HP printer

Reads ink or toner levels, status (ready, printing, sleeping, needs attention)
and the page count straight from the printer's built-in web service. No HP
account, no cloud, no login. Works with most OfficeJet, ENVY, DeskJet and
LaserJet printers from the last decade.

"Printer needs attention" turns on when a cartridge drops below the low level
(15% by default) or the printer reports a problem such as an empty tray or a
jam, so an automation can notify you. When the printer is switched off its
sensors show as unavailable.

Setup: **Settings → Add-ons → HP printer**, enter the printer's IP address
(give it a fixed address in your router), save and enable.

Run tests with `python3 -m unittest discover -s addons/hpprinter` from the add-ons repository.
