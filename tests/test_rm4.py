"""Tests for the Broadlink RM4 Pro send path (HA 2026.11 workaround)."""

import base64
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service
from pytest_homeassistant.components.radio_frequency.common import (
    MockRadioFrequencyEntity,
)

from custom_components.rf_blinds.helpers import async_find_broadlink_rm4_remote
from custom_components.rf_blinds.protocol import AOKButton, decode_learned_code

from .conftest import REMOTE_ID, make_entry, setup_entry

RM4_TRANSMITTER = "radio_frequency.broadlink_living_room_rf_transmitter"
RM4_REMOTE = "remote.broadlink_living_room"


def _register_broadlink(hass: HomeAssistant, model: str) -> None:
    """Register a Broadlink device with an RF transmitter and a remote entity."""
    bl_entry = MockConfigEntry(domain="broadlink", unique_id="e870723f258d")
    bl_entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=bl_entry.entry_id,
        identifiers={("broadlink", "e870723f258d")},
        manufacturer="Broadlink",
        model=model,
    )
    ent_reg = er.async_get(hass)
    ent_reg.async_get_or_create(
        "radio_frequency",
        "broadlink",
        "e870723f258d",
        suggested_object_id="broadlink_living_room_rf_transmitter",
        device_id=device.id,
        config_entry=bl_entry,
    )
    ent_reg.async_get_or_create(
        "remote",
        "broadlink",
        "e870723f258d",
        suggested_object_id="broadlink_living_room",
        device_id=device.id,
        config_entry=bl_entry,
    )


@pytest.mark.parametrize(
    ("model", "core_fixed", "expected"),
    [
        ("RM4 pro", False, RM4_REMOTE),
        ("RM4 pro", True, None),
        ("RM4 mini", False, None),
        ("RM pro", False, None),
    ],
)
async def test_find_rm4_remote(
    hass: HomeAssistant, model: str, core_fixed: bool, expected: str | None
) -> None:
    """Only an RM4 Pro on a core without RM4 encoding uses the workaround."""
    _register_broadlink(hass, model)
    with patch(
        "custom_components.rf_blinds.helpers.broadlink_core_encodes_rm4_rf",
        return_value=core_fixed,
    ):
        assert async_find_broadlink_rm4_remote(hass, RM4_TRANSMITTER) == expected
    assert async_find_broadlink_rm4_remote(hass, "radio_frequency.other") is None


async def test_cover_sends_rm4_packet_via_remote(
    hass: HomeAssistant, transmitter: MockRadioFrequencyEntity
) -> None:
    """With an RM4 Pro, the cover sends an 0xB1 packet through remote.send_command."""
    calls = async_mock_service(hass, "remote", "send_command")
    with patch(
        "custom_components.rf_blinds.entity.async_find_broadlink_rm4_remote",
        return_value=RM4_REMOTE,
    ):
        await setup_entry(hass, make_entry())
    await hass.services.async_call(
        "cover", "close_cover", {"entity_id": "cover.stue"}, blocking=True
    )
    assert not transmitter.send_command_calls
    (call,) = calls
    assert (
        call.data["entity_id"] == [RM4_REMOTE] or call.data["entity_id"] == RM4_REMOTE
    )
    code = call.data["command"]
    code = code[0] if isinstance(code, list) else code
    packet = base64.b64decode(code.removeprefix("b64:"))
    assert packet[:2] == bytes([0xB1, 0xC0])
    frame = decode_learned_code(code)
    assert (frame.remote_id, frame.channel_mask, frame.command) == (
        REMOTE_ID,
        0x0100,
        AOKButton.DOWN,
    )
    # Every frame is written out in full.
    assert packet.count(packet[8:20]) == 8  # entry has 8 repeats
