"""Tests for setting up, changing and removing links."""

import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from .conftest import (
    FAN,
    LIGHT,
    LINK,
    SOURCE,
    async_report,
    async_setup_link,
    record_service_calls,
    summary,
)


async def test_setup_and_remove(
    hass: HomeAssistant, entity_registry: er.EntityRegistry, link: MockConfigEntry
) -> None:
    """A link can be set up and removed."""
    assert link.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_remove(link.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(LINK) is None
    assert entity_registry.async_get(LINK) is None


async def test_members_change(hass: HomeAssistant, link: MockConfigEntry) -> None:
    """After an options change only the new members are tracked."""
    other = "light.other"
    hass.states.async_set(other, "off")
    result = await hass.config_entries.options.async_init(link.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"entities": [SOURCE, other]}
    )
    await hass.async_block_till_done()
    calls = record_service_calls(hass)

    await async_report(hass, LIGHT, "on")
    assert calls == []

    await async_report(hass, SOURCE, "on")
    assert summary(calls) == [("light.turn_on", [other])]


async def test_removed_member(hass: HomeAssistant, calls: list[ServiceCall]) -> None:
    """The other members keep working when one is removed."""
    hass.states.async_remove(LIGHT)

    await async_report(hass, SOURCE, "on")

    assert summary(calls) == [("fan.turn_on", [FAN])]


@pytest.mark.parametrize(
    ("reference", "stored"),
    [
        pytest.param("light.ceiling", "light.renamed", id="renamed_reference"),
        pytest.param(SOURCE, SOURCE, id="other_reference"),
    ],
)
async def test_renamed_member(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    reference: str,
    stored: str,
) -> None:
    """A member with a new entity id stays in the link."""
    member = entity_registry.async_get_or_create(
        "light", "test", "ceiling", object_id_base="ceiling"
    ).entity_id
    for entity_id in (SOURCE, member, FAN):
        hass.states.async_set(entity_id, "off")
    link = await async_setup_link(
        hass, [SOURCE, member, FAN], reference_entity=reference
    )

    # Other registry changes leave the link alone
    entity_registry.async_update_entity(member, name="Ceiling")
    entity_registry.async_update_entity(member, new_entity_id="light.renamed")
    hass.states.async_remove(member)
    hass.states.async_set("light.renamed", "off")
    await hass.async_block_till_done()
    calls = record_service_calls(hass)

    await async_report(hass, SOURCE, "on")

    assert link.options["entities"] == [SOURCE, "light.renamed", FAN]
    assert link.options["reference_entity"] == stored
    assert summary(calls) == [
        ("light.turn_on", ["light.renamed"]),
        ("fan.turn_on", [FAN]),
    ]


async def test_member_stored_as_registry_id(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """Members can be referenced by their entity registry id."""
    member = entity_registry.async_get_or_create(
        "light", "test", "ceiling", object_id_base="ceiling"
    )
    for entity_id in (SOURCE, member.entity_id):
        hass.states.async_set(entity_id, "off")
    await async_setup_link(hass, [SOURCE, member.id])
    calls = record_service_calls(hass)

    await async_report(hass, SOURCE, "on")

    assert summary(calls) == [("light.turn_on", [member.entity_id])]


async def test_remove_pause_switch(
    hass: HomeAssistant, entity_registry: er.EntityRegistry, link: MockConfigEntry
) -> None:
    """Turning the option off removes the switch and leaves the link active."""
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": LINK}, blocking=True
    )
    result = await hass.config_entries.options.async_init(link.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"entities": [SOURCE, LIGHT], "pause_switch": False}
    )
    await hass.async_block_till_done()
    calls = record_service_calls(hass)

    await async_report(hass, SOURCE, "on")

    assert hass.states.get(LINK) is None
    assert entity_registry.async_get(LINK) is None
    assert summary(calls) == [("light.turn_on", [LIGHT])]


async def test_migration(hass: HomeAssistant, link: MockConfigEntry) -> None:
    """A link from before the option keeps its switch."""
    assert link.minor_version == 2
    assert link.options["pause_switch"] is True
    assert hass.states.get(LINK)


async def test_newer_minor_version(hass: HomeAssistant) -> None:
    """A link from a later minor version is left alone, so a downgrade works."""
    entry = MockConfigEntry(
        domain="linked_entities",
        title="Hallway",
        options={"name": "Hallway", "entities": [SOURCE, LIGHT], "pause_switch": False},
        minor_version=3,
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)

    assert entry.minor_version == 3
    assert entry.options["pause_switch"] is False
