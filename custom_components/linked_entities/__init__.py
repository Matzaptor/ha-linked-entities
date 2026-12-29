"""Keep the on/off state of linked entities in sync."""

from dataclasses import dataclass
from datetime import timedelta
from functools import partial

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ENTITIES, Platform
from homeassistant.core import (
    CoreState,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.helpers.event import (
    async_track_entity_registry_updated_event,
    async_track_state_change_event,
)
from homeassistant.helpers.start import async_at_started

from .const import (
    CONF_INVERTED,
    CONF_PAUSE_SWITCH,
    CONF_REFERENCE_ENTITY,
    CONF_SENSOR_HOLD,
    CONF_SENSORS,
    CONF_TURN_ON,
    DOMAIN,
    MINOR_VERSION,
)
from .issues import async_check_entities, missing_entities_issue_id
from .sync import LinkedEntitiesSync

PLATFORMS = [Platform.SWITCH]


@dataclass
class LinkedEntitiesData:
    """Runtime data of a link."""

    sync: LinkedEntitiesSync
    reference: str | None
    enabled: bool = True


type LinkedEntitiesConfigEntry = ConfigEntry[LinkedEntitiesData]


async def async_migrate_entry(
    hass: HomeAssistant, entry: LinkedEntitiesConfigEntry
) -> None:
    """Keep the pause switch of links made when every link had one."""
    if entry.minor_version < MINOR_VERSION:
        hass.config_entries.async_update_entry(
            entry,
            options={**entry.options, CONF_PAUSE_SWITCH: True},
            minor_version=MINOR_VERSION,
        )


async def async_setup_entry(
    hass: HomeAssistant, entry: LinkedEntitiesConfigEntry
) -> None:
    """Set up a link from a config entry."""
    registry = er.async_get(hass)
    entity_ids = er.async_validate_entity_ids(registry, entry.options[CONF_ENTITIES])
    reference = entry.options.get(CONF_REFERENCE_ENTITY)
    sensor_ids = er.async_validate_entity_ids(
        registry, entry.options.get(CONF_SENSORS, [])
    )
    inverted = er.async_validate_entity_ids(
        registry, entry.options.get(CONF_INVERTED, [])
    )
    sync = LinkedEntitiesSync(
        hass,
        entity_ids,
        is_enabled=lambda: entry.runtime_data.enabled,
        light_turn_on=entry.options.get(CONF_TURN_ON, {}),
        sensor_ids=sensor_ids,
        inverted=set(inverted),
        sensor_hold=timedelta(minutes=entry.options.get(CONF_SENSOR_HOLD, 0)),
    )
    entry.runtime_data = LinkedEntitiesData(
        sync, reference and er.async_validate_entity_id(registry, reference)
    )

    # The switch restores its state before the members are tracked
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(sync.async_start())

    @callback
    def async_check(hass: HomeAssistant) -> None:
        """Look for entities which do not exist."""
        # While Home Assistant starts or stops, entities come and go
        if hass.state is CoreState.running:
            async_check_entities(hass, entry)

    @callback
    def async_state_changed(event: Event[EventStateChangedData]) -> None:
        """Check again when an entity appears or disappears."""
        if event.data["old_state"] is None or event.data["new_state"] is None:
            async_check(hass)

    @callback
    def async_member_updated(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        """Follow a member which gets a new entity id, or is added or removed."""
        if event.data["action"] != "update":
            async_check(hass)
            return
        if "old_entity_id" not in event.data:
            return
        renamed = {event.data["old_entity_id"]: event.data["entity_id"]}
        options = {**entry.options}
        for key in (CONF_ENTITIES, CONF_INVERTED, CONF_SENSORS):
            if key in options:
                options[key] = [renamed.get(item, item) for item in options[key]]
        if reference := options.get(CONF_REFERENCE_ENTITY):
            options[CONF_REFERENCE_ENTITY] = renamed.get(reference, reference)
        hass.config_entries.async_update_entry(entry, options=options)
        hass.config_entries.async_schedule_reload(entry.entry_id)

    entry.async_on_unload(
        async_track_entity_registry_updated_event(
            hass, [*entity_ids, *sensor_ids], async_member_updated
        )
    )
    entry.async_on_unload(
        async_track_state_change_event(
            hass, [*entity_ids, *sensor_ids], async_state_changed
        )
    )
    entry.async_on_unload(async_at_started(hass, async_check))
    entry.async_on_unload(
        partial(ir.async_delete_issue, hass, DOMAIN, missing_entities_issue_id(entry))
    )


async def async_unload_entry(
    hass: HomeAssistant, entry: LinkedEntitiesConfigEntry
) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
