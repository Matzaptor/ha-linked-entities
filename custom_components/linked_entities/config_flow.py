"""Config flow for the Linked entities integration."""

from collections.abc import Mapping
from typing import Any, cast, override

import probatio

from homeassistant.const import CONF_ENTITIES, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er, selector
from homeassistant.helpers.schema_config_entry_flow import (
    SchemaCommonFlowHandler,
    SchemaConfigFlowHandler,
    SchemaFlowError,
    SchemaFlowFormStep,
    SchemaOptionsFlowHandler,
    entity_selector_without_own_entities,
)

from .const import DOMAIN, SUPPORTED_DOMAINS

MIN_ENTITIES = 2
ENTITY_SELECTOR_CONFIG = selector.EntitySelectorConfig(
    domain=SUPPORTED_DOMAINS, multiple=True
)


async def _validate_entities(
    handler: SchemaCommonFlowHandler, user_input: dict[str, Any]
) -> dict[str, Any]:
    """Require two or more entities which are not part of another link."""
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

    return user_input


async def _options_schema(handler: SchemaCommonFlowHandler) -> probatio.Schema:
    """Return the options schema, without the switch of the link itself."""
    return probatio.Schema(
        {
            probatio.Required(CONF_ENTITIES): entity_selector_without_own_entities(
                cast(SchemaOptionsFlowHandler, handler.parent_handler),
                ENTITY_SELECTOR_CONFIG,
            )
        }
    )


CONFIG_FLOW = {
    "user": SchemaFlowFormStep(
        probatio.Schema(
            {
                probatio.Required(CONF_NAME): selector.TextSelector(),
                probatio.Required(CONF_ENTITIES): selector.EntitySelector(
                    ENTITY_SELECTOR_CONFIG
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

    @callback
    @override
    def async_config_entry_title(self, options: Mapping[str, Any]) -> str:
        """Return the config entry title."""
        return cast(str, options[CONF_NAME])
