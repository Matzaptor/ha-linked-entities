"""Fixtures for the Linked entities tests."""

from collections.abc import Sequence
from typing import Any

import pytest

from custom_components.linked_entities.const import DOMAIN
from homeassistant.core import Context, HomeAssistant, ServiceCall, callback
from pytest_homeassistant.common import MockConfigEntry

SOURCE = "switch.wall"
LIGHT = "light.ceiling"
FAN = "fan.ceiling"
MEMBERS = [SOURCE, LIGHT, FAN]
LINK = "switch.hallway"


async def async_setup_link(
    hass: HomeAssistant,
    entities: Sequence[str] = MEMBERS,
    title: str = "Hallway",
    **options: Any,
) -> MockConfigEntry:
    """Set up a link between entities."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=title,
        options={"name": title, "entities": list(entities), **options},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def async_report(
    hass: HomeAssistant, entity_id: str, state: str, context: Context | None = None
) -> None:
    """Simulate an entity reporting a state and wait for the reaction."""
    hass.states.async_set(entity_id, state, context=context)
    await hass.async_block_till_done(wait_background_tasks=True)


def record_service_calls(
    hass: HomeAssistant,
    domains: Sequence[str] = ("fan", "input_boolean", "light", "switch"),
) -> list[ServiceCall]:
    """Replace the on/off actions of the domains with a recorder."""
    calls: list[ServiceCall] = []

    @callback
    def record(call: ServiceCall) -> None:
        calls.append(call)

    for domain in domains:
        for service in ("turn_on", "turn_off"):
            hass.services.async_register(domain, service, record)
    return calls


def summary(calls: list[ServiceCall]) -> list[tuple[str, list[str]]]:
    """Return the recorded calls in a comparable form."""
    return [(f"{call.domain}.{call.service}", call.data["entity_id"]) for call in calls]


@pytest.fixture
async def link(hass: HomeAssistant) -> MockConfigEntry:
    """Set up a link between a wall switch, a light and a fan, all off."""
    for entity_id in MEMBERS:
        hass.states.async_set(entity_id, "off")
    return await async_setup_link(hass)


@pytest.fixture
def calls(hass: HomeAssistant, link: MockConfigEntry) -> list[ServiceCall]:
    """Record the calls made after the link is set up."""
    return record_service_calls(hass)
