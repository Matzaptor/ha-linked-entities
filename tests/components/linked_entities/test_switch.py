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


# The actions of the switch domain are left alone: the link switch needs them
TOGGLE = "input_boolean.wall"
ALIGN_MEMBERS = [TOGGLE, LIGHT, FAN]
ALIGN_DOMAINS = ("fan", "input_boolean", "light")


async def async_setup_aligned_link(
    hass: HomeAssistant, states: tuple[str, str, str]
) -> list[ServiceCall]:
    """Set up a link with the light as reference and record its calls."""
    for entity_id, state in zip(ALIGN_MEMBERS, states, strict=True):
        hass.states.async_set(entity_id, state)
    calls = record_service_calls(hass, ALIGN_DOMAINS)
    await async_setup_link(hass, ALIGN_MEMBERS, reference_entity=LIGHT)
    return calls


async def async_toggle_link(hass: HomeAssistant, *services: str) -> None:
    """Call actions on the switch of the link and wait for the reaction."""
    for service in services:
        await hass.services.async_call(
            "switch", service, {"entity_id": LINK}, blocking=True
        )
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.parametrize(
    ("states", "expected"),
    [
        pytest.param(
            ("off", "on", "off"),
            [("input_boolean.turn_on", [TOGGLE]), ("fan.turn_on", [FAN])],
            id="on",
        ),
        pytest.param(
            ("on", "off", "off"), [("input_boolean.turn_off", [TOGGLE])], id="off"
        ),
        pytest.param(("on", "unavailable", "off"), [], id="unavailable"),
        pytest.param(("on", "unknown", "off"), [], id="unknown"),
    ],
)
async def test_resume_aligns_with_reference(
    hass: HomeAssistant,
    states: tuple[str, str, str],
    expected: list[tuple[str, list[str]]],
) -> None:
    """A resumed link copies the state of the reference, if it has one."""
    calls = await async_setup_aligned_link(hass, states)

    await async_toggle_link(hass, "turn_off", "turn_on")

    assert summary(calls) == expected


@pytest.mark.parametrize("restored", ["on", "off", "unavailable"])
async def test_no_align_on_start(hass: HomeAssistant, restored: str) -> None:
    """Restoring the switch is not resuming the link."""
    mock_restore_cache(hass, [State(LINK, restored)])

    calls = await async_setup_aligned_link(hass, ("off", "on", "off"))
    await hass.async_block_till_done(wait_background_tasks=True)

    assert calls == []


async def test_no_align_without_a_pause(hass: HomeAssistant) -> None:
    """Turning on a link which is already active aligns nothing."""
    calls = await async_setup_aligned_link(hass, ("off", "on", "off"))

    await async_toggle_link(hass, "turn_on")

    assert calls == []


async def test_align_expects_a_pending_state(hass: HomeAssistant) -> None:
    """A reference yet to report a command counts with the commanded state."""
    calls = await async_setup_aligned_link(hass, ("off", "off", "off"))
    await async_report(hass, TOGGLE, "on")
    calls.clear()
    await async_toggle_link(hass, "turn_off")
    await async_report(hass, TOGGLE, "off")

    await async_toggle_link(hass, "turn_on")

    assert summary(calls) == [("input_boolean.turn_on", [TOGGLE])]
