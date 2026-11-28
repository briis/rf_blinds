"""A-OK 433.92 MHz shade/curtain motor protocol.

Frame (65 bits, MSB first)::

    [0xA3 start][24-bit remote ID][16-bit channel mask][8-bit command][8-bit checksum][1]

The checksum is the 8-bit sum of the five ID/channel/command bytes. Each
bit is sent as a short+long pair: ``1`` = long high, short low; ``0`` =
short high, long low. A frame starts with a ~5.3 ms AGC pulse followed by
~530 us silence and ends with ~5 ms silence.

Protocol reverse engineered by Jason von Nieda and Antti Kirjavainen
(https://github.com/akirjavainen/A-OK).
"""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from enum import IntEnum
from typing import override

from rf_protocols import ModulationType, RadioFrequencyCommand

FREQUENCY = 433_920_000
MODULATION = ModulationType.OOK

START_BYTE = 0xA3

# Timings measured from a Kirsch 6-channel remote (A-OK protocol) captured
# with a Broadlink RM4 Pro; they also match the AC114 remote.
AGC_HIGH_US = 4933
AGC_LOW_US = 609
SHORT_US = 274
LONG_US = 609
FRAME_GAP_US = 4933

# Original remotes send each press as 9 frames.
DEFAULT_REPEATS = 9

MAX_CHANNEL = 16
MAX_REMOTE_ID = 0xFFFFFF

# Broadlink timing unit (us) used in learned RF packets.
BROADLINK_TICK_US = 8192 / 269
_BROADLINK_RM4_RF_TYPE = 0xB1  # RM4 Pro capture that carries its carrier frequency
_BROADLINK_RM4_RF_BYTE1 = 0xC0  # constant in every RM4 Pro capture
_BROADLINK_MAX_TICKS = 0xFFFF


class AOKButton(IntEnum):
    """A-OK command bytes."""

    UP = 0x0B
    DOWN = 0x43
    STOP = 0x23
    PROGRAM = 0x53
    AFTER_UP_DOWN = 0x24
    CHANGE_DIRECTION = 0x50


def channel_to_mask(channel: int) -> int:
    """Return the address mask for a 1-based remote channel.

    The 16-bit address is sent low byte first: channels 1-8 are bits 8-15
    and channels 9-16 are bits 0-7. Matches captures from AC114 and Kirsch
    remotes (channel 1 = 0x0100, channel 2 = 0x0200).
    """
    if not 1 <= channel <= MAX_CHANNEL:
        raise ValueError(f"channel must be 1..{MAX_CHANNEL}")
    if channel <= 8:
        return 1 << (channel + 7)
    return 1 << (channel - 9)


def mask_to_channel(mask: int) -> int | None:
    """Return the 1-based channel for a single-channel mask, else None."""
    for channel in range(1, MAX_CHANNEL + 1):
        if channel_to_mask(channel) == mask:
            return channel
    return None


def checksum(remote_id: int, channel_mask: int, command: int) -> int:
    """Return the A-OK checksum."""
    data = remote_id.to_bytes(3, "big") + channel_mask.to_bytes(2, "big")
    return (sum(data) + command) & 0xFF


def build_frame_bits(remote_id: int, channel_mask: int, command: int) -> str:
    """Return the 65-bit frame as a string of '0'/'1'."""
    if not 0 <= remote_id <= MAX_REMOTE_ID:
        raise ValueError("remote_id must be a 24-bit value")
    if not 0 < channel_mask <= 0xFFFF:
        raise ValueError("channel_mask must be a non-zero 16-bit value")
    if not 0 <= command <= 0xFF:
        raise ValueError("command must be an 8-bit value")
    value = (
        (START_BYTE << 56)
        | (remote_id << 32)
        | (channel_mask << 16)
        | (command << 8)
        | checksum(remote_id, channel_mask, command)
    )
    return f"{value:064b}1"


def frame_timings(remote_id: int, channel_mask: int, command: int) -> list[int]:
    """Return one frame as signed alternating microseconds, ending on the gap."""
    bits = build_frame_bits(remote_id, channel_mask, command)
    timings = [AGC_HIGH_US, -AGC_LOW_US]
    for bit in bits[:64]:
        if bit == "1":
            timings += [LONG_US, -SHORT_US]
        else:
            timings += [SHORT_US, -LONG_US]
    # Trailing pulse (the 65th bit), then the inter-frame gap.
    timings += [LONG_US, -FRAME_GAP_US]
    return timings


# A remote ends an UP/DOWN press with "button released" frames. Without them
# the motor treats the button as still held and ignores a following STOP.
_RELEASED_AFTER = (0x0B, 0x43)  # UP, DOWN
RELEASE_FRAMES = 4


class AOKCommand(RadioFrequencyCommand):
    """An A-OK motor command, ready for a radio_frequency transmitter.

    One command is a whole button press: ``repeats`` frames in total. For UP
    and DOWN the last frames are AFTER_UP_DOWN ("button released"), as an
    original remote sends them.
    """

    def __init__(
        self,
        *,
        remote_id: int,
        channel_mask: int,
        command: int,
        repeats: int = DEFAULT_REPEATS,
        frequency: int = FREQUENCY,
    ) -> None:
        """Initialize the command."""
        # Every frame is in the timings, so the transmitter sends them once.
        super().__init__(frequency=frequency, modulation=MODULATION, repeat_count=0)
        self.bits = build_frame_bits(remote_id, channel_mask, command)
        self.remote_id = remote_id
        self.channel_mask = channel_mask
        self.command = command
        repeats = max(repeats, 1)
        released = 0
        if command in _RELEASED_AFTER and repeats > 1:
            released = min(RELEASE_FRAMES, repeats - 1)
        self.frames = [command] * (repeats - released) + [
            AOKButton.AFTER_UP_DOWN
        ] * released

    @override
    def get_raw_timings(self) -> list[int]:
        """Return the whole press as signed alternating microseconds."""
        timings: list[int] = []
        for cmd in self.frames:
            timings += frame_timings(self.remote_id, self.channel_mask, cmd)
        return timings

    @override
    def __repr__(self) -> str:
        """Return a concise representation for logging."""
        return (
            f"AOKCommand(id={self.remote_id:06X}, mask={self.channel_mask:04X}, "
            f"cmd={self.command:02X}, frames={[f'{c:02X}' for c in self.frames]})"
        )


@dataclass(frozen=True)
class DecodedFrame:
    """A decoded A-OK frame."""

    remote_id: int
    channel_mask: int
    command: int

    @property
    def channel(self) -> int | None:
        """Return the single channel addressed, if exactly one."""
        return mask_to_channel(self.channel_mask)


def decode_durations(durations: list[int]) -> DecodedFrame | None:
    """Find and decode the first valid A-OK frame in a list of durations (us).

    Durations alternate high/low but the list may start on either phase,
    so both alignments are tried.
    """
    durations = [abs(d) for d in durations]
    for phase in (0, 1):
        i = phase
        while i + 1 < len(durations):
            if durations[i] >= 3500 and durations[i + 1] < 2000:
                frame = _decode_from(durations, i + 2)
                if frame is not None:
                    return frame
            i += 2
    return None


def _decode_from(durations: list[int], start: int) -> DecodedFrame | None:
    """Decode 64 data bits beginning at ``start``; validate start byte and checksum."""
    if start + 128 > len(durations):
        return None
    value = 0
    for n in range(64):
        high = durations[start + 2 * n]
        low = durations[start + 2 * n + 1]
        # Only the trailing 65th bit's low merges into the gap, so all 64
        # data bits have a proper high and low.
        if not (100 <= high <= 1200 and 100 <= low <= 1200):
            return None
        value = (value << 1) | (1 if high > low else 0)
    data = value.to_bytes(8, "big")
    if data[0] != START_BYTE:
        return None
    remote_id = int.from_bytes(data[1:4], "big")
    mask = int.from_bytes(data[4:6], "big")
    command = data[6]
    if checksum(remote_id, mask, command) != data[7] or mask == 0:
        return None
    return DecodedFrame(remote_id, mask, command)


def _append_ticks(buf: bytearray, duration_us: int) -> None:
    ticks = max(round(abs(duration_us) / BROADLINK_TICK_US), 1)
    if ticks > _BROADLINK_MAX_TICKS:
        raise ValueError("duration too long for a Broadlink packet")
    div, mod = divmod(ticks, 256)
    if div:
        buf += bytes([0, div])
    buf.append(mod)


def build_rm4_rf_packet(
    timings: list[int], *, frames: int, carrier_hz: int = FREQUENCY
) -> bytes:
    """Build an RM4 Pro RF packet (type 0xB1) from one frame of timings.

    This is the layout an RM4 Pro itself produces when it learns an RF code:
    ``0xB1 0xC0``, payload length (LE), carrier in kHz (LE, 4 bytes), then
    every frame written out in full (byte 1 is not a repeat count). The
    generic 0xB2 packet that HA 2026.11's Broadlink RF transmitter sends is
    not transmitted by an RM4 Pro.

    ``timings`` is one frame in signed microseconds, ending on an off time.
    """
    if frames < 1:
        raise ValueError("frames must be at least 1")
    frame = bytearray()
    for duration in timings:
        _append_ticks(frame, duration)
    body = bytes(frame) * frames
    length = 4 + len(body)
    header = bytes([_BROADLINK_RM4_RF_TYPE, _BROADLINK_RM4_RF_BYTE1])
    return (
        header
        + length.to_bytes(2, "little")
        + round(carrier_hz / 1000).to_bytes(4, "little")
        + body
    )


def broadlink_packet_to_durations(packet: bytes) -> list[int]:
    """Convert a Broadlink learned packet to microsecond durations."""
    if len(packet) < 4:
        raise ValueError("Packet too short")
    index = 8 if packet[0] == _BROADLINK_RM4_RF_TYPE else 4
    end = min(4 + int.from_bytes(packet[2:4], "little"), len(packet))
    result: list[int] = []
    while index < end:
        ticks = packet[index]
        index += 1
        if ticks == 0:
            if index + 2 > len(packet):
                break
            ticks = int.from_bytes(packet[index : index + 2], "big")
            index += 2
        result.append(round(ticks * BROADLINK_TICK_US))
    return result


def decode_learned_code(code: str) -> DecodedFrame | None:
    """Decode a learned code: Broadlink base64 (optionally 'b64:'), or hex.

    Also accepts a bare 65-bit (or 64-bit) binary string.
    """
    code = code.strip()
    if code.startswith("b64:"):
        code = code[4:]
    if code and set(code) <= {"0", "1"} and len(code) in (64, 65):
        bits = code[:64]
        durations: list[int] = [AGC_HIGH_US, AGC_LOW_US]
        for bit in bits + "1":
            durations += [LONG_US, SHORT_US] if bit == "1" else [SHORT_US, LONG_US]
        return decode_durations(durations)

    packet: bytes | None = None
    compact = "".join(code.split())
    try:
        packet = bytes.fromhex(compact)
    except ValueError:
        try:
            packet = base64.b64decode(
                compact + "=" * (-len(compact) % 4), validate=True
            )
        except (binascii.Error, ValueError):
            return None
    try:
        durations = broadlink_packet_to_durations(packet)
    except ValueError:
        return None
    return decode_durations(durations)
