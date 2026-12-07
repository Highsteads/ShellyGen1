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
| **Power** | Only on a relay with its own meter. The watts the relay's load is drawing now, read every 30 seconds and whenever the relay switches. |
| **Energy** | Only on a relay with its own meter. The energy used, in kWh. The Shelly counts in watt-minutes and starts again from nought whenever it restarts, so the plugin carries on from the last total instead, so a power cut does not wipe it. Indigo's **Reset Energy** starts it again from nought. |

The first time the plugin sees a meter on a relay, the Event Log says the device now shows its power and energy. A Shelly 1 has no meter, and a Shelly 2 has one meter for both of its relays, so neither of its relays is given it.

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
| Shelly EM, Shelly 3EM | 1 | Not yet: their meters are not tied to the relay | Built from the documents, not yet proven |

A Shelly 2 or 2.5 set up for a roller blind has no separate relays. The device then says so once in the Event Log. Switch the Shelly to relay mode in its own settings to use it here.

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
