"""Config flow for the RF Blinds integration.

A config entry is one remote (a 24-bit A-OK remote ID sent through one RF
transmitter). Each motor/curtain is a ``cover`` subentry with its own
channel mask.
"""

from __future__ import annotations

import random
from typing import Any, override

from homeassistant.components.cover import CoverDeviceClass
from homeassistant.components.radio_frequency import async_get_transmitters
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryData,
    ConfigSubentryFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector
import probatio

from .const import (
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
    DEFAULT_DEVICE_CLASS,
    DEFAULT_REPEATS,
    DEVICE_CLASSES,
    DOMAIN,
    MAX_REPEATS,
    MAX_TRAVEL_TIME,
    MIN_REPEATS,
    REMOTE_TYPE_CLONE,
    REMOTE_TYPE_VIRTUAL,
    SECTION_ADVANCED,
    SUBENTRY_COVER,
)
from .helpers import (
    LearnedCode,
    async_get_broadlink_learned_codes,
    format_mask,
    format_remote_id,
)
from .protocol import (
    FREQUENCY,
    MAX_CHANNEL,
    MODULATION,
    DecodedFrame,
    channel_to_mask,
    decode_learned_code,
)


def _parse_hex(value: str, bits: int) -> int | None:
    """Parse a hex string (optional 0x) into an int of at most ``bits`` bits."""
    value = value.strip().lower().removeprefix("0x")
    try:
        number = int(value, 16)
    except ValueError:
        return None
    return number if 0 <= number < (1 << bits) else None


def _cover_settings_schema(defaults: dict[str, Any]) -> dict[Any, Any]:
    """Return the fields shared by all cover forms."""
    return {
        probatio.Required(
            CONF_DEVICE_CLASS,
            default=defaults.get(CONF_DEVICE_CLASS, DEFAULT_DEVICE_CLASS),
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[str(dc) for dc in DEVICE_CLASSES],
                mode=selector.SelectSelectorMode.DROPDOWN,
                translation_key="device_class",
            )
        ),
        probatio.Required(
            CONF_OPEN_TIME, default=defaults.get(CONF_OPEN_TIME, 0)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=MAX_TRAVEL_TIME,
                step=0.5,
                unit_of_measurement="s",
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
        probatio.Required(
            CONF_CLOSE_TIME, default=defaults.get(CONF_CLOSE_TIME, 0)
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=MAX_TRAVEL_TIME,
                step=0.5,
                unit_of_measurement="s",
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
        probatio.Required(
            CONF_INVERT, default=defaults.get(CONF_INVERT, False)
        ): selector.BooleanSelector(),
    }


def _cover_data(user_input: dict[str, Any], channel_mask: int) -> dict[str, Any]:
    """Build the data stored in a cover subentry."""
    return {
        CONF_CHANNEL_MASK: channel_mask,
        CONF_DEVICE_CLASS: str(CoverDeviceClass(user_input[CONF_DEVICE_CLASS])),
        CONF_OPEN_TIME: float(user_input[CONF_OPEN_TIME]),
        CONF_CLOSE_TIME: float(user_input[CONF_CLOSE_TIME]),
        CONF_INVERT: bool(user_input[CONF_INVERT]),
    }


def _learned_code_fields(codes: list[LearnedCode]) -> dict[Any, Any]:
    """Return the fields used to supply a learned code."""
    fields: dict[Any, Any] = {}
    if codes:
        fields[probatio.Optional(CONF_BROADLINK_CODE)] = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[
                    selector.SelectOptionDict(value=c.key, label=c.label) for c in codes
                ],
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        )
    fields[probatio.Optional(CONF_LEARNED_CODE)] = selector.TextSelector(
        selector.TextSelectorConfig(multiline=True)
    )
    return fields


def _decode_input(
    user_input: dict[str, Any], codes: list[LearnedCode]
) -> tuple[DecodedFrame | None, str | None]:
    """Decode the code chosen or pasted by the user. Returns (frame, error)."""
    if key := user_input.get(CONF_BROADLINK_CODE):
        for code in codes:
            if code.key == key:
                return code.frame, None
    if raw := (user_input.get(CONF_LEARNED_CODE) or "").strip():
        if (frame := decode_learned_code(raw)) is None:
            return None, "invalid_code"
        return frame, None
    return None, "code_required"


class RFBlindsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for a blind remote."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._transmitter: str | None = None
        self._name: str | None = None
        self._frame: DecodedFrame | None = None
        self._codes: list[LearnedCode] = []

    @classmethod
    @callback
    @override
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the subentry types this integration supports."""
        return {SUBENTRY_COVER: CoverSubentryFlow}

    def _transmitters(self) -> list[str] | None:
        """Return compatible transmitters, or None if radio_frequency has none."""
        try:
            return async_get_transmitters(self.hass, FREQUENCY, MODULATION)
        except HomeAssistantError:
            return None

    def _transmitter_selector(self) -> selector.EntitySelector:
        return selector.EntitySelector(
            selector.EntitySelectorConfig(include_entities=self._transmitters() or [])
        )

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the transmitter and the kind of remote."""
        transmitters = self._transmitters()
        if transmitters is None:
            return self.async_abort(reason="no_transmitters")
        if not transmitters:
            return self.async_abort(
                reason="no_compatible_transmitters",
                description_placeholders={"frequency": "433.92 MHz"},
            )

        if user_input is not None:
            self._transmitter = user_input[CONF_TRANSMITTER]
            if user_input[CONF_REMOTE_TYPE] == REMOTE_TYPE_VIRTUAL:
                return await self.async_step_virtual()
            return await self.async_step_clone()

        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_TRANSMITTER, default=transmitters[0]
                    ): self._transmitter_selector(),
                    probatio.Required(
                        CONF_REMOTE_TYPE, default=REMOTE_TYPE_CLONE
                    ): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[REMOTE_TYPE_CLONE, REMOTE_TYPE_VIRTUAL],
                            mode=selector.SelectSelectorMode.LIST,
                            translation_key="remote_type",
                        )
                    ),
                }
            ),
        )

    async def async_step_virtual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Create a new remote ID that motors are paired with."""
        errors: dict[str, str] = {}
        if user_input is not None:
            remote_id = _parse_hex(user_input[CONF_REMOTE_ID], 24)
            if remote_id is None:
                errors[CONF_REMOTE_ID] = "invalid_remote_id"
            else:
                await self.async_set_unique_id(format_remote_id(remote_id))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data={
                        CONF_TRANSMITTER: self._transmitter,
                        CONF_REMOTE_TYPE: REMOTE_TYPE_VIRTUAL,
                        CONF_REMOTE_ID: remote_id,
                        CONF_REPEATS: DEFAULT_REPEATS,
                    },
                )

        suggested = format_remote_id(random.SystemRandom().randrange(1, 0xFFFFFF))
        return self.async_show_form(
            step_id="virtual",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_NAME, default="Home Assistant remote"
                    ): selector.TextSelector(),
                    probatio.Required(
                        CONF_REMOTE_ID, default=suggested
                    ): selector.TextSelector(),
                }
            ),
            errors=errors,
        )

    async def async_step_clone(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Take over an existing remote from one of its learned codes."""
        errors: dict[str, str] = {}
        if not self._codes:
            self._codes = await async_get_broadlink_learned_codes(self.hass)

        if user_input is not None:
            frame, error = _decode_input(user_input, self._codes)
            if frame is None:
                errors["base"] = error or "invalid_code"
            else:
                await self.async_set_unique_id(format_remote_id(frame.remote_id))
                self._abort_if_unique_id_configured()
                self._name = user_input[CONF_NAME]
                self._frame = frame
                return await self.async_step_clone_cover()

        return self.async_show_form(
            step_id="clone",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_NAME, default="Remote"
                    ): selector.TextSelector(),
                    **_learned_code_fields(self._codes),
                }
            ),
            errors=errors,
        )

    async def async_step_clone_cover(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Name the curtain the learned button controls."""
        assert self._frame is not None
        if user_input is not None:
            return self.async_create_entry(
                title=self._name or "Remote",
                data={
                    CONF_TRANSMITTER: self._transmitter,
                    CONF_REMOTE_TYPE: REMOTE_TYPE_CLONE,
                    CONF_REMOTE_ID: self._frame.remote_id,
                    CONF_REPEATS: DEFAULT_REPEATS,
                },
                subentries=[
                    ConfigSubentryData(
                        subentry_type=SUBENTRY_COVER,
                        title=user_input[CONF_NAME],
                        unique_id=format_mask(self._frame.channel_mask),
                        data=_cover_data(user_input, self._frame.channel_mask),
                    )
                ],
            )

        return self.async_show_form(
            step_id="clone_cover",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_NAME): selector.TextSelector(),
                    **_cover_settings_schema({}),
                }
            ),
            description_placeholders={
                "remote_id": format_remote_id(self._frame.remote_id),
                "mask": format_mask(self._frame.channel_mask),
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the transmitter or the number of frame repeats."""
        entry = self._get_reconfigure_entry()
        if self._transmitters() is None:
            return self.async_abort(reason="no_transmitters")
        if user_input is not None:
            return self.async_update_reload_and_abort(
                entry,
                data_updates={
                    CONF_TRANSMITTER: user_input[CONF_TRANSMITTER],
                    CONF_REPEATS: int(user_input[CONF_REPEATS]),
                },
            )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_TRANSMITTER, default=entry.data[CONF_TRANSMITTER]
                    ): self._transmitter_selector(),
                    probatio.Required(
                        CONF_REPEATS,
                        default=entry.data.get(CONF_REPEATS, DEFAULT_REPEATS),
                    ): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=MIN_REPEATS,
                            max=MAX_REPEATS,
                            step=1,
                            mode=selector.NumberSelectorMode.BOX,
                        )
                    ),
                }
            ),
        )


class CoverSubentryFlow(ConfigSubentryFlow):
    """Add or change a curtain/motor on a remote."""

    def __init__(self) -> None:
        """Initialize the flow."""
        self._codes: list[LearnedCode] = []

    def _used_masks(self, exclude: str | None = None) -> set[int]:
        entry = self._get_entry()
        return {
            sub.data[CONF_CHANNEL_MASK]
            for sub in entry.subentries.values()
            if sub.subentry_type == SUBENTRY_COVER and sub.subentry_id != exclude
        }

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add a cover."""
        entry = self._get_entry()
        is_virtual = entry.data[CONF_REMOTE_TYPE] == REMOTE_TYPE_VIRTUAL
        if not is_virtual and not self._codes:
            self._codes = await async_get_broadlink_learned_codes(self.hass)
        used = self._used_masks()
        errors: dict[str, str] = {}

        if user_input is not None:
            user_input = {
                **user_input,
                **(user_input.pop(SECTION_ADVANCED, None) or {}),
            }
            mask: int | None = None
            has_code = bool(
                user_input.get(CONF_BROADLINK_CODE)
                or (user_input.get(CONF_LEARNED_CODE) or "").strip()
            )
            # Advanced inputs (mask, learned code) win over the channel list.
            if raw_mask := (user_input.get(CONF_CHANNEL_MASK) or "").strip():
                mask = _parse_hex(raw_mask, 16)
                if not mask:
                    errors[CONF_CHANNEL_MASK] = "invalid_mask"
            elif not has_code and user_input.get(CONF_CHANNEL):
                mask = channel_to_mask(int(user_input[CONF_CHANNEL]))
            else:
                frame, error = _decode_input(user_input, self._codes)
                if frame is None:
                    errors["base"] = error or "invalid_code"
                elif frame.remote_id != entry.data[CONF_REMOTE_ID]:
                    errors["base"] = "wrong_remote"
                else:
                    mask = frame.channel_mask
            if mask is not None and not errors and mask in used:
                errors["base"] = "channel_in_use"
            if mask is not None and not errors:
                return self.async_create_entry(
                    title=user_input[CONF_NAME],
                    data=_cover_data(user_input, mask),
                    unique_id=format_mask(mask),
                )

        fields: dict[Any, Any] = {probatio.Required(CONF_NAME): selector.TextSelector()}
        free = [
            str(n) for n in range(1, MAX_CHANNEL + 1) if channel_to_mask(n) not in used
        ]
        if not free:
            return self.async_abort(reason="no_free_channels")
        channel_selector = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=free, mode=selector.SelectSelectorMode.DROPDOWN
            )
        )
        if is_virtual:
            fields[probatio.Required(CONF_CHANNEL, default=free[0])] = channel_selector
        else:
            # Same remote ID, so a channel number is enough; a learned code
            # or a raw mask is only needed for remotes that map differently.
            fields[probatio.Optional(CONF_CHANNEL, default=free[0])] = channel_selector
        fields.update(_cover_settings_schema(user_input or {}))
        if not is_virtual:
            advanced = {
                **_learned_code_fields(self._codes),
                probatio.Optional(CONF_CHANNEL_MASK): selector.TextSelector(),
            }
            fields[probatio.Required(SECTION_ADVANCED)] = section(
                probatio.Schema(advanced), {"collapsed": True}
            )

        return self.async_show_form(
            step_id="user_virtual" if is_virtual else "user_clone",
            data_schema=probatio.Schema(fields),
            errors=errors,
            description_placeholders={
                "remote_id": format_remote_id(entry.data[CONF_REMOTE_ID]),
            },
            last_step=True,
        )

    async def async_step_user_virtual(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Handle the virtual-remote form."""
        return await self.async_step_user(user_input)

    async def async_step_user_clone(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Handle the cloned-remote form."""
        return await self.async_step_user(user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change a cover's name and settings (the address stays)."""
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            return self.async_update_and_abort(
                self._get_entry(),
                subentry,
                title=user_input[CONF_NAME],
                data=_cover_data(user_input, subentry.data[CONF_CHANNEL_MASK]),
            )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_NAME, default=subentry.title
                    ): selector.TextSelector(),
                    **_cover_settings_schema(dict(subentry.data)),
                }
            ),
            description_placeholders={
                "mask": format_mask(subentry.data[CONF_CHANNEL_MASK]),
            },
        )
