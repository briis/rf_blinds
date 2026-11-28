"""Helpers for the RF Blinds integration."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.storage import Store

from .protocol import DecodedFrame, decode_learned_code

_LOGGER = logging.getLogger(__name__)

BROADLINK_DOMAIN = "broadlink"
_BROADLINK_CODE_STORAGE_VERSION = 1


@dataclass(frozen=True)
class LearnedCode:
    """An A-OK code found among the Broadlink integration's learned commands."""

    key: str
    label: str
    frame: DecodedFrame


def format_remote_id(remote_id: int) -> str:
    """Format a remote ID for display and storage."""
    return f"{remote_id:06X}"


def format_mask(mask: int) -> str:
    """Format a channel mask for display."""
    return f"0x{mask:04X}"


async def async_get_broadlink_learned_codes(hass: HomeAssistant) -> list[LearnedCode]:
    """Return A-OK codes learned with the core Broadlink integration.

    ``remote.learn_command`` (command_type: rf) stores codes in
    ``.storage/broadlink_remote_<mac>_codes``. That store is only read here,
    never written. Codes that are not A-OK frames are skipped.
    """
    found: list[LearnedCode] = []
    for entry in hass.config_entries.async_entries(BROADLINK_DOMAIN):
        if not entry.unique_id:
            continue
        store: Store[dict[str, Any]] = Store(
            hass,
            _BROADLINK_CODE_STORAGE_VERSION,
            f"broadlink_remote_{entry.unique_id}_codes",
        )
        try:
            data = await store.async_load() or {}
        except Exception:
            _LOGGER.debug("Could not read Broadlink codes for %s", entry.title)
            continue
        for device, commands in data.items():
            if not isinstance(commands, dict):
                continue
            for command, code in commands.items():
                codes = code if isinstance(code, list) else [code]
                for idx, single in enumerate(codes):
                    if not isinstance(single, str):
                        continue
                    if (frame := decode_learned_code(single)) is None:
                        continue
                    suffix = f" #{idx + 1}" if len(codes) > 1 else ""
                    found.append(
                        LearnedCode(
                            key=f"{entry.entry_id}|{device}|{command}|{idx}",
                            label=(
                                f"{device} / {command}{suffix} "
                                f"({entry.title}: remote {format_remote_id(frame.remote_id)}, "
                                f"address {format_mask(frame.channel_mask)})"
                            ),
                            frame=frame,
                        )
                    )
    return found


def broadlink_core_encodes_rm4_rf() -> bool:
    """Return True if core's Broadlink RF transmitter builds RM4 Pro packets.

    HA 2026.11 sends a generic 0xB2 packet, which an RM4 Pro does not
    transmit. Newer core versions build the RM4 Pro (0xB1) format themselves,
    and then the normal radio_frequency path is used.
    """
    try:
        from homeassistant.components.broadlink import (
            radio_frequency as bl_rf,
        )
    except ImportError:
        return True
    return hasattr(bl_rf, "encode_rm4_rf_packet")


@callback
def async_find_broadlink_rm4_remote(
    hass: HomeAssistant, transmitter_entity_id: str
) -> str | None:
    """Return the Broadlink remote entity next to an RM4 Pro RF transmitter.

    Returns None if the transmitter is not a Broadlink RM4 Pro, or if core
    already sends RM4 Pro packets correctly.
    """
    ent_reg = er.async_get(hass)
    transmitter = ent_reg.async_get(transmitter_entity_id)
    if (
        transmitter is None
        or transmitter.platform != BROADLINK_DOMAIN
        or transmitter.device_id is None
    ):
        return None
    device = dr.async_get(hass).async_get(transmitter.device_id)
    if device is None or "rm4" not in (device.model or "").lower().replace(" ", ""):
        return None
    if "pro" not in (device.model or "").lower():
        return None
    if broadlink_core_encodes_rm4_rf():
        return None
    for entry in er.async_entries_for_device(ent_reg, transmitter.device_id):
        if entry.domain == "remote" and entry.platform == BROADLINK_DOMAIN:
            return entry.entity_id
    return None
