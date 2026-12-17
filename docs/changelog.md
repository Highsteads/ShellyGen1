---
title: Version history
nav_order: 9
---

# Version history

The newest version is at the top.

## 1.10.2 — 17 December 2026

- **Discover leaves a UNI used for its voltage alone.** With **Make Devices** ticked, 1.10.0 would make relay devices for a UNI whose only device was its voltage device, such as one watching a car battery. Now a Shelly whose only devices here are of a kind Discover does not make gets nothing more, and the Event Log says so. A Shelly with a relay or meter device still gets its missing ones, and a new UNI with no device still gets its relays.

## 1.10.1 — 17 December 2026

- **Temperature and the probe readings now appear only on a Shelly that has them.** In 1.10.0 every relay and UNI device showed Temperature and the probe readings, and a Shelly with no sensor showed them as 0, which looked like a real reading. Now each one appears on the device the first time the Shelly gives a reading for it, and the Event Log says so once. A Shelly 1 with no add-on shows none of them. Nothing else changes.

## 1.10.0 — 17 December 2026

New, read from the check the plugin already makes every 30 seconds, so nothing extra is asked of your Shellys. All of it was built from Shelly's own documents and is **not yet proven** on real hardware; see [Your devices](devices.md).

- **Inputs as states.** A relay shows whether its input is on or off, a UNI shows both of its inputs, and relay 1 shows the low-power switch add-on. A new **Input Changed** trigger runs when one turns on or off.
- **Wi-Fi signal**, in dBm and in words: good, fair or weak.
- **How long the Shelly has been running**, and a new **Shelly Restarted** trigger for when that goes back. It never runs on the first check after the plugin starts, and the Event Log stays quiet about it.
- **The Shelly's own temperature** on a model that measures it.
- **Firmware**: the version running, whether a newer one is waiting, and a new **Firmware Update Available** trigger that runs once for each new version.
- **Update Shelly Firmware** and **Restart Shelly** actions. Each checks the Shelly's MAC address first and is sent once, never again after a lost reply.
- **Add-on and UNI probes**: up to three temperature probes on a relay, five on a UNI, and a humidity probe. A probe with no reading shows blank.
- On a Shelly with several relays, only relay 1's device carries what the Shelly says about itself, and on a UNI with a relay device and a voltage device only the relay device raises the restart and firmware events, so one restart is one event.
- These details are written separately from the relay's on/off state and readings, so nothing new can hold those up. SQL Logger skips the running time and the Wi-Fi figure, and the words shown for them. A probe is shown blank only once the plugin has seen it give a reading, so an upgrade writes nothing to a device with no probe.
- A switch or pulse the Shelly refused, or stopped for a login, is no longer counted as Indigo's when the relay next changes.

Changed after a full review of the plugin:

- **Commands are sent once.** A switch, toggle or pulse whose reply goes missing is never sent again, because the Shelly may already have acted and a second toggle would undo it, or a garage door would move twice. The log says the reply went missing and the plugin reads the relay to show what really happened. Pulse Relay is not sent to a device switched off in Indigo.
- **One Shelly that has stopped answering no longer holds up the others.** The plugin checks up to four Shellys at a time, and still says only once when one goes and once when it comes back.
- **A reply cut off part way, or one the plugin cannot use**, counts as a failed check, and three in a row show **bad reply** with one line saying what was wrong, instead of a warning every 30 seconds.
- **Report Button Presses takes effect as soon as you save** the device, and the new **Presses Counted** state goes up with every press. Deleting a relay device takes its addresses out of the Shelly.
- **The plugin talks to each Shelly directly**, never through a proxy set on the Mac, and does not follow a Shelly that tries to send it elsewhere, so the login can only go to the Shelly itself. Saving **Configure** makes the plugin ask each Shelly again whether it has a login.
- **Discover** makes only the devices that are missing, runs one search at a time, takes subnets typed as `192.168.1.x`, and searches your own subnets as well as any you add.
- **The listener for instant updates** drops a connection that sends nothing, and no longer prints error dumps.
- **An EM total that steps back** carries on from the last total instead of counting it twice.
- **A mistake in IndigoSecrets.py** gets one line in the log, with its line number, and the plugin carries on with its Configure settings.
- **The example IndigoSecrets file** now sits beside the plugin on GitHub rather than inside it, and lists every key the plugin reads.

## 1.9.0 — 10 December 2026

- **A password for protected Shellys.** A Gen 1 Shelly can have a login set. Put it in `IndigoSecrets.py` (`SHELLY_GEN1_USERNAME` and `SHELLY_GEN1_PASSWORD`, separate from Shelly Direct's keys) or in **Configure**, and the plugin signs in with it, but only to a Shelly whose `/shelly` page says it has a login, or that has answered 401. It never sends it to the open `/shelly` page, nor to a Shelly that says it has none, so a scan cannot hand it to a stranger. A Shelly that refuses the login gets one plain line in the Event Log saying so, instead of looking switched off.
- **Plugins → Shelly Gen 1 → Discover Gen 1 Shellys.** Scans up to four subnets for Gen 1 Shellys, lists each in plain words, and says which already have a device. Tick **Make Devices** and it makes a device for every relay, and for every meter channel on an EM or 3EM, of each one that has none. Newer Plus, Pro and Gen 3 Shellys are left for Shelly Direct.
- **Button presses.** A relay device has a new **Report Button Presses** setting. Ticked, the relay's input tells Indigo about short, long, double and triple presses and the two mixed ones, through the Shelly's own action settings. They arrive as the new **Button Pressed** trigger, and as the **Last Press** and **Last Press Time** states.
- **Overpower and overtemperature.** The flags the Shelly keeps are now states on the relay. When one goes from clear to set, the Event Log says so in words and the new **Overpower or Overtemperature** trigger runs.
- **Shelly EM and 3EM meters.** A new device type, **Shelly EM / 3EM Meter Channel (Gen 1)**, for each measuring channel. It shows watts, volts, the energy used and the energy sent back, reactive power on an EM, and current and power factor on a 3EM, in Indigo's own power and energy display. The Shelly counts these in watt-hours, and the plugin carries the total over a restart as it does for a relay's meter.
- **None of the new parts have run on real hardware.** I have no EM, 3EM, i3 or protected Shelly. They were built from Shelly's own documents. The Event Log says so the first time a model is used and asks for a report, and the [Your devices](devices.md) page marks each one **Built from the documents, not yet proven**.

## 1.8.0 — 7 December 2026

- **Every relay on a Shelly, not just the first.** A Shelly 2, 2.5 or UNI has two relays and a 4Pro has four, and until now Indigo could only reach relay 1. Each relay device has a new **Relay** setting. Devices you already have stay on relay 1, so nothing changes for them.
- **Two devices can share a Shelly** as long as they drive different relays. Two devices on the same relay of the same Shelly are still refused, so a copied device cannot end up switching the original's relay.
- **Plugins → Shelly Gen 1 → Add Devices for Other Relays** makes a device for every relay that has none yet, in the same folder as the device you already have, named after it with "- Relay 2" and so on.
- **Power and energy.** A relay with its own meter (Shelly 1PM, 1L, 2.5, 4Pro, Plug, Plug S) shows the watts it is drawing and the energy it has used in kWh, in Indigo's own power and energy display. A Shelly counts in watt-minutes and starts again from nought when it restarts, and the plugin turns that into a total that keeps going. **Reset Energy** in Indigo starts the total again from nought.
- **Models I do not own** were built from Shelly's own documents, and so was the UNI's second relay, which I have not yet switched from Indigo. When you add one, the Event Log says so and asks you to report back. The [Your devices](devices.md) page marks each one **Proven here**, **Proven by a user** or **Built from the documents, not yet proven**.
- **Changes from an independent review before release.** Push addresses a device left on another relay are cleared and the Shelly is read back to prove it, and an action already clear is left alone. A Shelly that will not let go of an old address at two separate checks is named once in the Event Log, with how to clear it by hand, and left alone until the plugin restarts or the device's relay or address changes; an Energy Reset can no longer be undone by a reading taken at the same moment; two settings saved at once no longer lose one of them; and **Add Devices for Other Relays** says why when it makes nothing.

## 1.7.1 — 3 December 2026

Send Status Request now works on a Shelly UNI. Indigo sends it through a route the plugin did not handle, so the Event Log said the plugin "does not define method actionControlUniversal" and nothing was asked of the Shelly. It now reads the device straight away, as it already did for a relay.

## 1.7.0 — 27 September 2026

- **A Shelly that has stopped answering stays marked unreachable** until the plugin has checked it and had a proper answer. Before, switching the relay at the wall or from Indigo cleared the red mark, and if the Shelly then went quiet again it stayed clear, so Device Health Monitor and anything else watching for failed devices could miss a dead Shelly altogether.
- **A different Shelly at a device's address is shown as the wrong device again** once it answers after a spell away. Before, it stayed marked unreachable, which sent you looking for a Shelly that was there all along.

## 1.6.1 — 27 September 2026

Fixes from an independent review of 1.6.0.

- **A copied device no longer ends up controlling the original's Shelly.** Giving a device a new address clears the Shelly it was tied to, two devices of the same kind cannot share an address, and the search for a lost Shelly never moves a device onto another device's address.
- **Last Switched By holds.** It only changes when the relay switches, and a switch made by Indigo shows as Indigo.
- **A replaced Shelly can be accepted** with **Plugins → Shelly Gen 1 → Accept Replaced Shellys**. Before, a new Shelly at the same address was refused for good.
- **Changes to the instant-update settings take effect as soon as you click Save,** and switching instant updates off takes the plugin's address back out of every relay, leaving anyone else's.
- **An action you switched off in a Shelly stays off,** and a full action says in the log which address it removed.
- **A switch at the wall can no longer be undone by an older reading** arriving a moment later, and a disabled device ignores calls from its relay.

## 1.6.0 — 27 September 2026

- **Relays tell Indigo the moment they switch,** so a change at the wall or in the Shelly app shows within a second instead of within 30 seconds.
- **Each Shelly is known by the number it was made with,** so a Shelly given a new address by the router is found again, and a different Shelly at the same address is never switched by mistake.
- **Last Switched By** shows who switched each relay, and a new **Switched Outside Indigo** trigger runs when anything but Indigo switches it.
- **Pulse Relay has a length in seconds.** Actions made before this version pulse for two seconds until you open them and click OK.

## 1.5.3 — 27 September 2026

- The plugin keeps checking your Shellys even if one of them causes an error. Before, one error could stop all checking until the plugin was restarted.
- A Shelly that is away no longer holds up Indigo when the plugin starts.
- **Send Status Request** works on a relay. It used to do nothing.
- After a pulse, Indigo shows the relay off again as soon as it switches off, rather than up to 30 seconds later.
- The device settings insist on a real network address, and a device without one says so once, not every 30 seconds.
- A Shelly is only called unreachable after three missed checks in a row. One flaky garage light had logged five warnings in 25 minutes, each time answering again 30 seconds later.
- Every on and off goes to the plugin's own log, with a setting to show them in the Event Log as well.
- **Last Update** shows the date as well as the time.

## 1.5.2 — 23 September 2026

A voltage reading is saved as one row in SQL Logger's history, not two. Before, the time of each reading was saved as a separate row every 30 seconds. The voltage history is exactly as before.

## 1.5.1 — 11 September 2026

The plugin carries a note of where its code lives on GitHub, the same way other Indigo plugins do. Nothing else changed.

## 1.5.0 — 15 August 2026

New **Often Unpowered** setting for a Shelly that is away or switched off much of the time, such as one in a car. Its absence is logged as an ordinary note rather than a warning, and it still shows as unreachable in the device list.

## 1.4.3 — 8 August 2026

The **About** item in the Plugins menu opens this project's page. It went nowhere before.

## 1.4.2 — 21 July 2026

Log lines no longer come out with the time printed twice, and a setting saved as the word "false" is read as off.

## 1.4.1 — 21 July 2026

Warnings and errors appear in the Event Log as warnings and errors. Before, they all appeared as ordinary lines.

## 1.3 — 29 May 2026

A Shelly that misses one check gets a second chance before it is called unreachable, and a Shelly that stays away is logged once when it goes and once when it comes back, rather than on every check.

## 1.1 — 23 May 2026

Every log line starts with the time to the thousandth of a second, with a menu item to turn that off.

Earlier versions are not recorded.
