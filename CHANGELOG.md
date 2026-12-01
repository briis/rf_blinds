# Changelog

All notable changes to this project are documented here. Versions before 0.5.0 were development versions, tested on a single setup and never released. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- `hardware/rf-transmitter`: a DIY ESPHome RF transmitter (M5Stack Atom Lite + EBYTE E07-M1101D-SMA CC1101) with parts list, wiring, ESPHome configuration (plus an FS1000A variant) and a 3D-printable enclosure (STL and OpenSCAD source). Documentation only; the integration is unchanged.

## [0.5.1] - 2026-11-28

### Changed
- Devices show **RF Blinds** as manufacturer instead of "A-OK", and the "not a valid code" errors no longer name the protocol. Existing devices update after a restart; nothing has to be set up again.

## [0.5.0] - 2026-11-28

### Changed
- Renamed the integration from *A-OK RF Covers* (`aok_covers`) to **RF Blinds** (`rf_blinds`). Because the domain changed, existing setups have to be removed and added again (no relearning needed, see the README).
- Default names are neutral ("Remote", "Home Assistant remote") instead of brand names.
- README rewritten. Installation uses the Home Assistant Marketplace (Settings → Marketplace → Add from link).

### Added
- Brand icons (light and dark, 1× and 2×) in `custom_components/rf_blinds/brand`, picked up by Home Assistant 2026.11 automatically. SVG sources in `assets/`.

### Removed
- The duplicate `strings.json` (translations live in `translations/`), and unused code.

## [0.4.0] - 2026-11-28

### Fixed
- STOP had no effect after UP or DOWN. A remote ends every UP/DOWN press with "button released" frames (`0x24`); without them the motor treats the button as held and ignores STOP. Each UP/DOWN command now sends the whole press: 5 UP/DOWN frames followed by 4 "button released" frames.

### Changed
- Adding a curtain to a cloned remote now just needs the channel, which defaults to the next free one. Learned code and address mask moved into a collapsed **Advanced** section.

## [0.3.0] - 2026-11-28

### Fixed
- Nothing was transmitted through a Broadlink RM4 Pro. Home Assistant 2026.11's Broadlink RF transmitter sends a generic `0xB2` packet that the RM4 Pro accepts but does not transmit. For an RM4 Pro the integration now builds the RM4 Pro's own `0xB1` packet (carrier field, every frame written out) and sends it through the Broadlink `remote` entity. The normal path is used again automatically once core builds RM4 Pro packets itself.

### Changed
- Timings now match a captured Kirsch remote (4.9 ms AGC, 274/609 µs bits), and a button press is 9 frames.

## [0.2.1] - 2026-11-28

### Fixed
- A cover became unavailable after its area was changed. `DeviceInfo(via_device=…)` is deprecated in 2026.11 and raised when the entity was re-added; curtains now link to their remote with `via_device_id`.

## [0.2.0] - 2026-11-28

### Added
- Channel picker for cloned remotes: one learned button per remote is enough, the other curtains are added by channel number.

### Fixed
- Channel-to-address mapping: the address is sent low byte first, so channel 1 is `0x0100` and channel 9 is `0x0001`.

## [0.1.0] - 2026-11-28

### Added
- First version: cover entities for A-OK protocol motors through any `radio_frequency` transmitter.
- Clone an existing remote from a code learned with the Broadlink integration, or create a virtual remote and pair motors with a **Pair** button.
- Time-based position control, swap open/close, frame repeats setting.
- English and Danish translations.

[Unreleased]: https://github.com/briis/rf_blinds/compare/v0.5.1...HEAD
[0.5.1]: https://github.com/briis/rf_blinds/releases/tag/v0.5.1
[0.5.0]: https://github.com/briis/rf_blinds/releases/tag/v0.5.0
