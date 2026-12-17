# Shelly Gen 1 for Indigo

**Switch and watch the older Shelly devices from Indigo, straight over your home network.**

**Version:** 1.10.2 | **Author:** CliveS & Claude | **Needs:** Indigo 2022.1 or later

**[Read the full guide](https://highsteads.github.io/ShellyGen1/)** — setting up, what everything means, and what to do when something goes wrong.

---

## What it does

This plugin lets [Indigo](https://www.indigodomo.com) control the Shelly devices Shelly now calls **Gen 1**. It talks to each one directly over your home network, so there is no Shelly account involved and nothing goes out to the internet.

- **Switches Shelly relays** on and off from Indigo, a control page, a schedule or a trigger, the same as any other Indigo device. Every relay counts, so both halves of a Shelly 2.5 or UNI and all four on a 4Pro each get a device of their own, and one menu item makes them for you.
- **Shows the power and energy** of a relay that has its own meter, such as a Shelly 1PM, 2.5 or Plug S, in Indigo's own power and energy display, and keeps the energy total going when the Shelly restarts and its own count starts again from nought.
- **Shows the power of a Shelly EM or 3EM** as a device for each of its measuring channels: watts, volts, the energy used and the energy sent back, and on a 3EM the current and power factor too.
- **Shows the change within a second** when someone uses the wall switch or the Shelly app, because each relay tells Indigo the moment it switches.
- **Tells you who switched it** — Indigo, the wall switch, the Shelly app, the relay's own timer, or the relay starting up after a power cut — and can run a trigger when anything other than Indigo switches it.
- **Reports button presses** from a relay's input — short, long, double, triple and the two mixed ones — as a **Button Pressed** trigger, once you tick that on the device.
- **Warns of overpower and overtemperature** with a trigger, a line in the log, and two states on the relay.
- **Finds your Shellys for you.** **Plugins → Shelly Gen 1 → Discover Gen 1 Shellys** scans your network, says what it found, and can make the devices.
- **Works with a Shelly that has a password.** Put the login in `IndigoSecrets.py` or in Configure, and the plugin signs in with it, but only to a Shelly that says it has a login.
- **Shows what each Shelly says about itself** — its inputs as on/off states, Wi-Fi signal, how long it has been running, its own temperature, its firmware and whether a newer one is waiting, and up to three add-on temperature probes (five on a UNI) — with **Input Changed**, **Shelly Restarted** and **Firmware Update Available** triggers, and **Update Shelly Firmware** and **Restart Shelly** actions.
- **Pulses a relay** on for the number of seconds you choose and off again, which is what most garage door openers need. The Shelly does the timing, so it switches off on time even if Indigo is busy.
- **Reads the voltage on a Shelly UNI** every 30 seconds, with the date and time of the reading. I use it to watch the car's 12 volt battery.
- **Knows each Shelly by the number it was made with,** so if your router gives a Shelly a new address the plugin finds it again, and it never switches the wrong one.
- **Keeps the log tidy.** A Shelly has to miss three checks in a row before it is reported, and one that is often switched off, like a Shelly in a car, can be marked so its absence is not treated as a fault.

## Which Shellys it works with

| In Indigo | Your Shelly |
|---|---|
| **Shelly Relay (Gen 1)** | One relay of any Gen 1 Shelly with relays |
| **Shelly UNI ADC (Gen 1)** | The voltage input on a Shelly UNI |
| **Shelly EM / 3EM Meter Channel (Gen 1)** | One measuring channel of a Shelly EM (two) or 3EM (three) |

I only own a Shelly 1 and a Shelly UNI, and have switched only the UNI's first relay from Indigo, so everything else was built from Shelly's own documents and has not been proven on the real thing yet. That includes button presses, the overpower and overtemperature flags, discovery, the password, and everything new in 1.10.0 (inputs, Wi-Fi, running time, temperature, firmware, probes and the two new actions), none of which I have run against real hardware. When you add one, the plugin writes a line in the Event Log saying so, and I would be grateful to hear on the Indigo forum or here on GitHub whether it works, so I can mark it as proven.

| Your Shelly | Relays | Power and energy | Proven? |
|---|---|---|---|
| Shelly 1 | 1 | No, it has no meter | Proven here |
| Shelly UNI, relay 1 and its voltage input | 1 of 2 | No meter | Proven here |
| Shelly UNI, relay 2 | 1 of 2 | No meter | Built from the documents, not yet proven |
| Shelly 1PM, Shelly 1L | 1 | Yes | Built from the documents, not yet proven |
| Shelly 2 | 2 | No: it has one meter for both relays, so neither relay is given it | Built from the documents, not yet proven |
| Shelly 2.5, in relay mode | 2 | Yes, each relay its own | Built from the documents, not yet proven |
| Shelly 4Pro | 4 | Yes, each relay its own | Built from the documents, not yet proven |
| Shelly Plug, Plug S, Plug US | 1 | Yes | Built from the documents, not yet proven |
| Shelly EM, Shelly 3EM | 1 | Yes, as a meter device for each measuring channel (two on an EM, three on a 3EM) | Built from the documents, not yet proven |

For the newer Plus, Pro, Gen 3 and Gen 4 Shellys, use my other plugin, [Shelly Direct](https://github.com/Highsteads/ShellyDirect).

## Installing

1. Go to the [Releases page](https://github.com/Highsteads/ShellyGen1/releases/latest) and download `ShellyGen1.indigoPlugin.zip`
2. Unzip the downloaded file — you will get `ShellyGen1.indigoPlugin`
3. Double-click `ShellyGen1.indigoPlugin` — Indigo will install it automatically

## Setting it up

1. Open **Plugins → Shelly Gen 1 → Configure**, fill in **Indigo Server IP** with the network address of the Mac that runs Indigo, and click **Save**. The relays use it to tell Indigo when they switch.
2. Create a **New Device**, choose **Shelly Gen 1** and the model, and type in the Shelly's network address — the four numbers, such as `192.168.1.20`, that the Shelly app shows. Or choose **Plugins → Shelly Gen 1 → Discover Gen 1 Shellys**, tick **Make Devices**, and let the plugin find them and make the devices.
   If a Shelly has a password, enter it in Configure (or `SHELLY_GEN1_USERNAME` and `SHELLY_GEN1_PASSWORD` in `IndigoSecrets.py`, which are separate from Shelly Direct's login) first.
3. Switch the relay at the wall or in the Shelly app, and Indigo should show the change within a second.

The [full guide](https://highsteads.github.io/ShellyGen1/) goes through each step, explains every setting, and covers what to do if something does not work.

## What's new

**v1.10.2** — Discover with Make Devices no longer makes relay devices for a UNI that is only used for its voltage.

**v1.10.1** — Temperature and the probe readings appear only on a Shelly that has a sensor for them, so a Shelly 1 no longer shows a Temperature of 0.

**v1.10.0** — Inputs as on/off states with an **Input Changed** trigger, the Wi-Fi signal, how long each Shelly has been running with a **Shelly Restarted** trigger, the Shelly's own temperature, firmware waiting with its own trigger, add-on and UNI temperature and humidity probes, and **Update Shelly Firmware** and **Restart Shelly** actions, all read from the check the plugin already makes and none of it proven on real hardware yet. After a full review, a command whose reply goes missing is never sent again, and one Shelly that stops answering no longer holds up the others. The [version history](https://highsteads.github.io/ShellyGen1/changelog.html) has the rest.

**v1.9.0** — A password for protected Shellys, **Discover Gen 1 Shellys** on the Plugins menu, button presses from a relay's input as a **Button Pressed** trigger, overpower and overtemperature flags with their own trigger, and Shelly EM and 3EM meter channels as devices. All of it except the password was built from Shelly's own documents and has not been proven on real hardware yet, and the Event Log says so when you first use a model.

**v1.8.0** — Every relay on a Shelly, not just the first. A Shelly 2, 2.5 or UNI has two and a 4Pro has four, and until now Indigo could only reach relay 1. Each relay device has a new **Relay** setting (existing devices stay on relay 1, so nothing changes for them), and **Plugins → Shelly Gen 1 → Add Devices for Other Relays** makes a device for every relay that has none. A relay with its own meter now shows its power in watts and the energy it has used in kWh.

## Authors & licence

Vibed into existence by **CliveS**, who knew what he wanted, argued until he got it, and tested it on a real house. Typed at inhuman speed by **Claude** (Anthropic), who mostly did as it was told.

© 2026 CliveS · [MIT licence](LICENSE) — copy it, fork it, bend it, break it, fix it, ship it. If it breaks, you get to keep both pieces.
