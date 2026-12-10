---
title: Version history
nav_order: 9
---

# Version history

The newest version is at the top.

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
