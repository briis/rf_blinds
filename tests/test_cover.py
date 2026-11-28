"""Tests for the A-OK cover platform."""

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.cover import (
    ATTR_CURRENT_POSITION,
    ATTR_POSITION,
    DOMAIN as COVER_DOMAIN,
    SERVICE_CLOSE_COVER,
    SERVICE_OPEN_COVER,
    SERVICE_SET_COVER_POSITION,
    SERVICE_STOP_COVER,
    CoverState,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_SUPPORTED_FEATURES,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import ServiceValidationError
import pytest
from pytest_homeassistant.common import async_fire_time_changed, mock_restore_cache
from pytest_homeassistant.components.radio_frequency.common import (
    MockRadioFrequencyEntity,
)

from custom_components.rf_blinds.protocol import AOKButton, AOKCommand

from .conftest import REMOTE_ID, cover_subentry, make_entry, setup_entry

COVER = "cover.stue"


def sent(transmitter: MockRadioFrequencyEntity) -> list[AOKCommand]:
    """Return the A-OK commands sent so far."""
    cmds = [c.command for c in transmitter.send_command_calls]
    assert all(isinstance(c, AOKCommand) for c in cmds)
    return cmds  # type: ignore[return-value]


async def call(hass: HomeAssistant, service: str, **data) -> None:
    """Call a cover service."""
    await hass.services.async_call(
        COVER_DOMAIN, service, {ATTR_ENTITY_ID: COVER, **data}, blocking=True
    )


def advance(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float
) -> None:
    """Move time forward and fire timers."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)


async def test_open_sends_up_with_remote_and_mask(
    hass: HomeAssistant, transmitter: MockRadioFrequencyEntity
) -> None:
    """Opening sends UP with the remote ID and channel mask of the cover."""
    await setup_entry(hass, make_entry())
    await call(hass, SERVICE_OPEN_COVER)
    (cmd,) = sent(transmitter)
    assert (cmd.remote_id, cmd.channel_mask, cmd.command) == (
        REMOTE_ID,
        0x0100,
        AOKButton.UP,
    )
    assert cmd.frames == [AOKButton.UP] * 4 + [AOKButton.AFTER_UP_DOWN] * 4
    assert cmd.frequency == 433_920_000
    # Bit-identical to a capture of the real remote.
    assert (
        cmd.bits == "10100011010001100101000000010110000000010000000000001011101110001"
    )


async def test_timed_open_close_and_position(
    hass: HomeAssistant,
    transmitter: MockRadioFrequencyEntity,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Position is estimated from travel time; full moves send no STOP."""
    await setup_entry(hass, make_entry())
    state = hass.states.get(COVER)
    assert state.state == "unknown"
    assert state.attributes[ATTR_SUPPORTED_FEATURES] == 15

    await call(hass, SERVICE_OPEN_COVER)
    assert hass.states.get(COVER).state == CoverState.OPENING
    advance(hass, freezer, 10)
    await hass.async_block_till_done()
    assert hass.states.get(COVER).attributes[ATTR_CURRENT_POSITION] == 50
    advance(hass, freezer, 10.5)
    await hass.async_block_till_done()
    state = hass.states.get(COVER)
    assert state.state == CoverState.OPEN
    assert state.attributes[ATTR_CURRENT_POSITION] == 100

    await call(hass, SERVICE_CLOSE_COVER)
    assert hass.states.get(COVER).state == CoverState.CLOSING
    advance(hass, freezer, 21)
    await hass.async_block_till_done()
    assert hass.states.get(COVER).state == CoverState.CLOSED
    assert [c.command for c in sent(transmitter)] == [AOKButton.UP, AOKButton.DOWN]


async def test_set_position_sends_stop(
    hass: HomeAssistant,
    transmitter: MockRadioFrequencyEntity,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Moving to an intermediate position stops the motor after the right time."""
    mock_restore_cache(
        hass, [State(COVER, CoverState.CLOSED, {ATTR_CURRENT_POSITION: 0})]
    )
    await setup_entry(hass, make_entry())
    assert hass.states.get(COVER).attributes[ATTR_CURRENT_POSITION] == 0

    await call(hass, SERVICE_SET_COVER_POSITION, **{ATTR_POSITION: 30})
    advance(hass, freezer, 5)
    await hass.async_block_till_done()
    assert [c.command for c in sent(transmitter)] == [AOKButton.UP]
    advance(hass, freezer, 1.1)
    await hass.async_block_till_done()
    state = hass.states.get(COVER)
    assert state.attributes[ATTR_CURRENT_POSITION] == 30
    assert state.state == CoverState.OPEN
    assert [c.command for c in sent(transmitter)] == [AOKButton.UP, AOKButton.STOP]

    # Back down to 10 %: DOWN, then STOP after 4 s.
    await call(hass, SERVICE_SET_COVER_POSITION, **{ATTR_POSITION: 10})
    advance(hass, freezer, 4.1)
    await hass.async_block_till_done()
    assert hass.states.get(COVER).attributes[ATTR_CURRENT_POSITION] == 10
    assert [c.command for c in sent(transmitter)][-2:] == [
        AOKButton.DOWN,
        AOKButton.STOP,
    ]


async def test_stop_mid_move_keeps_estimate(
    hass: HomeAssistant,
    transmitter: MockRadioFrequencyEntity,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Stopping freezes the estimated position and cancels the timer."""
    mock_restore_cache(
        hass, [State(COVER, CoverState.OPEN, {ATTR_CURRENT_POSITION: 100})]
    )
    await setup_entry(hass, make_entry())
    await call(hass, SERVICE_CLOSE_COVER)
    advance(hass, freezer, 5)
    await hass.async_block_till_done()
    await call(hass, SERVICE_STOP_COVER)
    assert hass.states.get(COVER).attributes[ATTR_CURRENT_POSITION] == 75
    advance(hass, freezer, 30)
    await hass.async_block_till_done()
    assert hass.states.get(COVER).attributes[ATTR_CURRENT_POSITION] == 75
    assert [c.command for c in sent(transmitter)] == [AOKButton.DOWN, AOKButton.STOP]


async def test_reverse_while_moving(
    hass: HomeAssistant,
    transmitter: MockRadioFrequencyEntity,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Reversing mid-move continues from the estimated position."""
    mock_restore_cache(
        hass, [State(COVER, CoverState.CLOSED, {ATTR_CURRENT_POSITION: 0})]
    )
    await setup_entry(hass, make_entry())
    await call(hass, SERVICE_OPEN_COVER)
    advance(hass, freezer, 8)
    await hass.async_block_till_done()
    await call(hass, SERVICE_CLOSE_COVER)
    advance(hass, freezer, 4)
    await hass.async_block_till_done()
    assert hass.states.get(COVER).attributes[ATTR_CURRENT_POSITION] == 20
    advance(hass, freezer, 4.1)
    await hass.async_block_till_done()
    assert hass.states.get(COVER).state == CoverState.CLOSED


async def test_set_position_unknown_raises(
    hass: HomeAssistant, transmitter: MockRadioFrequencyEntity
) -> None:
    """An intermediate position needs a known starting point."""
    await setup_entry(hass, make_entry())
    with pytest.raises(ServiceValidationError):
        await call(hass, SERVICE_SET_COVER_POSITION, **{ATTR_POSITION: 40})
    assert not transmitter.send_command_calls


async def test_invert(
    hass: HomeAssistant, transmitter: MockRadioFrequencyEntity
) -> None:
    """Invert swaps UP and DOWN."""
    await setup_entry(hass, make_entry(subentries=[cover_subentry(invert=True)]))
    await call(hass, SERVICE_OPEN_COVER)
    await call(hass, SERVICE_CLOSE_COVER)
    assert [c.command for c in sent(transmitter)] == [AOKButton.DOWN, AOKButton.UP]


async def test_without_travel_times(
    hass: HomeAssistant, transmitter: MockRadioFrequencyEntity
) -> None:
    """Without travel times: open/close/stop with assumed state, no position."""
    await setup_entry(
        hass, make_entry(subentries=[cover_subentry(open_time=0, close_time=0)])
    )
    state = hass.states.get(COVER)
    assert state.attributes[ATTR_SUPPORTED_FEATURES] == 11
    await call(hass, SERVICE_CLOSE_COVER)
    assert hass.states.get(COVER).state == CoverState.CLOSED
    await call(hass, SERVICE_OPEN_COVER)
    state = hass.states.get(COVER)
    assert state.state == CoverState.OPEN
    assert ATTR_CURRENT_POSITION not in state.attributes


async def test_multiple_covers_and_availability(
    hass: HomeAssistant, transmitter: MockRadioFrequencyEntity
) -> None:
    """Each subentry is its own cover; covers follow transmitter availability."""
    await setup_entry(
        hass,
        make_entry(subentries=[cover_subentry(), cover_subentry("Kokken", 0x0200)]),
    )
    await hass.services.async_call(
        COVER_DOMAIN,
        SERVICE_OPEN_COVER,
        {ATTR_ENTITY_ID: "cover.kokken"},
        blocking=True,
    )
    assert sent(transmitter)[0].channel_mask == 0x0200

    hass.states.async_set(transmitter.entity_id, STATE_UNAVAILABLE)
    await hass.async_block_till_done()
    assert hass.states.get(COVER).state == STATE_UNAVAILABLE


async def test_pair_buttons_only_on_virtual_remote(
    hass: HomeAssistant, transmitter: MockRadioFrequencyEntity
) -> None:
    """A virtual remote gets a Pair button that sends UP; clones get none."""
    await setup_entry(hass, make_entry(remote_type="virtual"))
    await hass.services.async_call(
        "button", "press", {ATTR_ENTITY_ID: "button.stue_pair"}, blocking=True
    )
    assert sent(transmitter)[0].command == AOKButton.UP
    assert hass.states.get("button.stue_send_program") is None  # disabled by default


async def test_clone_has_no_pair_button(
    hass: HomeAssistant, transmitter: MockRadioFrequencyEntity
) -> None:
    """Cloned remotes are already paired."""
    await setup_entry(hass, make_entry())
    assert hass.states.get("button.stue_pair") is None


async def test_device_links_and_area_change(
    hass: HomeAssistant,
    transmitter: MockRadioFrequencyEntity,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Curtains link to the remote device; assigning an area keeps them working.

    Regression: DeviceInfo(via_device=...) is deprecated in 2026.11 and broke
    the cover when its area was changed in the UI.
    """
    from homeassistant.helpers import (
        area_registry as ar,
        device_registry as dr,
        entity_registry as er,
    )

    entry = await setup_entry(hass, make_entry())
    dev_reg = dr.async_get(hass)
    remote = dev_reg.async_get_device_by_identifier(
        ("rf_blinds", entry.entry_id), entry.entry_id
    )
    ent = er.async_get(hass).async_get(COVER)
    curtain = dev_reg.async_get(ent.device_id)
    assert curtain.via_device_id == remote.id

    area = ar.async_get(hass).async_create("Stue")
    dev_reg.async_update_device(curtain.id, area_id=area.id)
    await hass.async_block_till_done()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(COVER).state != STATE_UNAVAILABLE
    await call(hass, SERVICE_OPEN_COVER)
    assert "deprecated" not in caplog.text
