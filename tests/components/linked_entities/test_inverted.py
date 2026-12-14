"""Tests for members kept in the opposite state."""

import pytest

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import entity_registry as er

from .conftest import (
    LIGHT,
    LINK,
    SOURCE,
    async_report,
    async_setup_link,
    record_service_calls,
    summary,
)

INVERTED = "input_boolean.indicator"
MEMBERS = [SOURCE, INVERTED, LIGHT]


async def async_setup_inverted_link(
    hass: HomeAssistant, on: bool = False, **options: str | list[str]
) -> list[ServiceCall]:
    """Set up a link with one inverted member, aligned, and record its calls."""
    hass.states.async_set(SOURCE, "on" if on else "off")
    hass.states.async_set(INVERTED, "off" if on else "on")
    hass.states.async_set(LIGHT, "on" if on else "off")
    calls = record_service_calls(hass, ("input_boolean", "light"))
    await async_setup_link(
        hass,
        MEMBERS,
        inverted=[INVERTED],
        **options,  # type: ignore[arg-type]
    )
    return calls


@pytest.mark.parametrize(
    ("on", "new", "expected"),
    [
        pytest.param(False, "off", "on", id="on"),
        pytest.param(True, "on", "off", id="off"),
    ],
)
async def test_operating_the_inverted_member(
    hass: HomeAssistant, on: bool, new: str, expected: str
) -> None:
    """The others get the opposite of what the inverted member does."""
    calls = await async_setup_inverted_link(hass, on)

    await async_report(hass, INVERTED, new)

    assert (f"light.turn_{expected}", [LIGHT]) in summary(calls)


@pytest.mark.parametrize(
    ("new", "service"),
    [pytest.param("on", "turn_off", id="on"), pytest.param("off", "turn_on", id="off")],
)
async def test_following(hass: HomeAssistant, new: str, service: str) -> None:
    """The inverted member gets the opposite of the others."""
    calls = await async_setup_inverted_link(hass, on=new == "off")

    await async_report(hass, LIGHT, new)

    assert (f"input_boolean.{service}", [INVERTED]) in summary(calls)


async def test_no_loop(hass: HomeAssistant, caplog: pytest.LogCaptureFixture) -> None:
    """The inverted member reporting its command causes no further calls."""
    calls = await async_setup_inverted_link(hass)
    await async_report(hass, LIGHT, "on")
    calls.clear()

    await async_report(hass, INVERTED, "off")

    assert calls == []
    assert "'input_boolean.turn_off': ['input_boolean.indicator']" in caplog.text


async def test_align(hass: HomeAssistant) -> None:
    """Resuming the link keeps the inversion."""
    calls = await async_setup_inverted_link(hass, reference_entity=LIGHT)
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": LINK}, blocking=True
    )
    await async_report(hass, INVERTED, "off")

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": LINK}, blocking=True
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert summary(calls) == [("input_boolean.turn_on", [INVERTED])]


async def test_renamed_inverted_member(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """An inverted member stays inverted under a new entity id."""
    member = entity_registry.async_get_or_create(
        "light", "test", "ceiling", object_id_base="ceiling"
    ).entity_id
    link = await async_setup_link(hass, [SOURCE, member], inverted=[member])

    entity_registry.async_update_entity(member, new_entity_id="light.renamed")
    await hass.async_block_till_done()

    assert link.options["inverted"] == ["light.renamed"]
