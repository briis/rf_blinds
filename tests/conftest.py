"""Fixtures for RF Blinds tests."""

from collections.abc import Iterator
from unittest.mock import patch

from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.radio_frequency.common import (
    MockRadioFrequencyEntity,
)

from custom_components.rf_blinds.const import (
    CONF_CHANNEL_MASK,
    CONF_CLOSE_TIME,
    CONF_DEVICE_CLASS,
    CONF_INVERT,
    CONF_OPEN_TIME,
    CONF_REMOTE_ID,
    CONF_REMOTE_TYPE,
    CONF_REPEATS,
    CONF_TRANSMITTER,
    DOMAIN,
    REMOTE_TYPE_CLONE,
    SUBENTRY_COVER,
)

TRANSMITTER = "radio_frequency.test_rf_transmitter"
REMOTE_ID = 0x465016


@pytest.fixture(autouse=True)
def no_command_gap() -> Iterator[None]:
    """Don't wait between RF commands in tests."""
    with patch("custom_components.rf_blinds.entity.COMMAND_GAP", 0):
        yield


def cover_subentry(
    title: str = "Stue",
    mask: int = 0x0100,
    open_time: float = 20,
    close_time: float = 20,
    invert: bool = False,
) -> ConfigSubentryData:
    """Return cover subentry data."""
    return ConfigSubentryData(
        subentry_type=SUBENTRY_COVER,
        title=title,
        unique_id=f"0x{mask:04X}",
        data={
            CONF_CHANNEL_MASK: mask,
            CONF_DEVICE_CLASS: "shade",
            CONF_OPEN_TIME: open_time,
            CONF_CLOSE_TIME: close_time,
            CONF_INVERT: invert,
        },
    )


def make_entry(
    remote_type: str = REMOTE_TYPE_CLONE,
    subentries: list[ConfigSubentryData] | None = None,
) -> MockConfigEntry:
    """Return a config entry for a remote."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Kirsch stue",
        unique_id=f"{REMOTE_ID:06X}",
        data={
            CONF_TRANSMITTER: TRANSMITTER,
            CONF_REMOTE_TYPE: remote_type,
            CONF_REMOTE_ID: REMOTE_ID,
            CONF_REPEATS: 8,
        },
        subentries_data=subentries if subentries is not None else [cover_subentry()],
    )


async def setup_entry(hass: HomeAssistant, entry: MockConfigEntry) -> MockConfigEntry:
    """Add and set up an entry."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
def transmitter(mock_rf_entity: MockRadioFrequencyEntity) -> MockRadioFrequencyEntity:
    """Return the mock RF transmitter."""
    return mock_rf_entity


@pytest.fixture(autouse=True)
def no_deprecations(caplog: pytest.LogCaptureFixture) -> Iterator[None]:
    """Fail any test that triggers a Home Assistant deprecation report."""
    yield
    reports = [
        r.getMessage()
        for r in caplog.records
        if "deprecated" in r.getMessage() and "rf_blinds" in r.getMessage()
    ]
    assert not reports, reports
