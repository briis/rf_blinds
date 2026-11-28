"""Tests for the A-OK protocol encoder/decoder."""

import base64

import pytest

from custom_components.rf_blinds.protocol import (
    BROADLINK_TICK_US,
    AOKButton,
    AOKCommand,
    build_frame_bits,
    channel_to_mask,
    decode_durations,
    decode_learned_code,
    mask_to_channel,
)

# Real captures from github.com/akirjavainen/A-OK (AC114-01B: remote 0x465016,
# address 0x0100 - the only button on a single-channel remote).
KNOWN = {
    AOKButton.DOWN: "10100011010001100101000000010110000000010000000001000011111100001",
    AOKButton.UP: "10100011010001100101000000010110000000010000000000001011101110001",
    AOKButton.STOP: "10100011010001100101000000010110000000010000000000100011110100001",
    AOKButton.PROGRAM: "10100011010001100101000000010110000000010000000001010011000000001",
    AOKButton.AFTER_UP_DOWN: "10100011010001100101000000010110000000010000000000100100110100011",
    AOKButton.CHANGE_DIRECTION: "10100011010001100101000000010110000000010000000001010000111111011",
}


@pytest.mark.parametrize(("button", "bits"), KNOWN.items())
def test_encoder_matches_real_captures(button, bits) -> None:
    """Generated frames are bit-identical to captures from a real remote."""
    assert build_frame_bits(0x465016, 0x0100, button) == bits


@pytest.mark.parametrize(("button", "bits"), KNOWN.items())
def test_decode_binary_capture(button, bits) -> None:
    """A pasted binary capture decodes to ID, channel and command."""
    frame = decode_learned_code(bits)
    assert frame is not None
    assert (frame.remote_id, frame.channel_mask, frame.command) == (
        0x465016,
        0x0100,
        button,
    )


def test_timings_shape() -> None:
    """Timings alternate high/low and end with the inter-frame gap."""
    cmd = AOKCommand(
        remote_id=0x123456, channel_mask=channel_to_mask(3), command=AOKButton.UP
    )
    t = cmd.get_raw_timings()
    assert len(t) == 9 * (2 + 65 * 2)  # 9 frames, all in the timings
    assert all(v > 0 for v in t[0::2]) and all(v < 0 for v in t[1::2])
    assert t[-1] == -4933
    assert cmd.repeat_count == 0 and cmd.frequency == 433_920_000


@pytest.mark.parametrize(
    ("button", "frames"),
    [
        (AOKButton.UP, [0x0B] * 5 + [0x24] * 4),
        (AOKButton.DOWN, [0x43] * 5 + [0x24] * 4),
        (AOKButton.STOP, [0x23] * 9),
        (AOKButton.PROGRAM, [0x53] * 9),
    ],
)
def test_press_ends_with_release(button, frames) -> None:
    """UP/DOWN end with 'button released' frames, like a Kirsch remote press."""
    from custom_components.rf_blinds.protocol import _decode_from

    cmd = AOKCommand(remote_id=0x553EDF, channel_mask=0x0200, command=button)
    t = [abs(x) for x in cmd.get_raw_timings()]
    starts = [i for i in range(0, len(t), 2) if t[i] > 3500]
    assert [_decode_from(t, i + 2).command for i in starts] == frames


def _to_broadlink(
    timings: list[int], type_byte: int, frames: int, header: bytes = b""
) -> bytes:
    """Build a Broadlink packet like a learned capture would look."""
    body = bytearray(header)
    for _ in range(frames):
        for t in timings:
            ticks = max(round(abs(t) / BROADLINK_TICK_US), 1)
            div, mod = divmod(ticks, 256)
            if div:
                body += bytes([0, div])
            body.append(mod)
    length = len(body)
    return bytes([type_byte, 0, length & 0xFF, length >> 8]) + bytes(body)


@pytest.mark.parametrize("channel", [1, 6, 16])
@pytest.mark.parametrize(
    ("type_byte", "header"), [(0xB2, b""), (0xB1, b"\x00\x00\x9a\x1f")]
)
@pytest.mark.parametrize("encoding", ["b64", "b64prefix", "hex"])
def test_roundtrip_broadlink_learned(channel, type_byte, header, encoding) -> None:
    """An encoded command, captured as a Broadlink packet, decodes back."""
    cmd = AOKCommand(
        remote_id=0xABCDEF,
        channel_mask=channel_to_mask(channel),
        command=AOKButton.DOWN,
    )
    packet = _to_broadlink(cmd.get_raw_timings(), type_byte, 3, header)
    code = {
        "b64": base64.b64encode(packet).decode(),
        "b64prefix": "b64:" + base64.b64encode(packet).decode(),
        "hex": packet.hex(),
    }[encoding]
    frame = decode_learned_code(code)
    assert frame is not None
    assert (frame.remote_id, frame.channel, frame.command) == (
        0xABCDEF,
        channel,
        AOKButton.DOWN,
    )


def test_decode_misaligned_capture() -> None:
    """A capture that starts mid-pulse (phase shifted) still decodes."""
    cmd = AOKCommand(
        remote_id=0x0F0F0F, channel_mask=channel_to_mask(2), command=AOKButton.STOP
    )
    durations = [800] + [abs(t) for t in cmd.get_raw_timings()] * 3
    frame = decode_durations(durations)
    assert frame is not None and frame.channel == 2


def test_decode_jittered_capture() -> None:
    """Real captures have timing jitter; +/-25% still decodes."""
    import random

    rnd = random.Random(1)
    cmd = AOKCommand(
        remote_id=0x112233, channel_mask=channel_to_mask(5), command=AOKButton.UP
    )
    durations = [
        round(abs(t) * rnd.uniform(0.8, 1.25)) for t in cmd.get_raw_timings()
    ] * 2
    frame = decode_durations(durations)
    assert frame is not None and frame.remote_id == 0x112233 and frame.channel == 5


@pytest.mark.parametrize("code", ["", "garbage!!", "sgAAAA==", "00" * 40])
def test_decode_rejects_junk(code) -> None:
    """Non A-OK input decodes to None."""
    assert decode_learned_code(code) is None


def test_bad_checksum_rejected() -> None:
    """A single flipped bit fails the checksum."""
    bits = KNOWN[AOKButton.UP]
    flipped = bits[:40] + ("0" if bits[40] == "1" else "1") + bits[41:]
    assert decode_learned_code(flipped) is None


def test_mask_helpers() -> None:
    """Channel/mask conversion."""
    assert channel_to_mask(1) == 0x0100 and channel_to_mask(2) == 0x0200
    assert channel_to_mask(8) == 0x8000 and channel_to_mask(9) == 0x0001
    assert channel_to_mask(16) == 0x0080
    assert mask_to_channel(0x0400) == 3 and mask_to_channel(0x0300) is None
    assert {channel_to_mask(n) for n in range(1, 17)} == {1 << b for b in range(16)}
    with pytest.raises(ValueError):
        channel_to_mask(17)


def test_rm4_packet_matches_hardware_proven_packet() -> None:
    """The RM4 Pro packet is byte-identical to one that moved a real motor.

    Sent through an RM4 Pro (fw 62093) on 2026-11-28, it closed a Kirsch
    curtain (remote 553EDF, address 0x0200).
    """
    from pathlib import Path

    from custom_components.rf_blinds.protocol import build_rm4_rf_packet

    proven = base64.b64decode(
        (Path(__file__).parent / "rm4_down_553edf_0200.b64").read_text()[4:]
    )
    from custom_components.rf_blinds.protocol import frame_timings

    packet = build_rm4_rf_packet(
        frame_timings(0x553EDF, 0x0200, AOKButton.DOWN),
        frames=9,
        carrier_hz=433_840_000,
    )
    assert packet == proven
    assert packet[:2] == bytes([0xB1, 0xC0])


def test_rm4_packet_decodes() -> None:
    """RM4 Pro packets decode back to the same frame (like a learned capture)."""
    from custom_components.rf_blinds.protocol import build_rm4_rf_packet

    cmd = AOKCommand(remote_id=0x123456, channel_mask=0x0800, command=AOKButton.STOP)
    packet = build_rm4_rf_packet(cmd.get_raw_timings(), frames=1)
    assert int.from_bytes(packet[4:8], "little") == 433_920
    frame = decode_learned_code(base64.b64encode(packet).decode())
    assert (frame.remote_id, frame.channel_mask, frame.command) == (
        0x123456,
        0x0800,
        AOKButton.STOP,
    )
