# DIY RF transmitter for RF Blinds (ESPHome)

A small Wi-Fi 433 MHz transmitter that RF Blinds can send through instead of (or alongside) a Broadlink RM4 Pro. It's an M5Stack Atom Lite running ESPHome with an EBYTE CC1101 radio module and an external antenna, in a 3D-printed box that stands on a shelf or hangs on a wall.

<p align="center">
  <img src="images/rf-transmitter-photo.jpg" alt="The finished RF transmitter with antenna" width="420">
</p>

ESPHome 2026.11 exposes the transmitter to Home Assistant as a `radio_frequency` entity, through the `ir_rf_proxy` platform. Select that entity as the RF transmitter when you set up a remote in RF Blinds, and nothing else is needed. The build is in daily use for three kitchen curtains.

As a bonus, the Atom Lite's built-in IR LED shows up as an `infrared` emitter. Its range is only a couple of metres.

## Contents

- [Hardware](#hardware)
- [Wiring](#wiring)
- [ESPHome](#esphome)
- [Enclosure](#enclosure)
- [Assembly](#assembly)
- [Using it in RF Blinds](#using-it-in-rf-blinds)
- [Troubleshooting](#troubleshooting)
- [Budget variant: FS1000A](#budget-variant-fs1000a)

## Hardware

| Qty | Part | Notes |
|---|---|---|
| 1 | **M5Stack Atom Lite** (ESP32-PICO-D4) | 24 × 24 × 10 mm. Has the button, RGB LED and IR LED built in. |
| 1 | **EBYTE E07-M1101D-SMA** (TI CC1101) | Get the **433 MHz** version (blue board, "433M V2.0"). The look-alike 868/915 MHz modules won't work with these motors. |
| 1 | 433 MHz antenna with **SMA male** plug | Often sold together with the module. A short rubber-duck antenna is enough. |
| 7 | Dupont jumper wires, **female–male**, about 10 cm | The E07 has male pins and the Atom Lite female sockets. |
| 1 | USB-C cable and a 5 V USB power supply | Anything that can supply 0.5 A. |
| 4 | M3 × 8 mm countersunk screws | Lid to base. Machine screws (DIN 7991 / ISO 7046) or thread-forming screws for plastic (DIN 7982). They cut their own thread, so no inserts are needed. |
| 2 | M2.5 × 6 mm screws, self-tapping | E07 to the standoffs in the base. M2 also works (see [Enclosure](#enclosure)). |
| 4 | Self-adhesive rubber feet, about 8 mm | Optional, for standing on a shelf. |
| 2 | Wall screws, head ≤ 7.5 mm, shank ≤ 4 mm | Optional, for hanging on a wall (keyholes in the base). |

## Wiring

The E07 runs on **3.3 V only**. Never connect its VCC to 5 V.

| E07-M1101D pin | Signal | Atom Lite pin |
|---|---|---|
| 1 | GND | G (GND) |
| 2 | VCC | 3V3 |
| 3 | GDO0 | G25 |
| 4 | CSN | G33 |
| 5 | SCK | G22 |
| 6 | MOSI | G19 |
| 7 | MISO | G23 |
| 8 | GDO2 | not connected (only needed for receiving) |

The Atom Lite's pin names are printed on the label on its underside: 3V3, G22, G19, G23 and G33 on one header, G21, G25, 5V and G on the other. The E07's pin numbers are printed on its component side, with 1 and 2 at one end of the 2 × 4 header and 7 and 8 at the other. Check both against your modules before powering up.

How it works: ESPHome configures the CC1101 over SPI (433.92 MHz, ASK/OOK, 10 dBm), and switches it to transmit mode just before each command and back to idle receive afterwards. The ESP32's RMT peripheral then plays the on/off timings into the CC1101's GDO0 pin, and the CC1101 does the actual modulation.

## ESPHome

The configuration is in [`esphome/rf-transmitter-cc1101.yaml`](esphome/rf-transmitter-cc1101.yaml). It's validated with **ESPHome 2026.11.1** and needs ESPHome 2026.11 or newer, for the `cc1101` component and the `radio_frequency` / `infrared` `ir_rf_proxy` platforms.

1. Copy the YAML into your ESPHome dashboard (or folder), and change `name` / `friendly_name` under `substitutions` if you build more than one.
2. Add the secrets it uses to your `secrets.yaml`, as in [`esphome/secrets.example.yaml`](esphome/secrets.example.yaml). Generate the API encryption key with `openssl rand -base64 32`, or let the ESPHome dashboard make one.
3. Flash the first time over USB, after that over Wi-Fi.
4. Home Assistant discovers the device. Add it under **Settings → Devices & services**.

What you get in Home Assistant:

| Entity | What it does |
|---|---|
| RF transmitter | `radio_frequency` transmitter at 433.92 MHz, used by RF Blinds |
| IR emitter | `infrared` emitter on the Atom's built-in IR LED |
| Status LED | the RGB LED. Off when everything is fine, pulses orange while Wi-Fi is disconnected |
| Button | the Atom's top button (diagnostic) |
| Wi-Fi signal, Uptime, Restart | diagnostics |

A good boot log shows `Chip ID: 0x0014` under `CC1101`. That means SPI works and the chip answers. If you see `0x0000` or `0xFFFF`, check the SPI and power wires.

The logger is set to DEBUG, so every command shows up as `Transmitting packed raw timings: count=1188` (9 frames per press). Lower it to `INFO` once everything works.

## Enclosure

<p align="center">
  <img src="images/lid-underside.png" alt="Underside of the lid with the Atom pocket" width="60%">
</p>

| File | |
|---|---|
| [`enclosure/rf_transmitter_base.stl`](enclosure/rf_transmitter_base.stl) | base, print upright |
| [`enclosure/rf_transmitter_lid.stl`](enclosure/rf_transmitter_lid.stl) | lid, already turned top-side down for printing |
| [`enclosure/rf_transmitter_enclosure.scad`](enclosure/rf_transmitter_enclosure.scad) | parametric OpenSCAD source |

<p align="center">
  <img src="images/enclosure-assembly.png" alt="Rendered enclosure" width="45%">
  <img src="images/enclosure-section.png" alt="Cut-away view of the enclosure" width="45%">
</p>

Outside size **70 × 46 × 37 mm** (base 34.4 mm, lid 2.4 mm), with rounded corners.

- **E07** is screwed component-side down onto two 3.5 mm standoffs in the base, with its pin header pointing up. The SMA connector goes through a hole in the end wall, so the antenna stands upright when the box lies flat, and also when it hangs on the wall with the antenna end up.
- **Atom Lite** clicks into a pocket under the lid. Three snap tongues hold it, and the button and RGB LED are visible through a window in the lid. The USB-C port lines up with a slot in the opposite end wall.
- **Underside:** four recesses for rubber feet, and two keyholes for wall mounting.
- **Lid:** four countersunk M3 screws and an engraved "RF Blinds" label.

**Printing:** PLA or PETG, 0.2 mm layers, 3 walls, 15–20 % infill, no supports (the keyhole channels are bridged). PETG is nicer for the lid, because the snap tongues flex more often than they would in PLA.

**Customizing:** everything is a parameter at the top of the `.scad` file: box size, clearances, how far the Atom sits below the lid (`atom_drop`), screw holes, keyhole spacing and label text. Install [OpenSCAD](https://openscad.org/downloads.html) (a development snapshot renders much faster), open the file and set `part` to `base`, `lid`, `assembly` or `section`. Press **F5** for a preview, **F6** to render, then **File → Export → STL**. Window → Customizer shows the parameters as a form.

- **Label font:** the label uses *Liberation Sans Bold*. If you don't have it, OpenSCAD uses another font and shows a warning. Install the font or change `font = ...` in the file.
- **E07 screws:** the mounting holes on the E07 are about 2.6–3 mm, so M2.5 self-tapping screws fit. For M2 screws, set `e07_pilot_d = 1.7`.

## Assembly

1. **E07 into the base:** tilt the module, push the SMA thread through the hole in the end wall, then lower it onto the two standoffs and screw it down with 2 × M2.5 × 6. Screw the antenna on from the outside.
2. **Atom into the lid:** with the lid upside down, place the Atom with its USB-C edge towards the lid's open side (the side without a wall). Press it in until all three tongues click over its bottom edge. To get it out again, push the tongues outwards with a fingernail.
3. **Wires:** connect the seven Dupont wires as in [Wiring](#wiring). Route them so they aren't pinched between the Atom pocket and the E07's pin header. There's about 10 mm above the header plugs.
4. **Close the box:** put the lid on with the Atom's USB-C port at the slot, and screw it down with 4 × M3 × 8. Stop as soon as the heads are flush, so the threads in the plastic don't strip.
5. Optionally stick the rubber feet into the recesses, or hang the box on two screws through the keyholes.

## Using it in RF Blinds

Set up a remote in RF Blinds as described in the [main README](../../README.md#setup), and pick the ESPHome **RF transmitter** entity as its transmitter. To move an existing remote over from a Broadlink, open **⋮ → Reconfigure** on the remote and change the transmitter. Each transmitter has its own command queue, so a Broadlink and one or more ESPHome transmitters can be used side by side.

## Troubleshooting

- **No `Chip ID: 0x0014` in the boot log:** check VCC (3V3, not 5 V), GND, and the four SPI wires (SCK G22, MOSI G19, MISO G23, CSN G33).
- **The log shows `Transmitting…` but nothing moves:** check the GDO0 → G25 wire and that the antenna is screwed on. Make sure you have the 433 MHz version of the module.
- **The very first press after a long idle period is sometimes ignored:** raise the remote's **Repeats** from 9 to 12 under ⋮ → Reconfigure in RF Blinds.
- **A motor only moves a little per press (jog/step mode):** that's a motor setting, not the transmitter. See the [main README](../../README.md#troubleshooting).
- **The USB plug doesn't fit:** some cables have big moulded plugs. Increase `usb_w` / `usb_h` or `atom_drop` in the `.scad` file and reprint.

## Budget variant: FS1000A

[`esphome/rf-transmitter-fs1000a.yaml`](esphome/rf-transmitter-fs1000a.yaml) works with the cheap FS1000A 433 MHz transmitter board instead of the CC1101: VCC → 5V, GND → G, DATA → G25, and a 17.3 cm straight wire soldered to the ANT hole as antenna. It's how this build was first tested and it works, but the range is noticeably shorter. It also doesn't fit the enclosure above.
