"""Tests for the RF Blinds config flow."""

import base64
from typing import Any

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.radio_frequency.common import (
    MockRadioFrequencyEntity,
)

from custom_components.rf_blinds.const import (
    CONF_BROADLINK_CODE,
    CONF_CHANNEL,
    CONF_CHANNEL_MASK,
    CONF_CLOSE_TIME,
    CONF_DEVICE_CLASS,
    CONF_INVERT,
    CONF_LEARNED_CODE,
    CONF_OPEN_TIME,
    CONF_REMOTE_ID,
    CONF_REMOTE_TYPE,
    CONF_REPEATS,
    CONF_TRANSMITTER,
    DOMAIN,
    REMOTE_TYPE_CLONE,
    REMOTE_TYPE_VIRTUAL,
    SECTION_ADVANCED,
    SUBENTRY_COVER,
)
from custom_components.rf_blinds.protocol import (
    BROADLINK_TICK_US,
    AOKButton,
    AOKCommand,
)

from .conftest import REMOTE_ID, TRANSMITTER, make_entry, setup_entry

UP_BITS = "10100011010001100101000000010110000000010000000000001011101110001"
SETTINGS = {
    CONF_DEVICE_CLASS: "curtain",
    CONF_OPEN_TIME: 18,
    CONF_CLOSE_TIME: 17.5,
    CONF_INVERT: False,
}


def learned_b64(remote_id: int, mask: int, button: AOKButton = AOKButton.UP) -> str:
    """Return a Broadlink-style learned RF code (0xB2) for an A-OK frame."""
    timings = AOKCommand(
        remote_id=remote_id, channel_mask=mask, command=button
    ).get_raw_timings()
    body = bytearray()
    for _ in range(3):
        for t in timings:
            div, mod = divmod(max(round(abs(t) / BROADLINK_TICK_US), 1), 256)
            if div:
                body += bytes([0, div])
            body.append(mod)
    packet = bytes([0xB2, 0, len(body) & 0xFF, len(body) >> 8]) + bytes(body)
    return base64.b64encode(packet).decode()


async def start(hass: HomeAssistant, remote_type: str) -> dict[str, Any]:
    """Start a flow and choose the remote type."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_TRANSMITTER: TRANSMITTER, CONF_REMOTE_TYPE: remote_type},
    )


async def test_no_transmitters(hass: HomeAssistant, init_radio_frequency: None) -> None:
    """Abort without any RF transmitter."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_transmitters"


async def test_no_compatible_transmitter(
    hass: HomeAssistant, init_radio_frequency: None
) -> None:
    """Abort when no transmitter covers 433.92 MHz."""
    from homeassistant.components.radio_frequency import DATA_COMPONENT

    await hass.data[DATA_COMPONENT].async_add_entities(
        [MockRadioFrequencyEntity("rf315", [(314_000_000, 316_000_000)])]
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["reason"] == "no_compatible_transmitters"


async def test_virtual_remote(
    hass: HomeAssistant, mock_rf_entity: MockRadioFrequencyEntity
) -> None:
    """Create a virtual remote with a chosen ID."""
    result = await start(hass, REMOTE_TYPE_VIRTUAL)
    assert result["step_id"] == "virtual"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "HA remote", CONF_REMOTE_ID: "zz"}
    )
    assert result["errors"] == {CONF_REMOTE_ID: "invalid_remote_id"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "HA remote", CONF_REMOTE_ID: "0x00beef"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_TRANSMITTER: TRANSMITTER,
        CONF_REMOTE_TYPE: REMOTE_TYPE_VIRTUAL,
        CONF_REMOTE_ID: 0x00BEEF,
        CONF_REPEATS: 9,
    }
    assert result["result"].unique_id == "00BEEF"


async def test_clone_from_pasted_code(
    hass: HomeAssistant, mock_rf_entity: MockRadioFrequencyEntity
) -> None:
    """Clone a remote from a pasted capture and create its first curtain."""
    result = await start(hass, REMOTE_TYPE_CLONE)
    assert result["step_id"] == "clone"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Kirsch"}
    )
    assert result["errors"] == {"base": "code_required"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Kirsch", CONF_LEARNED_CODE: "bm90IGEgY29kZQ=="}
    )
    assert result["errors"] == {"base": "invalid_code"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_NAME: "Kirsch",
            CONF_LEARNED_CODE: f"b64:{learned_b64(REMOTE_ID, 0x0400)}",
        },
    )
    assert result["step_id"] == "clone_cover"
    assert result["description_placeholders"] == {
        "remote_id": "465016",
        "mask": "0x0400",
    }
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Stue venstre", **SETTINGS}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.data[CONF_REMOTE_ID] == REMOTE_ID
    (sub,) = entry.subentries.values()
    assert sub.subentry_type == SUBENTRY_COVER
    assert sub.title == "Stue venstre"
    assert sub.data == {CONF_CHANNEL_MASK: 0x0400, **SETTINGS}
    await hass.async_block_till_done()
    assert hass.states.get("cover.stue_venstre") is not None


async def test_clone_from_broadlink_store(
    hass: HomeAssistant,
    mock_rf_entity: MockRadioFrequencyEntity,
    hass_storage: dict[str, Any],
) -> None:
    """Codes learned with the Broadlink integration are offered in a list."""
    bl = MockConfigEntry(
        domain="broadlink", title="BroadLink Living Room", unique_id="e870723f258d"
    )
    bl.add_to_hass(hass)
    hass_storage["broadlink_remote_e870723f258d_codes"] = {
        "version": 1,
        "data": {
            "kirsch": {
                "stue_op": learned_b64(REMOTE_ID, 0x0100),
                "tv": "JgBQAAABJ5MSEhI3",
            },
            "ir_device": {"power": ["JgAcAB0dHR0", learned_b64(0x111111, 0x0001)]},
        },
    }
    result = await start(hass, REMOTE_TYPE_CLONE)
    options = result["data_schema"].schema[CONF_BROADLINK_CODE].config["options"]
    labels = [o["label"] for o in options]
    assert len(options) == 2
    assert labels[0].startswith(
        "kirsch / stue_op (BroadLink Living Room: remote 465016"
    )
    assert "power #2" in labels[1]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "Kirsch", CONF_BROADLINK_CODE: options[0]["value"]},
    )
    assert result["step_id"] == "clone_cover"
    assert result["description_placeholders"]["mask"] == "0x0100"


async def test_duplicate_remote_aborts(
    hass: HomeAssistant, mock_rf_entity: MockRadioFrequencyEntity
) -> None:
    """The same remote can only be added once."""
    make_entry().add_to_hass(hass)
    result = await start(hass, REMOTE_TYPE_CLONE)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Again", CONF_LEARNED_CODE: UP_BITS}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_add_cover_to_virtual_remote(
    hass: HomeAssistant, mock_rf_entity: MockRadioFrequencyEntity
) -> None:
    """Add curtains to a virtual remote; used channels are not offered."""
    entry = await setup_entry(hass, make_entry(REMOTE_TYPE_VIRTUAL, subentries=[]))
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_COVER), context={"source": SOURCE_USER}
    )
    assert result["step_id"] == "user_virtual"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {CONF_NAME: "Soveværelse", CONF_CHANNEL: "3", **SETTINGS}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    (sub,) = entry.subentries.values()
    assert sub.data[CONF_CHANNEL_MASK] == 0x0400
    assert hass.states.get("cover.sovevaerelse") is not None
    assert hass.states.get("button.sovevaerelse_pair") is not None

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_COVER), context={"source": SOURCE_USER}
    )
    options = result["data_schema"].schema[CONF_CHANNEL].config["options"]
    assert "3" not in options and len(options) == 15


async def test_add_cover_to_cloned_remote(
    hass: HomeAssistant, mock_rf_entity: MockRadioFrequencyEntity
) -> None:
    """Covers on a cloned remote: pick a channel, or use the advanced inputs."""
    entry = await setup_entry(hass, make_entry())  # has 0x0100 (channel 1)
    configure = hass.config_entries.subentries.async_configure

    async def new_flow() -> dict[str, Any]:
        flow = await hass.config_entries.subentries.async_init(
            (entry.entry_id, SUBENTRY_COVER), context={"source": SOURCE_USER}
        )
        assert flow["step_id"] == "user_clone"
        return flow

    def adv(**kw: Any) -> dict[str, Any]:
        return {SECTION_ADVANCED: kw}

    flow = await new_flow()
    options = flow["data_schema"].schema[CONF_CHANNEL].config["options"]
    assert "1" not in options and options[0] == "2"

    result = await configure(
        flow["flow_id"],
        {CONF_NAME: "X", **adv(learned_code=learned_b64(0x999999, 2)), **SETTINGS},
    )
    assert result["errors"] == {"base": "wrong_remote"}
    result = await configure(
        flow["flow_id"], {CONF_NAME: "X", **adv(learned_code=UP_BITS), **SETTINGS}
    )
    assert result["errors"] == {"base": "channel_in_use"}
    result = await configure(
        flow["flow_id"], {CONF_NAME: "X", **adv(channel_mask="0000"), **SETTINGS}
    )
    assert result["errors"] == {CONF_CHANNEL_MASK: "invalid_mask"}
    # A learned code in the advanced section wins over the channel list.
    result = await configure(
        flow["flow_id"],
        {
            CONF_NAME: "Køkken",
            CONF_CHANNEL: "5",
            **adv(learned_code=learned_b64(REMOTE_ID, 0x0200)),
            **SETTINGS,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    # The normal case: just pick the channel, nothing to learn.
    flow = await new_flow()
    result = await configure(
        flow["flow_id"],
        {CONF_NAME: "Spisestue", CONF_CHANNEL: "6", SECTION_ADVANCED: {}, **SETTINGS},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert {s.data[CONF_CHANNEL_MASK] for s in entry.subentries.values()} == {
        0x0100,
        0x0200,
        0x2000,
    }
    assert hass.states.get("cover.kokken") is not None
    assert hass.states.get("cover.spisestue") is not None


async def test_reconfigure_cover(
    hass: HomeAssistant, mock_rf_entity: MockRadioFrequencyEntity
) -> None:
    """Rename a cover and add travel times; the address is kept."""
    entry = await setup_entry(hass, make_entry())
    sub = next(iter(entry.subentries.values()))
    result = await entry.start_subentry_reconfigure_flow(hass, sub.subentry_id)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {CONF_NAME: "Stue højre", **SETTINGS}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    sub = entry.subentries[sub.subentry_id]
    assert sub.title == "Stue højre"
    assert sub.data[CONF_CHANNEL_MASK] == 0x0100
    assert sub.data[CONF_DEVICE_CLASS] == "curtain"


async def test_reconfigure_remote(
    hass: HomeAssistant, mock_rf_entity: MockRadioFrequencyEntity
) -> None:
    """Change frame repeats."""
    entry = await setup_entry(hass, make_entry())
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TRANSMITTER: TRANSMITTER, CONF_REPEATS: 10}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_REPEATS] == 10
