"""Keep the on/off state of linked entities in sync."""

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ENTITIES, Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_entity_registry_updated_event

from .sync import LinkedEntitiesSync

PLATFORMS = [Platform.SWITCH]


@dataclass
class LinkedEntitiesData:
    """Runtime data of a link."""

    enabled: bool = True


type LinkedEntitiesConfigEntry = ConfigEntry[LinkedEntitiesData]


async def async_setup_entry(
    hass: HomeAssistant, entry: LinkedEntitiesConfigEntry
) -> None:
    """Set up a link from a config entry."""
    entity_ids = er.async_validate_entity_ids(
        er.async_get(hass), entry.options[CONF_ENTITIES]
    )
    entry.runtime_data = data = LinkedEntitiesData()

    # The switch restores its state before the members are tracked
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    sync = LinkedEntitiesSync(hass, entity_ids, lambda: data.enabled)
    entry.async_on_unload(sync.async_start())

    @callback
    def async_member_updated(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        """Follow a member which gets a new entity id."""
        if event.data["action"] != "update" or "old_entity_id" not in event.data:
            return
        old_entity_id = event.data["old_entity_id"]
        new_entity_id = event.data["entity_id"]
        hass.config_entries.async_update_entry(
            entry,
            options={
                **entry.options,
                CONF_ENTITIES: [
                    new_entity_id if member == old_entity_id else member
                    for member in entry.options[CONF_ENTITIES]
                ],
            },
        )
        hass.config_entries.async_schedule_reload(entry.entry_id)

    entry.async_on_unload(
        async_track_entity_registry_updated_event(
            hass, entity_ids, async_member_updated
        )
    )


async def async_unload_entry(
    hass: HomeAssistant, entry: LinkedEntitiesConfigEntry
) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
