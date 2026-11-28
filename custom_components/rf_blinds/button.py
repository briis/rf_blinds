"""Pairing buttons for A-OK RF motors.

Pairing a remote with a motor: press the motor's program button for 1 s
(it jogs once), then send UP within 10 s. Some A-OK motors want the
PROGRAM command instead, so that is offered as a disabled-by-default button.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import override

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_REMOTE_TYPE, REMOTE_TYPE_VIRTUAL, SUBENTRY_COVER
from .entity import AOKEntity
from .protocol import AOKButton

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class AOKButtonEntityDescription(ButtonEntityDescription):
    """Describes an A-OK button."""

    command: AOKButton


BUTTONS: tuple[AOKButtonEntityDescription, ...] = (
    AOKButtonEntityDescription(
        key="pair",
        translation_key="pair",
        entity_category=EntityCategory.CONFIG,
        command=AOKButton.UP,
    ),
    AOKButtonEntityDescription(
        key="program",
        translation_key="program",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        command=AOKButton.PROGRAM,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up pairing buttons for covers on a virtual remote."""
    if entry.data[CONF_REMOTE_TYPE] != REMOTE_TYPE_VIRTUAL:
        # A cloned remote is already paired with its motors.
        return
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_COVER:
            continue
        async_add_entities(
            [AOKPairButton(entry, subentry, d) for d in BUTTONS],
            config_subentry_id=subentry.subentry_id,
        )


class AOKPairButton(AOKEntity, ButtonEntity):
    """Sends a pairing command to one motor channel."""

    entity_description: AOKButtonEntityDescription

    def __init__(
        self,
        entry: ConfigEntry,
        subentry: ConfigSubentry,
        description: AOKButtonEntityDescription,
    ) -> None:
        """Initialize the button."""
        super().__init__(entry, subentry)
        self.entity_description = description
        self._attr_unique_id = (
            f"{entry.entry_id}_{subentry.subentry_id}_{description.key}"
        )

    @override
    async def async_press(self) -> None:
        """Send the pairing command."""
        await self._async_send_button(self.entity_description.command)
