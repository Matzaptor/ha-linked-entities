"""Tests for sensors turning the members on and off."""

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from .conftest import (
    LIGHT,
    LINK,
    SOURCE,
    async_report,
    async_setup_link,
    record_service_calls,
    summary,
)

MOTION = "binary_sensor.motion"
OTHER = "binary_sensor.other_motion"
MEMBERS = [SOURCE, LIGHT]
ON = [("switch.turn_on", [SOURCE]), ("light.turn_on", [LIGHT])]
OFF = [("switch.turn_off", [SOURCE]), ("light.turn_off", [LIGHT])]
HOLD = timedelta(minutes=5)


async def async_setup_motion_link(
    hass: HomeAssistant, **options: Any
) -> tuple[MockConfigEntry, list[ServiceCall]]:
    """Set up a link with two sensors, everything off, and record its calls."""
    for entity_id in (*MEMBERS, MOTION, OTHER):
        hass.states.async_set(entity_id, "off")
    link = await async_setup_link(hass, MEMBERS, sensors=[MOTION, OTHER], **options)
    return link, record_service_calls(hass, ("light", "switch"))


async def async_confirm(hass: HomeAssistant, state: str) -> None:
    """Report the commanded state for all the members."""
    for entity_id in MEMBERS:
        await async_report(hass, entity_id, state)


async def async_pass(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, delta: timedelta
) -> None:
    """Let time go by."""
    freezer.tick(delta)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_any_on_all_off(hass: HomeAssistant) -> None:
    """One sensor turns the members on, the last one off."""
    _, calls = await async_setup_motion_link(hass)

    await async_report(hass, MOTION, "on")
    assert summary(calls) == ON
    await async_confirm(hass, "on")
    calls.clear()

    await async_report(hass, OTHER, "on")
    await async_report(hass, MOTION, "off")
    assert calls == []

    await async_report(hass, OTHER, "off")
    assert summary(calls) == OFF


@pytest.mark.parametrize("state", ["unavailable", "unknown"])
async def test_unavailable_sensor(hass: HomeAssistant, state: str) -> None:
    """A sensor without a state changes nothing."""
    _, calls = await async_setup_motion_link(hass)
    await async_report(hass, MOTION, "on")
    calls.clear()

    await async_report(hass, MOTION, state)
    await async_report(hass, MOTION, "off")

    assert calls == []


async def test_without_hold_sensors_rule(hass: HomeAssistant) -> None:
    """A manual change does not keep the sensors out."""
    _, calls = await async_setup_motion_link(hass)
    await async_report(hass, SOURCE, "on")
    await async_report(hass, LIGHT, "on")
    calls.clear()

    await async_report(hass, MOTION, "on")
    await async_report(hass, MOTION, "off")

    assert summary(calls) == OFF


async def test_hold(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """After a manual change sensors wait, and then take over again."""
    _, calls = await async_setup_motion_link(hass, sensor_hold=5)
    await async_report(hass, SOURCE, "on")
    await async_report(hass, LIGHT, "on")
    calls.clear()

    await async_pass(hass, freezer, timedelta(minutes=4))
    await async_report(hass, MOTION, "on")
    await async_report(hass, MOTION, "off")
    # The activity started the count again
    await async_pass(hass, freezer, timedelta(minutes=4))
    assert calls == []

    await async_pass(hass, freezer, timedelta(minutes=2))
    assert summary(calls) == OFF


async def test_hold_ends_with_motion(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """A sensor which is on when the hold ends turns the members on."""
    _, calls = await async_setup_motion_link(hass, sensor_hold=5)
    hass.states.async_set(SOURCE, "on")
    await hass.async_block_till_done()
    await async_report(hass, LIGHT, "on")
    await async_report(hass, SOURCE, "off")
    await async_report(hass, LIGHT, "off")
    await async_report(hass, MOTION, "on")
    calls.clear()

    await async_pass(hass, freezer, HOLD)

    assert summary(calls) == ON


async def test_hold_ends_without_sensor_states(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Nothing happens if no sensor has a state when the hold ends."""
    _, calls = await async_setup_motion_link(hass, sensor_hold=5)
    await async_report(hass, SOURCE, "on")
    calls.clear()
    await async_report(hass, MOTION, "unavailable")
    hass.states.async_remove(OTHER)

    await async_pass(hass, freezer, HOLD)

    assert calls == []


async def test_sensor_commands_start_no_hold(hass: HomeAssistant) -> None:
    """Members reporting what a sensor asked for are not manual changes."""
    _, calls = await async_setup_motion_link(hass, sensor_hold=5)
    await async_report(hass, MOTION, "on")
    await async_confirm(hass, "on")
    calls.clear()

    await async_report(hass, MOTION, "off")

    assert summary(calls) == OFF


@pytest.mark.parametrize("pause_first", [True, False])
async def test_paused(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, pause_first: bool
) -> None:
    """A paused link ignores sensors, also when a hold ends."""
    for entity_id in (*MEMBERS, MOTION):
        hass.states.async_set(entity_id, "off")
    await async_setup_link(hass, MEMBERS, sensors=[MOTION], sensor_hold=5)
    calls = record_service_calls(hass, ("light",))
    pause = hass.services.async_call(
        "switch", "turn_off", {"entity_id": LINK}, blocking=True
    )
    if pause_first:
        await pause
    hass.states.async_set(LIGHT, "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    if not pause_first:
        await pause
    calls.clear()

    await async_report(hass, MOTION, "on")
    await async_report(hass, MOTION, "off")
    await async_pass(hass, freezer, HOLD)

    assert calls == []


async def test_unload_ends_hold(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """No timer outlives the link."""
    link, calls = await async_setup_motion_link(hass, sensor_hold=5)
    await async_report(hass, SOURCE, "on")
    assert await hass.config_entries.async_unload(link.entry_id)
    calls.clear()

    await async_pass(hass, freezer, HOLD)

    assert calls == []


async def test_renamed_sensor(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """A sensor with a new entity id stays in the link."""
    sensor = entity_registry.async_get_or_create(
        "binary_sensor", "test", "motion", object_id_base="motion"
    ).entity_id
    link = await async_setup_link(hass, MEMBERS, sensors=[sensor])

    entity_registry.async_update_entity(sensor, new_entity_id=OTHER)
    await hass.async_block_till_done()

    assert link.options["sensors"] == [OTHER]
    assert link.options["entities"] == MEMBERS
