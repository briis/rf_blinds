"""End-to-end: what the core Broadlink RF transmitter will put on the air."""

import pytest

pytest.importorskip("broadlink_async")

from homeassistant.components.broadlink.radio_frequency import (
    _type_byte_for_frequency,
    encode_rf_packet,
)

from custom_components.rf_blinds.protocol import (
    AOKButton,
    AOKCommand,
    broadlink_packet_to_durations,
    decode_durations,
)


@pytest.mark.parametrize("button", list(AOKButton))
def test_broadlink_packet_roundtrip(button: AOKButton) -> None:
    """Core's Broadlink encoder output decodes back to the same frame."""
    cmd = AOKCommand(remote_id=0x465016, channel_mask=0x0100, command=button)
    packet = encode_rf_packet(
        type_byte=_type_byte_for_frequency(cmd.frequency),
        repeat_count=cmd.repeat_count,
        timings_us=cmd.get_raw_timings(),
    )
    assert packet[0] == 0xB2 and packet[1] == 0
    durations = broadlink_packet_to_durations(packet)
    frame = decode_durations(durations)
    assert frame is not None
    assert (frame.remote_id, frame.channel_mask, frame.command) == (
        0x465016,
        0x0100,
        button,
    )
    # Broadlink's ~30 us tick keeps every timing within 6 % of the original.
    for got, want in zip(durations, cmd.get_raw_timings(), strict=True):
        assert abs(got - abs(want)) / abs(want) < 0.06
