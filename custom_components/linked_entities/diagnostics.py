"""Diagnostics of a link."""

from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_ENTITIES
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import LinkedEntitiesConfigEntry
from .const import CONF_SENSORS


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, config_entry: LinkedEntitiesConfigEntry
) -> dict[str, Any]:
    """Return the settings of a link, its entities and what it is waiting for."""
    registry = er.async_get(hass)
    options = config_entry.options
    entities: dict[str, dict[str, Any]] = {}
    for item in (*options[CONF_ENTITIES], *options.get(CONF_SENSORS, [])):
        entity_id = er.async_resolve_entity_id(registry, item) or item
        state = hass.states.get(entity_id)
        entry = registry.async_get(entity_id)
        entities[entity_id] = {
            "state": state and state.state,
            "last_changed": state and state.last_changed,
            "platform": entry and entry.platform,
            "disabled_by": entry and entry.disabled_by,
        }

    link = None
    if config_entry.state is ConfigEntryState.LOADED:
        data = config_entry.runtime_data
        link = {"paused": not data.enabled, **data.sync.async_diagnostics()}

    return {
        "config_entry": config_entry.as_dict(),
        "entities": entities,
        "link": link,
    }
