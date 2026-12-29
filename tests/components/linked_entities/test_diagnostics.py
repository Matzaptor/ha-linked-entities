"""Tests for the diagnostics of a link."""

from typing import Any, cast

import pytest

from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.typing import ClientSessionGenerator

from .conftest import (
    LIGHT,
    LINK,
    SOURCE,
    async_report,
    async_setup_link,
    record_service_calls,
)

MOTION = "binary_sensor.motion"
NOW = "2026-01-01T00:00:00+00:00"


def _entity(state: str | None, platform: str | None = None) -> dict[str, Any]:
    return {
        "state": state,
        "last_changed": NOW if state else None,
        "platform": platform,
        "disabled_by": None,
    }


@pytest.mark.freeze_time(NOW)
async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    entity_registry: er.EntityRegistry,
) -> None:
    """The settings, the entities and what the link waits for are included."""
    light = entity_registry.async_get_or_create(
        "light", "test", "ceiling", object_id_base="ceiling"
    )
    assert light.entity_id == LIGHT
    for entity_id in (SOURCE, LIGHT, MOTION):
        hass.states.async_set(entity_id, "off")
    link = await async_setup_link(
        hass, [SOURCE, light.id], sensors=[MOTION], sensor_hold=5
    )
    record_service_calls(hass, ("light", "switch"))
    await async_report(hass, SOURCE, "on")

    result = await get_diagnostics_for_config_entry(hass, hass_client, link)

    entry = cast(dict[str, Any], result["config_entry"])
    assert entry["options"] == dict(link.options)
    assert result["entities"] == {
        SOURCE: _entity("on"),
        LIGHT: _entity("off", "test"),
        MOTION: _entity("off"),
    }
    assert result["link"] == {
        "paused": False,
        "pending_commands": {
            LIGHT: [{"state": "on", "expires": "2026-01-01T00:00:10+00:00"}]
        },
        "sensor_hold_running": True,
    }


@pytest.mark.freeze_time(NOW)
async def test_paused_link_with_missing_entity(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    """A missing entity is listed without a state."""
    hass.states.async_set(SOURCE, "off")
    link = await async_setup_link(hass, [SOURCE, LIGHT], pause_switch=True)
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": LINK}, blocking=True
    )

    result = await get_diagnostics_for_config_entry(hass, hass_client, link)

    assert result["entities"] == {SOURCE: _entity("off"), LIGHT: _entity(None)}
    assert result["link"] == {
        "paused": True,
        "pending_commands": {},
        "sensor_hold_running": False,
    }


async def test_disabled_link(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    link: MockConfigEntry,
) -> None:
    """A link which is not running still has diagnostics."""
    await hass.config_entries.async_set_disabled_by(
        link.entry_id, ConfigEntryDisabler.USER
    )

    result = await get_diagnostics_for_config_entry(hass, hass_client, link)

    assert result["link"] is None
    entry = cast(dict[str, Any], result["config_entry"])
    assert entry["disabled_by"] == "user"
