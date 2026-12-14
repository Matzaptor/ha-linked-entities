"""Tests for the switch that pauses a link."""

import pytest

from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, ServiceCall, State
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, mock_restore_cache

from .conftest import (
    FAN,
    LIGHT,
    LINK,
    MEMBERS,
    SOURCE,
    async_report,
    async_setup_link,
    record_service_calls,
    summary,
)


async def test_entity(
    hass: HomeAssistant, entity_registry: er.EntityRegistry, link: MockConfigEntry
) -> None:
    """Each link has one configuration switch, on by default."""
    state = hass.states.get(LINK)
    assert state
    assert state.state == "on"
    assert state.name == "Hallway"

    entry = entity_registry.async_get(LINK)
    assert entry
    assert entry.unique_id == link.entry_id
    assert entry.entity_category is EntityCategory.CONFIG


async def test_pause_and_resume(hass: HomeAssistant, link: MockConfigEntry) -> None:
    """A paused link ignores changes and does not reconcile when resumed."""
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": LINK}, blocking=True
    )
    assert hass.states.get(LINK).state == "off"  # type: ignore[union-attr]

    await async_report(hass, SOURCE, "on")
    assert hass.states.get(LIGHT).state == "off"  # type: ignore[union-attr]

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": LINK}, blocking=True
    )
    assert hass.states.get(LINK).state == "on"  # type: ignore[union-attr]

    calls = record_service_calls(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert calls == []

    await async_report(hass, LIGHT, "on")
    assert summary(calls) == [("fan.turn_on", [FAN])]


@pytest.mark.parametrize(
    ("restored", "expected_calls"),
    [
        pytest.param("off", 0, id="off"),
        pytest.param("on", 2, id="on"),
        pytest.param("unavailable", 2, id="unavailable"),
    ],
)
async def test_restore(hass: HomeAssistant, restored: str, expected_calls: int) -> None:
    """The state of the switch survives a restart."""
    mock_restore_cache(hass, [State(LINK, restored)])
    for entity_id in MEMBERS:
        hass.states.async_set(entity_id, "off")
    await async_setup_link(hass)
    calls: list[ServiceCall] = record_service_calls(hass)

    await async_report(hass, SOURCE, "on")

    assert len(calls) == expected_calls


async def test_disabled_switch(
    hass: HomeAssistant, entity_registry: er.EntityRegistry, link: MockConfigEntry
) -> None:
    """A link whose switch is disabled is always active, also if it was paused."""
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": LINK}, blocking=True
    )
    entity_registry.async_update_entity(LINK, disabled_by=er.RegistryEntryDisabler.USER)
    assert await hass.config_entries.async_reload(link.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(LINK) is None
    calls = record_service_calls(hass)

    await async_report(hass, SOURCE, "on")

    assert summary(calls) == [("light.turn_on", [LIGHT]), ("fan.turn_on", [FAN])]
