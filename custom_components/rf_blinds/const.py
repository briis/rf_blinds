"""Constants for the RF Blinds integration."""

from typing import Final

from homeassistant.components.cover import CoverDeviceClass

DOMAIN: Final = "rf_blinds"

# Config entry (one per remote)
CONF_TRANSMITTER: Final = "transmitter"
CONF_REMOTE_TYPE: Final = "remote_type"
CONF_REMOTE_ID: Final = "remote_id"
CONF_REPEATS: Final = "repeats"
CONF_LEARNED_CODE: Final = "learned_code"
CONF_BROADLINK_CODE: Final = "broadlink_code"

REMOTE_TYPE_VIRTUAL: Final = "virtual"
REMOTE_TYPE_CLONE: Final = "clone"

# Cover subentry
SUBENTRY_COVER: Final = "cover"
CONF_CHANNEL: Final = "channel"
CONF_CHANNEL_MASK: Final = "channel_mask"
CONF_DEVICE_CLASS: Final = "device_class"
CONF_OPEN_TIME: Final = "open_time"
CONF_CLOSE_TIME: Final = "close_time"
CONF_INVERT: Final = "invert"
SECTION_ADVANCED: Final = "advanced"

DEVICE_CLASSES: Final = [
    CoverDeviceClass.SHADE,
    CoverDeviceClass.CURTAIN,
    CoverDeviceClass.BLIND,
    CoverDeviceClass.SHUTTER,
    CoverDeviceClass.AWNING,
]
DEFAULT_DEVICE_CLASS: Final = CoverDeviceClass.SHADE
MAX_TRAVEL_TIME: Final = 300

DEFAULT_REPEATS: Final = 9
MIN_REPEATS: Final = 1
MAX_REPEATS: Final = 20

# Commands to the same transmitter are spaced out so frames don't overlap.
COMMAND_GAP: Final = 0.3
