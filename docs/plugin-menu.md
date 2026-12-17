---
title: The plugin menu
nav_order: 7
---

# The plugin menu

These are under **Plugins → Shelly Gen 1**.

| Menu item | What it does |
|---|---|
| **Toggle Timestamps in Log (on/off)** | Every line the plugin writes to the log starts with the time to the thousandth of a second, which helps when lining events up. This turns that on or off. It stays as you leave it. |
| **Discover Gen 1 Shellys...** | Opens a box with the subnets to scan, filled in from your settings, the Indigo server's own subnet and those of your devices, and a **Make Devices** tick. Type each subnet as its first three numbers, such as `192.168.1` or `192.168.1.x`; only whole private subnets (starting 10, 172.16 to 172.31, or 192.168) can be scanned. The scan asks every address on each subnet (up to four) and takes a few seconds for each. The Event Log then lists the Gen 1 Shellys it found in plain words: which already have a device, which have none, and which models this plugin does not support yet. Newer Plus, Pro and Gen 3 Shellys are not listed, because they belong to Shelly Direct. With **Make Devices** ticked it also makes a device for every relay, and every meter channel on an EM or 3EM, that has none yet, including the missing ones on a Shelly that already has some. A Shelly whose only device here is a UNI voltage device gets no relay devices: add one by hand if you want to switch its relays. Only one search runs at a time. A Shelly set to drive a roller blind gets nothing. A Shelly with a password needs it entered in Configure first, or the number of relays comes from its model. |
| **Add Devices for Other Relays** | For a Shelly with more than one relay, such as a Shelly 2.5, a UNI or a 4Pro. It asks each Shelly you already have a relay device for how many relays it has, and makes a device for every relay that has none, in the same folder, named after your device with "- Relay 2" and so on. Run it again and it makes nothing new. The Event Log says what it made, and names any Shelly that did not answer or is set up for a roller blind. With no Shelly relay device at all it has nothing to copy from, and says so: make one device for the Shelly first. |
| **Accept Replaced Shellys** | For when you have fitted a new Shelly in place of an old one at the same address. The device shows **wrong device**, because the new Shelly has a different identity. This takes the new Shelly as the right one for every device showing **wrong device**, and says which in the log. If nothing is waiting to be accepted, it says so. |
| **Show Plugin Info** | Writes the plugin's version and details of your Mac and Indigo to the log, which is useful to include if you ask for help on the Indigo forum. |
