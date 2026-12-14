"""Config flow for the Linked entities integration."""

from collections.abc import Mapping
from typing import Any, cast, override

import probatio

from homeassistant.components.light import (
    ATTR_BRIGHTNESS_PCT,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
)
from homeassistant.const import (
    CONF_ENTITIES,
    CONF_NAME,
    PERCENTAGE,
    Platform,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import entity_registry as er, selector
from homeassistant.helpers.schema_config_entry_flow import (
    SchemaCommonFlowHandler,
    SchemaConfigFlowHandler,
    SchemaFlowError,
    SchemaFlowFormStep,
    SchemaOptionsFlowHandler,
    entity_selector_without_own_entities,
)

from .const import (
    CONF_INVERTED,
    CONF_PAUSE_SWITCH,
    CONF_REFERENCE_ENTITY,
    CONF_SENSOR_HOLD,
    CONF_SENSORS,
    CONF_TURN_ON,
    DOMAIN,
    MINOR_VERSION as CURRENT_MINOR_VERSION,
    SUPPORTED_DOMAINS,
)

CONF_SET_COLOR = "set_color"
MIN_ENTITIES = 2
ENTITY_SELECTOR_CONFIG = selector.EntitySelectorConfig(
    domain=SUPPORTED_DOMAINS, multiple=True
)
REFERENCE_SELECTOR_CONFIG = selector.EntitySelectorConfig(domain=SUPPORTED_DOMAINS)


def _number_box(minimum: int, maximum: int, unit: str) -> selector.NumberSelector:
    """Return a number field which can be left or made empty."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement=unit,
        )
    )


SENSOR_SELECTOR = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=Platform.BINARY_SENSOR, multiple=True)
)

# A color picker cannot be emptied, so a toggle tells if the color is used
TURN_ON_SCHEMA = probatio.Schema(
    {
        probatio.Optional(ATTR_BRIGHTNESS_PCT): _number_box(1, 100, PERCENTAGE),
        probatio.Optional(ATTR_COLOR_TEMP_KELVIN): _number_box(
            1000, 12000, UnitOfTemperature.KELVIN
        ),
        probatio.Optional(CONF_SET_COLOR): selector.BooleanSelector(),
        probatio.Optional(ATTR_RGB_COLOR): selector.ColorRGBSelector(),
    }
)


def _link_schema(
    entities: selector.EntitySelector,
    reference: selector.EntitySelector,
    *,
    pause_switch: bool = False,
) -> dict[probatio.Marker, Any]:
    """Return the fields shared by the config and options flows."""
    return {
        probatio.Required(CONF_ENTITIES): entities,
        probatio.Optional(
            CONF_PAUSE_SWITCH, default=pause_switch
        ): selector.BooleanSelector(),
        probatio.Optional(CONF_REFERENCE_ENTITY): reference,
        probatio.Optional(CONF_INVERTED): entities,
        probatio.Optional(CONF_SENSORS): SENSOR_SELECTOR,
        probatio.Optional(CONF_SENSOR_HOLD): _number_box(1, 1440, UnitOfTime.MINUTES),
        probatio.Optional(CONF_TURN_ON): section(TURN_ON_SCHEMA, {"collapsed": True}),
    }


def _clean_turn_on(turn_on: dict[str, Any]) -> dict[str, Any]:
    """Return the turn-on settings in the form of the light action."""
    set_color = turn_on.get(CONF_SET_COLOR, False)
    if set_color and ATTR_COLOR_TEMP_KELVIN in turn_on:
        raise SchemaFlowError("color_conflict")
    if set_color and ATTR_RGB_COLOR not in turn_on:
        raise SchemaFlowError("color_missing")

    cleaned: dict[str, Any] = {
        key: int(turn_on[key])
        for key in (ATTR_BRIGHTNESS_PCT, ATTR_COLOR_TEMP_KELVIN)
        if key in turn_on
    }
    if set_color:
        cleaned[CONF_SET_COLOR] = True
        cleaned[ATTR_RGB_COLOR] = turn_on[ATTR_RGB_COLOR]
    return cleaned


async def _validate_entities(
    handler: SchemaCommonFlowHandler, user_input: dict[str, Any]
) -> dict[str, Any]:
    """Check the settings of a link and drop the empty ones."""
    flow = handler.parent_handler
    registry = er.async_get(flow.hass)

    def resolve(entity_ids: list[str]) -> set[str]:
        return {
            er.async_resolve_entity_id(registry, entity_id) or entity_id
            for entity_id in entity_ids
        }

    entities = resolve(user_input[CONF_ENTITIES])
    if len(entities) < MIN_ENTITIES:
        raise SchemaFlowError("min_entities")

    own_entry_id = (
        flow.config_entry.entry_id
        if isinstance(flow, SchemaOptionsFlowHandler)
        else None
    )
    for entry in flow.hass.config_entries.async_entries(DOMAIN):
        if entry.entry_id == own_entry_id:
            continue
        if entities & resolve(entry.options[CONF_ENTITIES]):
            raise SchemaFlowError("already_linked")

    reference = user_input.get(CONF_REFERENCE_ENTITY)
    if reference and not resolve([reference]) <= entities:
        raise SchemaFlowError("reference_not_member")

    inverted = resolve(user_input.get(CONF_INVERTED, []))
    if not inverted <= entities:
        raise SchemaFlowError("inverted_not_member")
    if reference and resolve([reference]) <= inverted:
        raise SchemaFlowError("reference_inverted")

    cleaned = {**user_input}
    if not inverted:
        cleaned.pop(CONF_INVERTED, None)
    if not cleaned.get(CONF_SENSORS):
        cleaned.pop(CONF_SENSORS, None)
    if CONF_SENSOR_HOLD in cleaned:
        if CONF_SENSORS not in cleaned:
            raise SchemaFlowError("hold_without_sensors")
        cleaned[CONF_SENSOR_HOLD] = int(cleaned[CONF_SENSOR_HOLD])
    if turn_on := _clean_turn_on(cleaned.pop(CONF_TURN_ON, {})):
        cleaned[CONF_TURN_ON] = turn_on
    return cleaned


async def _options_schema(handler: SchemaCommonFlowHandler) -> probatio.Schema:
    """Return the options schema, without the switch of the link itself."""
    options_flow = cast(SchemaOptionsFlowHandler, handler.parent_handler)
    return probatio.Schema(
        _link_schema(
            entity_selector_without_own_entities(options_flow, ENTITY_SELECTOR_CONFIG),
            entity_selector_without_own_entities(
                options_flow, REFERENCE_SELECTOR_CONFIG
            ),
            pause_switch=handler.options[CONF_PAUSE_SWITCH],
        )
    )


CONFIG_FLOW = {
    "user": SchemaFlowFormStep(
        probatio.Schema(
            {
                probatio.Required(CONF_NAME): selector.TextSelector(),
                **_link_schema(
                    selector.EntitySelector(ENTITY_SELECTOR_CONFIG),
                    selector.EntitySelector(REFERENCE_SELECTOR_CONFIG),
                ),
            }
        ),
        validate_user_input=_validate_entities,
    )
}

OPTIONS_FLOW = {
    "init": SchemaFlowFormStep(_options_schema, validate_user_input=_validate_entities)
}


class LinkedEntitiesConfigFlowHandler(SchemaConfigFlowHandler, domain=DOMAIN):
    """Handle a config or options flow for Linked entities."""

    config_flow = CONFIG_FLOW
    options_flow = OPTIONS_FLOW
    options_flow_reloads = True

    VERSION = 1
    MINOR_VERSION = CURRENT_MINOR_VERSION

    @callback
    @override
    def async_config_entry_title(self, options: Mapping[str, Any]) -> str:
        """Return the config entry title."""
        return cast(str, options[CONF_NAME])
