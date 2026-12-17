---
title: Your devices
nav_order: 3
---

# Your devices

Each Shelly you add becomes one Indigo device. This page explains what each one shows.

## Shelly Relay (Gen 1)

For one relay of a Gen 1 Shelly. A Shelly 1, 1PM or Plug has one relay, a Shelly 2, 2.5 or UNI has two and a Shelly 4Pro has four, and each relay gets a device of its own. The device's **Relay** setting says which one it drives. Devices made before version 1.8 drive relay 1, as they always did.

Once you have a device for relay 1, **Plugins → Shelly Gen 1 → Add Devices for Other Relays** makes the rest. You can also make one yourself: add another **Shelly Relay (Gen 1)** device with the same address and choose its relay.

You control it with Indigo's usual **Turn On**, **Turn Off** and **Toggle**, from the device list, a control page, a schedule, a trigger or an action group.

What it shows in Indigo:

| Shown as | What it means |
|---|---|
| **On / Off** | Whether the relay is on or off right now. It changes the moment the relay switches, however it was switched. |
| **Last Switched By** | Who or what switched it last: **Indigo**, **the switch wired to the device**, **the Shelly app**, **the device's own timer**, **the device starting up** (after a power cut), or **another app on the network** (anything else that sent it a command). If the Shelly ever reports something the plugin does not know, it is shown in quotes, as the Shelly gave it. |
| **Last Press** and **Last Press Time** | Only when **Report Button Presses** is ticked. What the relay's input last reported, such as "a long press", and when. |
| **Presses Counted** | Only when **Report Button Presses** is ticked. Goes up by one with every press, so two of the same press in one second still change a state. It starts from nought, and counts only presses Indigo heard. |
| **Overpower** and **Overtemperature** | On a Shelly that reports them. **True** when the Shelly says the load drew more than it allows, or that the Shelly itself has overheated. A Shelly keeps the overpower flag set until it is switched again. |
| **Power** | Only on a relay with its own meter. The watts the relay's load is drawing now, read every 30 seconds and whenever the relay switches. |
| **Energy** | Only on a relay with its own meter. The energy used, in kWh. The Shelly counts in watt-minutes and starts again from nought whenever it restarts, so the plugin carries on from the last total instead, so a power cut does not wipe it. Indigo's **Reset Energy** starts it again from nought. |

The first time the plugin sees a meter on a relay, the Event Log says the device now shows its power and energy. A Shelly 1 has no meter, and a Shelly 2 has one meter for both of its relays, so neither of its relays is given it.

### Button presses

Tick **Report Button Presses** in the device's settings and save, and the relay's input tells Indigo about each press from then on. The Shelly must have its input set to a **momentary** button in its own settings. A toggle switch sends no presses, and Indigo already hears about that change as the relay switching. The plugin sets the Shelly's own action addresses for the presses its model has: short and long on most, and on the i3 also double, triple and the two mixed ones. A Shelly Plug has none. Untick it and the plugin takes its addresses out again, leaving anyone else's alone. If presses cannot work, because **Instant Updates from Relays** is off or the Shelly has no press actions, the log says so once. If you delete a relay device, the plugin takes its addresses out of the Shelly too.

Each press sets the **Last Press** states and runs any **Button Pressed** trigger that matches. See [Actions and triggers](actions-and-triggers.md).

### Which models are proven

I own a Shelly 1 and a Shelly UNI, and have switched only the UNI's first relay from Indigo, so everything else was built from Shelly's own documents and has not been tried on the real thing yet. When you add a device for one of them, the Event Log says so and asks you to report back on the Indigo forum or on GitHub, so it can be marked as proven.

Each row carries one of three marks: **Proven here** (seen working on my own Shellys), **Proven by a user** (with the date of the report), or **Built from the documents, not yet proven**.

| Your Shelly | Relays | Power and energy | Proven? |
|---|---|---|---|
| Shelly 1 | 1 | No, it has no meter | Proven here |
| Shelly UNI, relay 1 and its voltage input | 1 of 2 | No meter | Proven here |
| Shelly UNI, relay 2 | 1 of 2 | No meter | Built from the documents, not yet proven |
| Shelly 1PM, Shelly 1L | 1 | Yes | Built from the documents, not yet proven |
| Shelly 2 | 2 | No: one meter for both relays | Built from the documents, not yet proven |
| Shelly 2.5, in relay mode | 2 | Yes, each relay its own | Built from the documents, not yet proven |
| Shelly 4Pro | 4 | Yes, each relay its own | Built from the documents, not yet proven |
| Shelly Plug, Plug S, Plug US | 1 | Yes | Built from the documents, not yet proven |
| Shelly EM, Shelly 3EM | 1 | Yes, on their own meter devices (below) | Built from the documents, not yet proven |

A Shelly 2 or 2.5 set up for a roller blind has no separate relays. The device then says so once in the Event Log. Switch the Shelly to relay mode in its own settings to use it here.

## Shelly EM / 3EM Meter Channel (Gen 1)

For one measuring channel of a Shelly EM (it has two) or a 3EM (it has three). Each channel gets a device of its own, and **Meter Channel** says which. The EM's relay is an ordinary **Shelly Relay (Gen 1)** device. **Plugins → Shelly Gen 1 → Discover Gen 1 Shellys** makes all of them for you.

What it shows in Indigo:

| Shown as | What it means |
|---|---|
| **Summary** | The watts and volts in words, such as "1234 W at 231 V". This is what the device list shows. |
| **Power** and **Energy** | In Indigo's own power and energy display. The watts now, and the energy used in kWh. The Shelly keeps its own total for the meter's whole life. If that total ever goes backwards, the plugin carries on from its last total rather than counting it twice. **Reset Energy** starts it again from nought. |
| **Energy Returned** | The energy the channel has sent back, in kWh. This matters if you have solar. |
| **Voltage** | The volts on the channel. |
| **Reactive Power** | An EM only, in var. |
| **Current** and **Power Factor** | A 3EM only, in amps and as a number from 0 to 1. |

A channel the Shelly reports as not working, such as a 3EM phase with nothing wired to it, shows no reading and the device says nothing about it. A channel the Shelly does not have, such as channel 3 on an EM, is said once in the Event Log.

Nobody has run this against a real EM or 3EM yet, including me. The Event Log says so the first time one starts and asks for a report.

## Shelly UNI ADC (Gen 1)

For a Shelly UNI, reading the voltage on its analogue input. I use one to watch the 12 volt battery in the car, so I know when it is getting low.

What it shows in Indigo:

| Shown as | What it means |
|---|---|
| **Voltage** | The voltage the UNI measured, to two decimal places. This is what the device list shows. |
| **Last Update** | The date and time of the last reading, such as `27-09-2026 09:15:04`. If the Shelly is away — the car is out, say — this tells you how old the voltage is. |

The UNI's voltage is read every 30 seconds. SQL Logger keeps a history of the voltage but not of the Last Update time, which would only fill the history with a row every 30 seconds for no benefit.

## When a Shelly cannot be reached

If a Shelly misses three checks in a row, about a minute and a half, the device shows **unreachable** in red in the device list, and the Event Log has one line saying so. When it answers the plugin's next check the red clears and the log says it is back. Switching the relay at the wall or from Indigo does not clear it on its own, because only a proper check shows the Shelly is really back.

If the device is marked **Often Unpowered**, the same thing happens, but the log line is an ordinary note rather than a warning — it is still shown as unreachable, so anything that watches for failed devices still sees it.

If a different Shelly is answering at the device's address, the device shows **wrong device** in red. The [How it works](how-it-works.md) page explains why, and what happens next.
