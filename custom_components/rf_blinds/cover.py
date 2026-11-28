"""Cover platform for A-OK RF motors.

RF is one-way, so the state is assumed. When open/close travel times are
configured, the position is estimated from how long the motor has run.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, override

from homeassistant.components.cover import (
    ATTR_CURRENT_POSITION,
    ATTR_POSITION,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
    CoverState,
)
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CLOSE_TIME,
    CONF_DEVICE_CLASS,
    CONF_INVERT,
    CONF_OPEN_TIME,
    DEFAULT_DEVICE_CLASS,
    DOMAIN,
    SUBENTRY_COVER,
)
from .entity import AOKEntity
from .protocol import AOKButton

PARALLEL_UPDATES = 1

_TICK = timedelta(seconds=1)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one cover per cover subentry."""
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_COVER:
            continue
        async_add_entities(
            [AOKCover(entry, subentry)], config_subentry_id=subentry.subentry_id
        )


class AOKCover(AOKEntity, CoverEntity, RestoreEntity):
    """An A-OK motor driven over RF."""

    _attr_name = None

    def __init__(self, entry: ConfigEntry, subentry: ConfigSubentry) -> None:
        """Initialize the cover."""
        super().__init__(entry, subentry)
        data = subentry.data
        self._attr_unique_id = f"{entry.entry_id}_{subentry.subentry_id}"
        self._attr_device_class = CoverDeviceClass(
            data.get(CONF_DEVICE_CLASS, DEFAULT_DEVICE_CLASS)
        )
        self._invert: bool = data.get(CONF_INVERT, False)
        self._open_time: float = float(data.get(CONF_OPEN_TIME, 0))
        self._close_time: float = float(data.get(CONF_CLOSE_TIME, 0))
        self._has_position = self._open_time > 0 and self._close_time > 0

        features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE
        features |= CoverEntityFeature.STOP
        if self._has_position:
            features |= CoverEntityFeature.SET_POSITION
        self._attr_supported_features = features

        # Position tracking (0 = closed, 100 = open)
        self._position: float | None = None
        self._closed: bool | None = None  # used without travel times
        self._direction = 0  # 1 opening, -1 closing
        self._move_start = 0.0
        self._move_start_pos = 0.0
        self._move_target = 0.0
        self._unsub_tick: CALLBACK_TYPE | None = None
        self._unsub_done: CALLBACK_TYPE | None = None

    # -- state ------------------------------------------------------------

    @override
    async def async_added_to_hass(self) -> None:
        """Restore the last known position."""
        await super().async_added_to_hass()
        self.async_on_remove(self._async_cancel_timers)
        if (last := await self.async_get_last_state()) is None:
            return
        if self._has_position:
            if (pos := last.attributes.get(ATTR_CURRENT_POSITION)) is not None:
                self._position = float(pos)
            elif last.state == CoverState.CLOSED:
                self._position = 0.0
            elif last.state == CoverState.OPEN:
                self._position = 100.0
        elif last.state in (CoverState.OPEN, CoverState.CLOSED):
            self._closed = last.state == CoverState.CLOSED

    def _estimated_position(self) -> float | None:
        """Return the position, accounting for an ongoing move."""
        if not self._direction:
            return self._position
        travel = self._open_time if self._direction > 0 else self._close_time
        elapsed = dt_util.utcnow().timestamp() - self._move_start
        pos = self._move_start_pos + self._direction * elapsed / travel * 100
        if self._direction > 0:
            return min(pos, self._move_target)
        return max(pos, self._move_target)

    @property
    @override
    def current_cover_position(self) -> int | None:
        """Return the estimated position."""
        if not self._has_position:
            return None
        pos = self._estimated_position()
        return None if pos is None else round(pos)

    @property
    @override
    def is_closed(self) -> bool | None:
        """Return whether the cover is closed."""
        if not self._has_position:
            return self._closed
        pos = self._estimated_position()
        return None if pos is None else round(pos) <= 0

    @property
    @override
    def is_opening(self) -> bool:
        """Return whether the cover is opening."""
        return self._direction > 0

    @property
    @override
    def is_closing(self) -> bool:
        """Return whether the cover is closing."""
        return self._direction < 0

    # -- commands ---------------------------------------------------------

    def _up(self) -> AOKButton:
        return AOKButton.DOWN if self._invert else AOKButton.UP

    def _down(self) -> AOKButton:
        return AOKButton.UP if self._invert else AOKButton.DOWN

    @override
    async def async_open_cover(self, **kwargs: Any) -> None:
        """Open the cover."""
        if not self._has_position:
            await self._async_send_button(self._up())
            self._closed = False
            self.async_write_ha_state()
            return
        await self._async_move_to(100.0)

    @override
    async def async_close_cover(self, **kwargs: Any) -> None:
        """Close the cover."""
        if not self._has_position:
            await self._async_send_button(self._down())
            self._closed = True
            self.async_write_ha_state()
            return
        await self._async_move_to(0.0)

    @override
    async def async_stop_cover(self, **kwargs: Any) -> None:
        """Stop the cover."""
        self._freeze()
        await self._async_send_button(AOKButton.STOP)
        if not self._has_position and self._closed:
            # Stopped somewhere on the way down: it is not fully closed.
            self._closed = False
        self.async_write_ha_state()

    @override
    async def async_set_cover_position(self, **kwargs: Any) -> None:
        """Move the cover to a position."""
        target = float(kwargs[ATTR_POSITION])
        if 0 < target < 100 and self._estimated_position() is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="position_unknown",
            )
        await self._async_move_to(target)

    async def _async_move_to(self, target: float) -> None:
        """Start a timed move towards ``target``."""
        current = self._freeze()
        if current is None:
            # Unknown start: time the move from the far end so it completes.
            current = 0.0 if target >= 50 else 100.0
        if round(current) == round(target) and target not in (0.0, 100.0):
            self.async_write_ha_state()
            return

        direction = 1 if target > current else -1
        if round(current) == round(target):
            # Re-sending open at 100 / close at 0: resync, no travel to time.
            direction = 1 if target == 100.0 else -1
        travel = self._open_time if direction > 0 else self._close_time
        duration = abs(target - current) / 100 * travel

        self._direction = direction
        self._move_start = dt_util.utcnow().timestamp()
        self._move_start_pos = current
        self._move_target = target
        self._unsub_tick = async_track_time_interval(self.hass, self._tick, _TICK)
        self._unsub_done = async_call_later(self.hass, duration, self._move_done)
        self.async_write_ha_state()
        try:
            await self._async_send_button(self._up() if direction > 0 else self._down())
        except Exception:
            self._freeze()
            self._position = current
            self.async_write_ha_state()
            raise

    @callback
    def _tick(self, _now: datetime) -> None:
        """Update the estimated position while moving."""
        self.async_write_ha_state()

    @callback
    def _move_done(self, _now: datetime) -> None:
        """Finish a timed move."""
        self._unsub_done = None
        target = self._move_target
        self._freeze()
        self._position = target
        self.async_write_ha_state()
        if 0 < target < 100:
            # Intermediate position: the motor would keep going, so stop it.
            self.hass.async_create_task(
                self._async_send_button(AOKButton.STOP), eager_start=True
            )

    def _freeze(self) -> float | None:
        """End any move, keep the estimated position and return it."""
        pos = self._estimated_position()
        self._async_cancel_timers()
        self._direction = 0
        if pos is not None:
            self._position = max(0.0, min(100.0, pos))
        return self._position

    @callback
    def _async_cancel_timers(self) -> None:
        """Cancel the movement timers."""
        if self._unsub_tick:
            self._unsub_tick()
            self._unsub_tick = None
        if self._unsub_done:
            self._unsub_done()
            self._unsub_done = None
