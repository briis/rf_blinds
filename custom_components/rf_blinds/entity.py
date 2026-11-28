"""Base entity for the RF Blinds integration."""

from __future__ import annotations

import asyncio
import base64
import logging
from typing import override

from homeassistant.components.radio_frequency import (
    RadioFrequencyTransmitterConsumerEntity,
)
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.util.hass_dict import HassKey

from .const import (
    COMMAND_GAP,
    CONF_CHANNEL_MASK,
    CONF_REMOTE_ID,
    CONF_REPEATS,
    CONF_TRANSMITTER,
    DEFAULT_REPEATS,
    DOMAIN,
)
from .helpers import async_find_broadlink_rm4_remote, format_mask
from .protocol import AOKButton, AOKCommand, build_rm4_rf_packet

_LOGGER = logging.getLogger(__name__)

_TRANSMITTER_LOCKS: HassKey[dict[str, asyncio.Lock]] = HassKey(f"{DOMAIN}_locks")


def _transmitter_lock(hass: HomeAssistant, transmitter: str) -> asyncio.Lock:
    """Return a lock shared by everything sending through one transmitter."""
    locks = hass.data.setdefault(_TRANSMITTER_LOCKS, {})
    if transmitter not in locks:
        locks[transmitter] = asyncio.Lock()
    return locks[transmitter]


class AOKEntity(RadioFrequencyTransmitterConsumerEntity):
    """An entity that controls one A-OK motor channel."""

    _attr_has_entity_name = True
    _attr_assumed_state = True
    _rm4_remote: str | None = None

    def __init__(self, entry: ConfigEntry, subentry: ConfigSubentry) -> None:
        """Initialize the entity."""
        self._rf_transmitter_entity_id = entry.data[CONF_TRANSMITTER]
        self._remote_id: int = entry.data[CONF_REMOTE_ID]
        self._repeats: int = entry.data.get(CONF_REPEATS, DEFAULT_REPEATS)
        self._channel_mask: int = subentry.data[CONF_CHANNEL_MASK]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_{subentry.subentry_id}")},
            manufacturer="RF Blinds",
            model="RF motor",
            model_id=format_mask(self._channel_mask),
            name=subentry.title,
            via_device_id=entry.runtime_data,
        )

    @override
    async def async_added_to_hass(self) -> None:
        """Pick how commands are sent."""
        await super().async_added_to_hass()
        self._rm4_remote = async_find_broadlink_rm4_remote(
            self.hass, self._rf_transmitter_entity_id
        )
        if self._rm4_remote:
            _LOGGER.debug(
                "%s: sending RM4 Pro packets via %s", self.entity_id, self._rm4_remote
            )

    async def _async_send_button(self, button: AOKButton) -> None:
        """Send one A-OK command, serialised per transmitter."""
        command = AOKCommand(
            remote_id=self._remote_id,
            channel_mask=self._channel_mask,
            command=button,
            repeats=self._repeats,
        )
        async with _transmitter_lock(self.hass, self._rf_transmitter_entity_id):
            if self._rm4_remote:
                await self._async_send_rm4(command)
            else:
                await self._send_command(command)
            await asyncio.sleep(COMMAND_GAP)

    async def _async_send_rm4(self, command: AOKCommand) -> None:
        """Send an RM4 Pro packet through the Broadlink remote entity.

        Workaround for HA 2026.11, whose Broadlink RF transmitter sends a
        packet format the RM4 Pro does not transmit.
        """
        packet = build_rm4_rf_packet(
            command.get_raw_timings(),
            frames=1,  # the command's timings already hold every frame
            carrier_hz=command.frequency,
        )
        await self.hass.services.async_call(
            "remote",
            "send_command",
            {
                "entity_id": self._rm4_remote,
                "command": "b64:" + base64.b64encode(packet).decode(),
            },
            blocking=True,
            context=self._context,
        )
