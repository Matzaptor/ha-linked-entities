"""Repair issues of a link."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ENTITIES
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er, issue_registry as ir

from .const import CONF_SENSORS, DOMAIN


def missing_entities_issue_id(entry: ConfigEntry) -> str:
    """Return the id of the issue about the entities a link cannot find."""
    return f"missing_entities_{entry.entry_id}"


@callback
def async_check_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Raise an issue while a member or sensor of a link does not exist.

    A disabled or unavailable entity exists: it is in the registry or has a state.
    """
    registry = er.async_get(hass)
    missing = []
    for item in (*entry.options[CONF_ENTITIES], *entry.options.get(CONF_SENSORS, [])):
        entity_id = er.async_resolve_entity_id(registry, item) or item
        if registry.async_get(entity_id) is None and hass.states.get(entity_id) is None:
            missing.append(entity_id)

    if not missing:
        ir.async_delete_issue(hass, DOMAIN, missing_entities_issue_id(entry))
        return

    ir.async_create_issue(
        hass,
        DOMAIN,
        missing_entities_issue_id(entry),
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="missing_entities",
        translation_placeholders={
            "name": entry.title,
            "entities": ", ".join(f"`{entity_id}`" for entity_id in missing),
        },
    )
