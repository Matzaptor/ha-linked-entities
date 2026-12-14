"""Tests for the settings used when a link turns a light on."""

from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import setup_test_component_platform

from .conftest import (
    FAN,
    LIGHT,
    MEMBERS,
    SOURCE,
    async_report,
    async_setup_link,
    record_service_calls,
)

TURN_ON = {"brightness_pct": 50, "color_temp_kelvin": 6500}


class MockLight(LightEntity):
    """A dimmable light which remembers how it was turned on."""

    _attr_color_mode = ColorMode.COLOR_TEMP
    _attr_min_color_temp_kelvin = 2000
    _attr_max_color_temp_kelvin = 6500
    _attr_is_on = False
    _attr_name = "Ceiling"
    _attr_should_poll = False

    turned_on_with: dict[str, Any] | None = None

    def __init__(self) -> None:
        """Initialize the light."""
        self._attr_supported_color_modes = {ColorMode.COLOR_TEMP}

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on."""
        self.turned_on_with = kwargs
        self._attr_is_on = True
        self.async_write_ha_state()


async def test_light_receives_settings(hass: HomeAssistant) -> None:
    """The settings are accepted by the light action."""
    light = MockLight()
    setup_test_component_platform(hass, "light", [light])
    assert await async_setup_component(hass, "light", {"light": {"platform": "test"}})
    await hass.async_block_till_done()
    hass.states.async_set(SOURCE, "off")
    await async_setup_link(hass, [SOURCE, LIGHT], turn_on=TURN_ON)

    await async_report(hass, SOURCE, "on")

    assert light.turned_on_with == {"brightness": 128, "color_temp_kelvin": 6500}
    assert hass.states.get(LIGHT).state == "on"  # type: ignore[union-attr]


async def test_only_lights_being_turned_on(hass: HomeAssistant) -> None:
    """Other domains and turning off get no settings."""
    for entity_id in MEMBERS:
        hass.states.async_set(entity_id, "off")
    await async_setup_link(hass, turn_on=TURN_ON)
    calls = record_service_calls(hass)

    await async_report(hass, SOURCE, "on")
    await async_report(hass, LIGHT, "on")
    await async_report(hass, FAN, "on")
    await async_report(hass, SOURCE, "off")

    assert [(f"{call.domain}.{call.service}", dict(call.data)) for call in calls] == [
        ("light.turn_on", {"entity_id": [LIGHT], **TURN_ON}),
        ("fan.turn_on", {"entity_id": [FAN]}),
        ("light.turn_off", {"entity_id": [LIGHT]}),
        ("fan.turn_off", {"entity_id": [FAN]}),
    ]
