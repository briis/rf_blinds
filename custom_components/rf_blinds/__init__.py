"""The RF Blinds integration.

Controls A-OK (and rebranded, e.g. Kirsch/Sega) 433.92 MHz shade and curtain
motors through any Home Assistant ``radio_frequency`` transmitter, such as a
Broadlink RM4 Pro.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import CONF_REMOTE_ID, CONF_REMOTE_TYPE, DOMAIN, REMOTE_TYPE_VIRTUAL
from .helpers import format_remote_id

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.COVER]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up an A-OK remote from a config entry."""
    remote = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        manufacturer="RF Blinds",
        model=(
            "Virtual remote"
            if entry.data[CONF_REMOTE_TYPE] == REMOTE_TYPE_VIRTUAL
            else "Cloned remote"
        ),
        name=entry.title,
        serial_number=format_remote_id(entry.data[CONF_REMOTE_ID]),
    )
    # Curtains link to the remote by device registry id (via_device_id).
    entry.runtime_data = remote.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload when the entry or its covers change."""
    await hass.config_entries.async_reload(entry.entry_id)
