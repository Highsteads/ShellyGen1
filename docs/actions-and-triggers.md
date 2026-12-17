---
title: Actions and triggers
nav_order: 5
---

# Actions and triggers

## Switching a relay

A Shelly relay answers Indigo's standard **Turn On**, **Turn Off** and **Toggle**, wherever you use them — a control page, a schedule, a trigger or an action group. **Send Status Request** asks the Shelly for its state there and then, rather than waiting for the next check.

A command is sent once and never repeated. If the Shelly's reply goes missing, the relay may have switched anyway, and sending it again could toggle it back. So the Event Log says the reply went missing, and the plugin reads the relay to show what really happened.

## Pulse Relay

**Pulse Relay** switches a relay on and switches it off again after the number of seconds you choose. The Shelly does the timing itself, so the relay still switches off on time even if Indigo is busy or the network drops for a moment.

It is what most garage door openers need — they want a short press of their button, not a switch left on.

To use it, add an action and choose **Device Actions → Pulse Relay**, pick the relay, and set **Seconds**. Two seconds suits most openers. You can use anything from half a second to an hour.

As soon as the relay switches off again, Indigo shows it off.

If you made a Pulse Relay action with a version before 1.6, open it once and click **OK**, so Indigo stores the number of seconds. Until you do, it pulses for two seconds, as it always did.

## Switched Outside Indigo

This trigger runs when a relay switches and Indigo did not switch it — someone used the wall switch or the Shelly app, the relay's own timer ran out, or it came back on after a power cut.

To use it, create a new trigger, set its type to **Shelly Gen 1 → Switched Outside Indigo**, and choose a relay, or **Any Relay**. Then add whatever you want to happen.

For example, if someone switches the garage lights on at the wall, you could have Indigo switch them off again after half an hour.

The relay's **Last Switched By** state tells you what switched it, if your action needs to know.

## Button Pressed

This trigger runs when a relay's input reports a press. Choose a relay, or **Any Relay**, and the press you want: any press, a short press, a long press, a double press, a triple press, a short press then a long one, or a long press then a short one. Which presses a Shelly can report depends on its model.

The device must have **Report Button Presses** ticked, and its input set to a momentary button in the Shelly's own settings. See [Your devices](devices.md).

If a trigger names a relay that has since been deleted, it can never run, and the log says so when the plugin starts. Open the trigger and choose the relay again.

For example, a double press of a button wired to a Shelly 2.5 could switch a whole room off. The relay's **Last Press** state says what the press was, if your action needs to know.

## Overpower or Overtemperature

This trigger runs when a relay reports overpower or overtemperature, going from clear to set. It does not run again while the flag stays set, and it does not run for a flag that was already set when the plugin started. The Event Log says in words which it was, and the relay's **Overpower** and **Overtemperature** states say too.

Create it with type **Shelly Gen 1 → Overpower or Overtemperature**, and choose a relay or **Any Relay**.

## Input Changed

New in 1.10.0, and **Built from the documents, not yet proven**. This trigger runs when a Shelly input goes on or off: a relay's own input, either of a UNI's two inputs, or the low-power switch add-on. Choose a device or **Any Shelly Device**, which input, and whether it should run when the input turns on, turns off, or either.

The plugin sees an input at each check, every 30 seconds or when a relay calls in, so a quick press can come and go between two checks. For presses, use **Button Pressed**. It never runs on the first check after the plugin starts, because there is nothing to compare with.

## Shelly Restarted

New in 1.10.0, and **Built from the documents, not yet proven**. This trigger runs when a Shelly's own running time goes back, which means it has restarted: a power cut, a firmware update, or someone pulling the plug. Choose a device or **Any Shelly Device**. It never runs on the first check after the plugin starts. The Event Log stays quiet about it, so a Shelly that is often unpowered, like one in a car, does not fill the log. On a UNI with both a relay device and a voltage device, the trigger names the relay device.

## Firmware Update Available

New in 1.10.0, and **Built from the documents, not yet proven**. This trigger runs once for each new firmware version a Shelly says is waiting. Choose a device or **Any Shelly Device**.

## Update Shelly Firmware and Restart Shelly

New in 1.10.0, and **Built from the documents, not yet proven**. Two device actions, under **Device Actions**:

- **Update Shelly Firmware** asks the Shelly to fetch and install the newest firmware from Shelly, then restart. It is off the network for a minute or two. Gen 1 Shellys stopped getting new firmware at version 1.14.0, so most will already be up to date.
- **Restart Shelly** asks it to restart. Its relays then go back to their power-on setting.

Before sending either, the plugin checks that the device is switched on in Indigo and that the Shelly at its address has the device's own MAC address, so it never restarts the wrong Shelly. Each is sent once. If no reply comes back, the Shelly may already be updating or restarting, and a second request could interrupt it, so the plugin does not send it again. It says so in the log and reads the Shelly again a little later. The first time either is used, the log asks you to report how it went.
