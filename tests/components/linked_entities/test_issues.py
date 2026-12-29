"""Tests for the repair issue about entities which do not exist."""

import pytest

from custom_components.linked_entities.const import DOMAIN
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry, async_capture_events

from .conftest import FAN, LIGHT, MEMBERS, SOURCE, async_setup_link

MOTION = "binary_sensor.motion"


def _issue(
    issue_registry: ir.IssueRegistry, entry: MockConfigEntry
) -> ir.IssueEntry | None:
    return issue_registry.async_get_issue(DOMAIN, f"missing_entities_{entry.entry_id}")


def _missing(issue_registry: ir.IssueRegistry, entry: MockConfigEntry) -> str | None:
    """Return the entities named by the issue of a link."""
    if (issue := _issue(issue_registry, entry)) is None:
        return None
    assert issue.translation_placeholders
    return issue.translation_placeholders["entities"]


@pytest.mark.parametrize(
    ("present", "expected"),
    [
        pytest.param([*MEMBERS, MOTION], None, id="all_exist"),
        pytest.param([SOURCE, LIGHT, MOTION], f"`{FAN}`", id="member"),
        pytest.param(MEMBERS, f"`{MOTION}`", id="sensor"),
        pytest.param([SOURCE, MOTION], f"`{LIGHT}`, `{FAN}`", id="two_members"),
    ],
)
async def test_missing_at_setup(
    hass: HomeAssistant,
    issue_registry: ir.IssueRegistry,
    present: list[str],
    expected: str | None,
) -> None:
    """An issue names the members and sensors which do not exist."""
    for entity_id in present:
        hass.states.async_set(entity_id, "off")

    link = await async_setup_link(hass, sensors=[MOTION])

    assert _missing(issue_registry, link) == expected


@pytest.mark.parametrize("state", ["unavailable", "unknown"])
async def test_state_without_value(
    hass: HomeAssistant, issue_registry: ir.IssueRegistry, state: str
) -> None:
    """An entity which cannot be read exists."""
    for entity_id in MEMBERS:
        hass.states.async_set(entity_id, state)

    link = await async_setup_link(hass)

    assert _issue(issue_registry, link) is None


async def test_disappear_and_come_back(
    hass: HomeAssistant,
    issue_registry: ir.IssueRegistry,
    link: MockConfigEntry,
) -> None:
    """The issue follows an entity which is not in the registry."""
    hass.states.async_remove(FAN)
    await hass.async_block_till_done()
    assert _missing(issue_registry, link) == f"`{FAN}`"

    hass.states.async_set(FAN, "off")
    await hass.async_block_till_done()
    assert _issue(issue_registry, link) is None


async def test_registry_entry(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    issue_registry: ir.IssueRegistry,
) -> None:
    """A registered entity without a state exists until it is removed."""
    member = entity_registry.async_get_or_create(
        "light",
        "test",
        "ceiling",
        object_id_base="ceiling",
        disabled_by=er.RegistryEntryDisabler.USER,
    ).entity_id
    hass.states.async_set(SOURCE, "off")
    link = await async_setup_link(hass, [SOURCE, member])
    assert _issue(issue_registry, link) is None

    entity_registry.async_remove(member)
    await hass.async_block_till_done()
    assert _missing(issue_registry, link) == f"`{member}`"

    entity_registry.async_get_or_create(
        "light", "test", "ceiling", object_id_base="ceiling"
    )
    await hass.async_block_till_done()
    assert _issue(issue_registry, link) is None


async def test_removed_member_stored_as_registry_id(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    issue_registry: ir.IssueRegistry,
) -> None:
    """A member referenced by its registry id is missed too."""
    member = entity_registry.async_get_or_create(
        "light", "test", "ceiling", object_id_base="ceiling"
    )
    hass.states.async_set(SOURCE, "off")
    link = await async_setup_link(hass, [SOURCE, member.id])
    assert _issue(issue_registry, link) is None

    entity_registry.async_remove(member.entity_id)
    await hass.async_block_till_done()

    assert _missing(issue_registry, link) == f"`{member.id}`"


async def test_renamed_member_raises_nothing(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    issue_registry: ir.IssueRegistry,
) -> None:
    """A rename does not look like a removal."""
    member = entity_registry.async_get_or_create(
        "light", "test", "ceiling", object_id_base="ceiling"
    ).entity_id
    for entity_id in (SOURCE, member):
        hass.states.async_set(entity_id, "off")
    await async_setup_link(hass, [SOURCE, member])
    events = async_capture_events(hass, ir.EVENT_REPAIRS_ISSUE_REGISTRY_UPDATED)

    entity_registry.async_update_entity(member, new_entity_id="light.renamed")
    hass.states.async_remove(member)
    hass.states.async_set("light.renamed", "off")
    await hass.async_block_till_done()

    assert events == []


async def test_waits_for_start(
    hass: HomeAssistant, issue_registry: ir.IssueRegistry
) -> None:
    """Nothing is checked while integrations are still loading."""
    hass.set_state(CoreState.starting)
    hass.states.async_set(SOURCE, "off")
    link = await async_setup_link(hass, [SOURCE, LIGHT])
    hass.states.async_set(LIGHT, "off")
    hass.states.async_remove(LIGHT)
    await hass.async_block_till_done()
    assert _issue(issue_registry, link) is None

    hass.set_state(CoreState.running)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STARTED)
    await hass.async_block_till_done()

    assert _missing(issue_registry, link) == f"`{LIGHT}`"


async def test_ignored_while_stopping(
    hass: HomeAssistant,
    issue_registry: ir.IssueRegistry,
    link: MockConfigEntry,
) -> None:
    """Entities removed by a shutdown are not missing."""
    hass.set_state(CoreState.stopping)

    hass.states.async_remove(FAN)
    await hass.async_block_till_done()

    assert _issue(issue_registry, link) is None


async def test_options_fix_the_issue(
    hass: HomeAssistant, issue_registry: ir.IssueRegistry
) -> None:
    """Dropping the missing entity from the link closes the issue."""
    for entity_id in (SOURCE, LIGHT):
        hass.states.async_set(entity_id, "off")
    link = await async_setup_link(hass)
    assert _missing(issue_registry, link) == f"`{FAN}`"

    result = await hass.config_entries.options.async_init(link.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"entities": [SOURCE, LIGHT]}
    )
    await hass.async_block_till_done()

    assert _issue(issue_registry, link) is None


async def test_remove_link(
    hass: HomeAssistant, issue_registry: ir.IssueRegistry
) -> None:
    """The issue goes away with its link."""
    link = await async_setup_link(hass)
    assert _issue(issue_registry, link)

    await hass.config_entries.async_remove(link.entry_id)
    await hass.async_block_till_done()

    assert _issue(issue_registry, link) is None
