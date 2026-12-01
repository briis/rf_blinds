<p align="center">
  <img src="custom_components/rf_blinds/brand/icon@2x.png" alt="RF Blinds" width="128">
</p>

<h1 align="center">RF Blinds</h1>

<p align="center">
  Control 433 MHz RF blinds and curtains from Home Assistant, through a Broadlink RM4 Pro or any other RF transmitter.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Marketplace-Custom-41BDF5.svg" alt="Marketplace: custom repository">
  <a href="https://github.com/briis/rf_blinds/actions/workflows/validate.yml"><img src="https://github.com/briis/rf_blinds/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
  <a href="https://github.com/briis/rf_blinds/releases"><img src="https://img.shields.io/github/v/release/briis/rf_blinds" alt="Release"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.11%2B-blue" alt="Home Assistant 2026.11+">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/briis/rf_blinds" alt="License"></a>
</p>

---

Many motorized roller blinds and curtains are controlled by small 433.92 MHz RF remotes. A large share of them use the **A-OK** protocol (motors such as the AM25 and AM24), sold under brands like **Kirsch**, **Sega** and many more. Home Assistant can't talk to them out of the box, and learning every button of every remote with a Broadlink is slow and unreliable.

**RF Blinds** turns each motor into a proper Home Assistant cover with open, close, stop and position. It **generates** the RF commands itself, so you learn at most **one button per remote**, or none at all.

## Contents

- [Features](#features)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Installation](#installation)
- [Setup](#setup)
  - [Option A: Clone an existing remote](#option-a-clone-an-existing-remote-no-re-pairing)
  - [Option B: New virtual remote](#option-b-new-virtual-remote-no-learning)
  - [Curtain settings](#curtain-settings)
- [Entities](#entities)
- [Using it in automations](#using-it-in-automations)
- [Several Broadlinks](#several-broadlinks)
- [Build your own transmitter](#build-your-own-transmitter)
- [Moving to another Home Assistant](#moving-to-another-home-assistant)
- [Troubleshooting](#troubleshooting)
- [FAQ](#faq)
- [Technical details](#technical-details)
- [Development](#development)
- [Credits](#credits)

## Features

- **A cover entity per curtain**: open, close and stop, with the right device class (roller blind, curtain, venetian blind, shutter, awning).
- **Position control (0–100 %)**, estimated from opening and closing times. Moving to an intermediate position sends STOP at the right moment.
- **One learned button per remote.** Learn any single button and every curtain on that remote is controlled by its channel number.
- **Or no learning at all.** A virtual remote gets its own ID, and each motor is paired once with a **Pair** button.
- **Works with your existing remotes.** Cloned remotes need no re-pairing, and the original remotes, the Broadlink app and Home Assistant all keep working side by side.
- **Several transmitters.** Each remote can use its own RF transmitter, for curtains out of range of one Broadlink.
- **Reliable sending.** Commands to the same transmitter are queued, so frames never collide. Every press is sent exactly like an original remote sends it, including the "button released" frames the motors need to accept STOP.
- **Swap open and close** for motors installed reversed.
- **Broadlink RM4 Pro support** on Home Assistant 2026.11, including a workaround for a core bug that stops the RM4 Pro from transmitting ([details](#broadlink-rm4-pro-workaround)).
- Fully UI-configured (config flow and subentries). English and Danish translations.

## How it works

```
 ┌──────────────┐   builds A-OK    ┌──────────────────────┐   433.92 MHz   ┌─────────┐
 │  RF Blinds   │ ───────────────▶ │  RF transmitter      │ ─────────────▶ │  Motor  │
 │ cover entity │   commands       │  (e.g. Broadlink     │                │         │
 └──────────────┘                  │   RM4 Pro, via core) │                └─────────┘
                                   └──────────────────────┘
```

Since Home Assistant 2026.11, integrations such as core Broadlink expose RF transmitters as `radio_frequency.*` entities. RF Blinds doesn't fork or replace the Broadlink integration. It builds the motor commands and sends them through that entity, the same way core's `novy_cooker_hood` integration works.

A remote in RF Blinds is a **24-bit remote ID** plus the RF transmitter to send through. Each curtain on that remote is a **channel**. From those two values, RF Blinds builds UP, DOWN, STOP and PROGRAM commands that are bit-identical to what an original remote sends.

## Requirements

- **Home Assistant 2026.11** or newer.
- An **RF transmitter entity** that supports 433.92 MHz OOK. With Broadlink, that's an **RM4 Pro** or **RM Pro**, set up with the core [Broadlink integration](https://www.home-assistant.io/integrations/broadlink/). Or [build your own](#build-your-own-transmitter) with ESPHome.
- Motors that use the **A-OK** protocol. If your remote is labelled A-OK, Kirsch or Sega, or the motor is an AM25 / AM24 type, it almost certainly does. The setup tells you if a learned code isn't A-OK.

## Installation

### Marketplace (recommended)

1. **Settings → Marketplace → Add from link**, and enter `https://github.com/briis/rf_blinds` with type **Integration**.
2. Install **RF Blinds**. If Home Assistant asks for a restart, restart it.

### Manual

1. Copy `custom_components/rf_blinds` into your `config/custom_components/` folder.
2. Restart Home Assistant.

## Setup

**Settings → Devices & services → Add integration → RF Blinds.** Pick the RF transmitter and how Home Assistant should talk to your motors:

| | Clone an existing remote | New virtual remote |
|---|---|---|
| Learning | One button per remote | None |
| Re-pairing motors | No | Once per motor |
| Original remotes keep working | Yes | Yes |
| Best when | You have the original remotes | Remotes are lost, or learning doesn't work |

Each remote becomes one entry (a hub), and its curtains are added to it with **Add curtain**.

### Option A: Clone an existing remote (no re-pairing)

Do this once per physical remote:

1. **Learn one button** with the Broadlink integration under **Developer tools → Actions**. Any button works, on any channel:

   ```yaml
   action: remote.learn_command
   target:
     entity_id: remote.broadlink_living_room
   data:
     device: remote_living_room
     command: up
     command_type: rf
   ```

   Follow the notification: **hold** the button until the frequency sweep finishes, then **press it once more** briefly. Broadlink saves learned codes after about 15 seconds.

2. **Add integration → RF Blinds → Clone an existing remote.** Your learned A-OK codes are listed automatically. Pick one, or paste a code (base64, hex or a 65-bit binary string).
3. **Name the curtain** that button controls, and optionally enter travel times.
4. For every other curtain on that remote, choose **Add curtain** on the remote's entry, then fill in a **name**, the **channel** (as selected on the remote), the type and travel times. Nothing to learn.

> If a curtain doesn't react on its channel, learn that curtain's button and pick the code under **Advanced** in the add-curtain form, or enter the address mask directly.

### Option B: New virtual remote (no learning)

1. **Add integration → RF Blinds → New virtual remote.** Keep the suggested random remote ID.
2. **Add curtain** for each motor, picking channel 1–16.
3. **Pair each motor.** Press the program button on the motor (next to the charging socket) for **1 second**; the motor jogs once. Then press **Pair** on that curtain in Home Assistant within 10 seconds.

   *Without touching the motor:* hold **STOP** for 5 seconds on a remote that is already paired, then press **Pair**.

Some A-OK motors expect the PROGRAM command instead of UP when pairing. A disabled-by-default **Send PROGRAM** button is available for them under the curtain's device.

### Curtain settings

All settings can be changed later from the curtain's ⚙ (reconfigure):

| Setting | Description |
|---|---|
| Name | The curtain's device and entity name. |
| Channel | The channel on the remote (cloned) or the channel the motor is paired to (virtual). Fixed after creation. |
| Type | Device class: roller blind, curtain, venetian blind, shutter or awning. |
| Opening time / Closing time | Seconds for a full open and a full close. Both above 0 enable position control. Leave at `0` for open/close/stop only. |
| Swap open and close | Swaps UP and DOWN for a motor that runs the wrong way. |

**Remote settings** (⋮ → Reconfigure on the remote): the RF transmitter and the number of frames per press (default 9, as an original remote sends).

**Measuring travel times:** time a full open and a full close with a stopwatch. RF is one-way, so the position is an estimate. Opening or closing fully always resyncs it, and the last position is restored after a restart.

## Entities

Per curtain:

| Entity | Description |
|---|---|
| `cover.<name>` | Open, close, stop and, with travel times, set position. The state is assumed (RF is one-way). |
| `button.<name>_pair` | *Virtual remotes only.* Sends UP for pairing. |
| `button.<name>_send_program` | *Virtual remotes only, disabled by default.* Sends PROGRAM for motors that pair with it. |

The devices are linked: each curtain shows "Connected via" its remote.

## Using it in automations

The covers work with all standard cover actions:

```yaml
# Close all living room blinds at sunset
triggers:
  - trigger: sun
    event: sunset
actions:
  - action: cover.close_cover
    target:
      area_id: living_room
```

```yaml
# Half-open the bedroom blind on weekday mornings
triggers:
  - trigger: time
    at: "07:00:00"
conditions:
  - condition: time
    weekday: [mon, tue, wed, thu, fri]
actions:
  - action: cover.set_cover_position
    target:
      entity_id: cover.bedroom
    data:
      position: 50
```

Several covers can be targeted at once. Their commands are queued per transmitter and sent one after another, about a second apart.

## Several Broadlinks

If some curtains are out of range of one Broadlink, add a second one with the core Broadlink integration. When you set up the remote for those curtains, pick the second Broadlink as its RF transmitter. You can also change the transmitter later under **Reconfigure**. Each transmitter has its own command queue, and the RM4 Pro workaround is chosen per transmitter.

## Build your own transmitter

Instead of a Broadlink, you can build a small Wi-Fi transmitter with an M5Stack Atom Lite, a CC1101 radio module and ESPHome. The [`hardware/rf-transmitter`](hardware/rf-transmitter/) folder has the parts list, wiring, the ESPHome configuration and a 3D-printable enclosure (STL and OpenSCAD source). It shows up in Home Assistant as a `radio_frequency` transmitter that you pick in RF Blinds like a Broadlink.

<p align="center"><img src="hardware/rf-transmitter/images/rf-transmitter-photo.jpg" alt="DIY RF transmitter with antenna" width="320"></p>

## Moving to another Home Assistant

Nothing has to be learned again: a remote is identified only by its remote ID, and that ID is in its learned code.

1. Keep your learned codes somewhere safe. They're in `.storage/broadlink_remote_<mac>_codes` on the system where you learned them.
2. On the new system, choose **Clone an existing remote** and paste the code, then add the curtains by channel.
3. Remove the entry from the old system, otherwise both systems track positions separately.

Don't copy files from `.storage` between systems by hand.

## Troubleshooting

**The cover is available, but the curtain doesn't move.**
- Make sure the transmitter is in range. Try moving the Broadlink closer.
- With a Broadlink RM4 Pro, check the log for `sending RM4 Pro packets via remote...` (debug logging, see below). RF Blinds must send through the Broadlink `remote` entity on HA 2026.11.
- For a cloned remote, check that the channel matches the curtain's channel on the original remote. If unsure, learn that curtain's button and pick it under **Advanced**.

**Up and down work, but STOP doesn't.**
- Update to 0.4.0 or later. Earlier versions didn't send the "button released" frames.

**A curtain only moves a little per press, and only runs when the button is held.**
- The motor is in *jog mode* (step mode, meant for tilting venetian blinds). It behaves the same with the original remote, so it isn't the integration. Switch it back to continuous mode with the original remote, without a reset:
  1. Select the curtain's channel and hold **STOP for 5 seconds** until the motor jogs once (setting mode).
  2. Press **STOP** once briefly. The motor jogs once to confirm.

  The setting is a toggle: if the curtain was in continuous mode, repeat it to switch back.
- If the curtain stays in jog mode, its top and bottom limits are probably not set. A motor without limits always runs in jog mode. Set the limits as described in the motor's manual.

**"That code isn't from a supported blind remote" when cloning.**
- The capture didn't contain a complete A-OK frame. Learn the button again, holding the remote close to the Broadlink. Broadlink RF learning can take a few attempts.
- If it keeps failing, your motors might use a different protocol. Please open an issue with the learned code.

**Learned codes don't show up in the list.**
- Broadlink saves codes about 15 seconds after learning. Wait, then start the setup again.

**The curtain runs the wrong way.**
- Turn on **Swap open and close** in the curtain's settings.

**The position drifts.**
- Re-measure the travel times. Opening or closing fully resyncs the position.
- Don't add the same motor twice, and don't run two Home Assistant systems against the same curtains.

**Debug logging:**

```yaml
logger:
  logs:
    custom_components.rf_blinds: debug
```

## FAQ

**Do I have to relearn codes when a battery dies or a motor is reset?**
Normally not: the motor keeps its pairings. A factory reset is the exception, because a reset motor forgets all its remotes. Pair it again, either with the original remote (then the cloned remote works again too) or with **Pair** on a virtual remote.

**Can I keep using my original remotes and the Broadlink app?**
Yes. A motor can be paired with several remotes. Home Assistant doesn't see presses on the original remotes, though, so the cover's state won't follow them.

**Why can't it read the curtains from the Broadlink app/cloud?**
Broadlink has no public cloud API. And it isn't needed: the app's curtains hold the same thing a learned button gives you, a remote ID and a channel.

**Can I control several curtains with one command?**
Use the standard cover actions with several targets, an area or a group. The A-OK protocol can also address several channels in one frame. If you need that, please open a feature request.

**Does it work with other RF transmitters than Broadlink?**
It works with any Home Assistant `radio_frequency` transmitter entity that supports 433.92 MHz OOK. It's tested with a Broadlink RM4 Pro and with ESPHome devices using ESPHome's `ir_rf_proxy` radio frequency platform: an M5Stack Atom Lite with a CC1101 module (E07-M1101D-SMA), and with an FS1000A transmitter. See [Build your own transmitter](#build-your-own-transmitter).

## Technical details

### Protocol

A-OK frames at 433.92 MHz, OOK:

```
[0xA3 start] [24-bit remote ID] [16-bit address] [8-bit command] [8-bit checksum] [trailing pulse]
```

| Field | Value |
|---|---|
| Commands | `UP 0x0B`, `DOWN 0x43`, `STOP 0x23`, `PROGRAM 0x53`, `RELEASED 0x24`, `CHANGE_DIRECTION 0x50` |
| Checksum | 8-bit sum of the remote ID, address and command bytes |
| Address | One bit per channel, sent low byte first: channel 1 = `0x0100`, channel 2 = `0x0200`, … channel 8 = `0x8000`, channel 9 = `0x0001`, … channel 16 = `0x0080` |
| Timing | AGC pulse ~4.9 ms high, ~0.6 ms low. `1` = ~609 µs high / 274 µs low, `0` = the reverse. ~4.9 ms gap between frames. Measured from a Kirsch remote. |
| A press | 9 frames. For UP and DOWN, 5 command frames then 4 "button released" (`0x24`) frames, as an original remote sends them. Without the release frames, the motor treats the button as held and ignores a following STOP. |

The generated frames are verified bit-for-bit against captures from original remotes.

### Broadlink RM4 Pro workaround

Home Assistant 2026.11's Broadlink RF transmitter sends a generic RF packet (type `0xB2`). An RM4 Pro accepts that packet but doesn't transmit it, and there's no error in the log. When the selected transmitter is a Broadlink RM4 Pro, RF Blinds therefore builds the RM4 Pro's own packet format. That's type `0xB1`, with a carrier field and every frame written out, the layout the RM4 Pro produces itself when it learns a code. RF Blinds sends it through the Broadlink `remote` entity of the same device with `remote.send_command`.

As soon as core's Broadlink integration builds RM4 Pro packets itself (in development at the time of writing), RF Blinds detects it and uses the normal `radio_frequency` path again. No configuration is needed either way.

### Learned codes

Learned codes from the Broadlink integration are read (never written) from its storage, to offer them in the setup. Both RM4 Pro capture layouts (`0xB1` with carrier field, and `0xB2`) are decoded, including captures that start mid-pulse.

## Development

```shell
uv venv -p 3.14
uv pip install -r requirements_test.txt
uv run ruff check custom_components tests
uv run pytest
```

The tests use the official [`pytest-homeassistant`](https://pypi.org/project/pytest-homeassistant/) package matching Home Assistant 2026.11.3. They cover the protocol (against real remote captures), the config and subentry flows, the cover's position logic, the RM4 Pro packet (pinned byte-for-byte to a packet that moved a real motor), and a round trip through core's Broadlink encoder.

Bug reports and pull requests are welcome. When reporting a problem, please include the HA version, your RF transmitter model and, if possible, a learned code from your remote.

## Credits

- The A-OK protocol was reverse engineered by Jason von Nieda and Antti Kirjavainen: [akirjavainen/A-OK](https://github.com/akirjavainen/A-OK).
- Built on Home Assistant's `radio_frequency` platform and the core Broadlink integration.

## License

[MIT](LICENSE) © Bjarne Riis
