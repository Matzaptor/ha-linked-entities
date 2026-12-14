"""Switch to pause and resume a link."""

from typing import Any, override

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_OFF, EntityCategory
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import LinkedEntitiesConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: LinkedEntitiesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switch of a link."""
    async_add_entities([LinkSwitch(config_entry)])


class LinkSwitch(SwitchEntity, RestoreEntity):
    """The link is active while this switch is on."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_is_on = True
    _attr_should_poll = False
    _attr_translation_key = "link"

    def __init__(self, config_entry: LinkedEntitiesConfigEntry) -> None:
        """Initialize the switch."""
        self._attr_name = config_entry.title
        self._attr_unique_id = config_entry.entry_id
        self._data = config_entry.runtime_data

    @override
    async def async_added_to_hass(self) -> None:
        """Restore the last state."""
        await super().async_added_to_hass()
        if last_state := await self.async_get_last_state():
            self._attr_is_on = last_state.state != STATE_OFF
        self._data.enabled = self._attr_is_on

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Resume the link and align the members with the reference."""
        was_paused = not self._attr_is_on
        self._async_set_enabled(True)
        if was_paused and self._data.reference:
            self._data.sync.async_align(
                self._data.reference, self._context or Context()
            )

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Pause the link."""
        self._async_set_enabled(False)

    @callback
    def _async_set_enabled(self, enabled: bool) -> None:
        self._attr_is_on = self._data.enabled = enabled
        self.async_write_ha_state()
