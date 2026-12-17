# Mac presence and power

[All add-ons](../../) &nbsp; | &nbsp; [Settings fields](addon.json) &nbsp; | &nbsp; [Source](mac.py)

## Signals and permissions

- **In use:** someone typed or moved the mouse in the last 2 minutes and the
  screen isn't locked. Handy for "nobody's at the desk" automations.
- **Screen:** locked or unlocked. Locking from Hydrogen turns the display off;
  the Mac locks if *Require password immediately* is set in Lock Screen
  settings. Unlocking only works at the Mac.
- **Battery** and **charging** on MacBooks.
- **Awake** (optional): turning it off puts the Mac to sleep. Off by default;
  set `MAC_ALLOW_SLEEP=1` to allow it.

When a Mac sleeps or shuts down, its sensors show as unavailable.

## On the Mac that runs Hydrogen

Open **Settings > Add-ons > Mac** and enable it.

## Run on a second Mac

<details>
<summary>Broker login and LaunchAgent configuration</summary>

1. On the Hydrogen server, add a broker login for the Mac to
   `data/mqtt_users.json`, e.g. `"mac-mini": "a-long-random-password"`, and
   restart Hydrogen.
2. On the other Mac:

   ```sh
   python3 -m venv ~/.hydrogen-mac
   ~/.hydrogen-mac/bin/pip install "git+https://github.com/Hydrogen-SmartHome/hydrogen-home#subdirectory=sdk/python"
   mkdir -p ~/.hydrogen-mac/app && cp mac.py ~/.hydrogen-mac/app/
   ```

3. Start it at login with a LaunchAgent. Save as
   `~/Library/LaunchAgents/home.hydrogen.mac.plist`, fill in the address and
   password, then run `launchctl load ~/Library/LaunchAgents/home.hydrogen.mac.plist`:

   ```xml
   <?xml version="1.0" encoding="UTF-8"?>
   <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
   <plist version="1.0"><dict>
     <key>Label</key><string>home.hydrogen.mac</string>
     <key>ProgramArguments</key><array>
       <string>/Users/YOU/.hydrogen-mac/bin/python</string>
       <string>/Users/YOU/.hydrogen-mac/app/mac.py</string>
     </array>
     <key>EnvironmentVariables</key><dict>
       <key>H2_MQTT_HOST</key><string>192.168.1.10</string>
       <key>H2_MQTT_USER</key><string>mac-mini</string>
       <key>H2_MQTT_PASSWORD</key><string>a-long-random-password</string>
     </dict>
     <key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
   </dict></plist>
   ```

</details>

## Verify the bridge

Run tests with `python3 -m unittest discover -s addons/mac` from the add-ons repository.
