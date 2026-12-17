---
title: Settings
nav_order: 6
---

# Settings

## The plugin's settings

Open these with **Plugins → Shelly Gen 1 → Configure**. They apply to every Shelly.

| Setting | What it does |
|---|---|
| **Instant Updates from Relays** | Ticked, each relay tells Indigo the moment it switches. Unticked, the plugin takes its address back out of every relay and relies on the 30-second checks. It is ticked to start with, and a change takes effect as soon as you click Save. |
| **Indigo Server IP** | The network address of the Mac that runs Indigo, such as `192.168.1.5`. The relays call this address when they switch. Without it the relays still work, they just are not instant. |
| **Listening Port** | The port number on that Mac that the relays call, 8179 to start with. Only change it if something else on the Mac already uses 8179. My Shelly Direct plugin uses 8178, so the two can run together. |
| **Shelly User Name** and **Shelly Password** | Only for Shellys that have a login set. The plugin signs in to every Shelly with this one login, so set the same one on each. With no password the plugin sends nothing. A blank user name means `admin`, the Shelly's own default. The password box hides what you type. |
| **Debug Logging** | Adds a line to the Event Log for every reading the plugin takes. Only useful when chasing a problem, as it adds a lot of lines. |
| **Show Device Activity in the Indigo Event Log** | Every on and off command is always written to the plugin's own log file. Tick this to see them in the Indigo Event Log as well. Warnings, errors and relay pulses always appear there whatever this is set to. |

### Keeping the server address in one file

If you run several of my plugins, you can keep the Indigo server's address in one shared file instead of typing it into each plugin. The file is called `IndigoSecrets.py` and lives in `/Library/Application Support/Perceptive Automation/`. If you do not have the file yet, make it with a text editor and put in the line `INDIGO_SERVER_IP = "192.168.1.5"`, with your own address. A blank example of every line this plugin reads, `IndigoSecrets_example.py`, is on the [GitHub page](https://github.com/Highsteads/ShellyGen1/blob/main/IndigoSecrets_example.py) beside the plugin, not inside it.

When the file has the address, it is used, whatever the Configure box says.

The file can hold the Shelly login too, as `SHELLY_GEN1_USERNAME` and `SHELLY_GEN1_PASSWORD`, separate from the two lines my Shelly Direct plugin reads, so a Gen 2 login is never sent to a Gen 1 Shelly. The plugin sends it only to a Shelly that says it has a login. When the file has a password, it is used and the Configure boxes are ignored. `SHELLY_DISCOVERY_SUBNETS` (for example `"192.168.1, 10.0.1"`) sets the subnets **Discover Gen 1 Shellys** starts with. The Indigo server's own subnet and those of the devices you already have are offered after them.

## Each device's settings

Open these by double-clicking a Shelly device in Indigo.

| Setting | What it does |
|---|---|
| **IP Address** | The Shelly's network address. It must be a real address, and no other device of the same kind can use it, except that relay devices may share one if they drive different relays. If you change it, the plugin learns the new Shelly's identity, as [How it works](how-it-works.md) explains. |
| **Relay** | Relay devices only. Which of the Shelly's relays this device switches: relay 1 on a single-relay Shelly, relay 1 or 2 on a Shelly 2, 2.5 or UNI, up to relay 4 on a 4Pro. Two devices can share an address as long as they drive different relays. Changing it starts the device's energy total again from the new relay's meter. |
| **Report Button Presses** | Relay devices only. Tick to have the relay's input report presses to Indigo, for the **Button Pressed** trigger. The Shelly's input must be set to a momentary button. Needs **Instant Updates from Relays** on. |
| **Meter Channel** | Meter devices only. Which of the Shelly EM's two channels or the 3EM's three this device reads. Two meter devices cannot read the same channel of one Shelly. |
| **Often Unpowered** | Tick this for a Shelly that is away or switched off much of the time — in a car, or on a plug that is switched off at the wall. When it does not answer, the Event Log says so as an ordinary note rather than a warning, and the plugin does not go looking for it on the network. It still shows as unreachable in the device list, so anything that watches for failed devices can still see it. |
