"""Constants for the Linked entities integration."""

from datetime import timedelta
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "linked_entities"

# Links of minor version 1 all had a pause switch
MINOR_VERSION: Final = 2

CONF_INVERTED: Final = "inverted"
CONF_PAUSE_SWITCH: Final = "pause_switch"
CONF_REFERENCE_ENTITY: Final = "reference_entity"
CONF_SENSOR_HOLD: Final = "sensor_hold"
CONF_SENSORS: Final = "sensors"
CONF_TURN_ON: Final = "turn_on"

# How long a member has to report the state it was asked for
PENDING_TIMEOUT: Final = timedelta(seconds=10)

SUPPORTED_DOMAINS: Final = [
    Platform.FAN,
    "input_boolean",
    Platform.LIGHT,
    Platform.SWITCH,
]
