"""Tests for the synchronization engine."""

from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
import pytest

from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry

from .conftest import (
    FAN,
    LIGHT,
    MEMBERS,
    SOURCE,
    async_report,
    async_setup_link,
    record_service_calls,
    summary,
)

TURN_ON = [("light.turn_on", [LIGHT]), ("fan.turn_on", [FAN])]
TURN_OFF = [("light.turn_off", [LIGHT]), ("fan.turn_off", [FAN])]


@pytest.mark.parametrize(
    ("initial", "new", "expected"),
    [
        pytest.param("off", "on", TURN_ON, id="on"),
        pytest.param("on", "off", TURN_OFF, id="off"),
    ],
)
async def test_change_is_propagated(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    initial: str,
    new: str,
    expected: list[tuple[str, list[str]]],
) -> None:
    """A change of one member is sent once to the others, as a child context."""
    for entity_id in MEMBERS:
        hass.states.async_set(entity_id, initial)
    await async_setup_link(hass)
    calls = record_service_calls(hass)
    context = Context(user_id="user")

    await async_report(hass, SOURCE, new, context)

    assert summary(calls) == expected
    assert [call.context.parent_id for call in calls] == [context.id, context.id]
    assert f"{SOURCE} turned {new}, updating" in caplog.text


@pytest.mark.parametrize("source", MEMBERS)
async def test_every_member_is_a_source(
    hass: HomeAssistant, calls: list[ServiceCall], source: str
) -> None:
    """The link works in every direction."""
    await async_report(hass, source, "on")

    assert sorted(
        entity_id for call in calls for entity_id in call.data["entity_id"]
    ) == (sorted(set(MEMBERS) - {source}))


async def test_followers_confirming_do_not_loop(
    hass: HomeAssistant, calls: list[ServiceCall]
) -> None:
    """Followers reporting the commanded state cause no further calls."""
    await async_report(hass, SOURCE, "on")

    await async_report(hass, LIGHT, "on", calls[0].context)
    await async_report(hass, FAN, "on", calls[1].context)

    assert summary(calls) == TURN_ON


async def test_late_confirmation(
    hass: HomeAssistant,
    calls: list[ServiceCall],
    freezer: FrozenDateTimeFactory,
) -> None:
    """A confirmation with a fresh context inside the window is not a change."""
    await async_report(hass, SOURCE, "on")
    freezer.tick(timedelta(seconds=8))

    await async_report(hass, LIGHT, "on")
    await async_report(hass, FAN, "on")

    assert summary(calls) == TURN_ON


async def test_late_report_of_superseded_command(
    hass: HomeAssistant,
    calls: list[ServiceCall],
    freezer: FrozenDateTimeFactory,
) -> None:
    """A device reporting a superseded command after it expired changes nothing."""
    await async_report(hass, SOURCE, "on")
    freezer.tick(timedelta(seconds=6))
    await async_report(hass, SOURCE, "off")
    freezer.tick(timedelta(seconds=5))
    calls.clear()

    await async_report(hass, LIGHT, "on")
    await async_report(hass, LIGHT, "off")

    assert calls == []


async def test_change_after_window_is_propagated(
    hass: HomeAssistant,
    calls: list[ServiceCall],
    freezer: FrozenDateTimeFactory,
) -> None:
    """A change after the window is a new one, even if it matches the command."""
    await async_report(hass, SOURCE, "on")
    freezer.tick(timedelta(seconds=11))
    calls.clear()

    await async_report(hass, LIGHT, "on")

    assert summary(calls) == [("fan.turn_on", [FAN])]


async def test_followers_already_at_target(
    hass: HomeAssistant, calls: list[ServiceCall]
) -> None:
    """Members already in the target state are not called."""
    hass.states.async_set(LIGHT, "unavailable")
    await async_report(hass, LIGHT, "on")

    await async_report(hass, SOURCE, "on")

    assert summary(calls) == [("fan.turn_on", [FAN])]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param("off", "unavailable", id="to_unavailable"),
        pytest.param("unavailable", "on", id="from_unavailable"),
        pytest.param("off", "unknown", id="to_unknown"),
        pytest.param("unknown", "on", id="from_unknown"),
    ],
)
async def test_unavailable_and_unknown_do_not_propagate(
    hass: HomeAssistant, old: str, new: str
) -> None:
    """Transitions from or to unavailable and unknown are ignored."""
    for entity_id in (LIGHT, FAN):
        hass.states.async_set(entity_id, "off")
    hass.states.async_set(SOURCE, old)
    await async_setup_link(hass)
    calls = record_service_calls(hass)

    await async_report(hass, SOURCE, new)

    assert calls == []


@pytest.mark.parametrize("state", ["unavailable", "unknown"])
async def test_unavailable_followers_are_skipped(
    hass: HomeAssistant, calls: list[ServiceCall], state: str
) -> None:
    """Members that are unavailable or unknown are not called."""
    await async_report(hass, LIGHT, state)

    await async_report(hass, SOURCE, "on")

    assert summary(calls) == [("fan.turn_on", [FAN])]


async def test_member_dropping_forgets_its_commands(
    hass: HomeAssistant, calls: list[ServiceCall]
) -> None:
    """A change after a member came back is not mistaken for a confirmation."""
    await async_report(hass, SOURCE, "on")
    await async_report(hass, LIGHT, "unavailable")
    await async_report(hass, LIGHT, "off")
    await async_report(hass, FAN, "on")
    calls.clear()

    await async_report(hass, LIGHT, "on")
    await async_report(hass, LIGHT, "off")

    assert summary(calls) == [
        ("switch.turn_off", [SOURCE]),
        ("fan.turn_off", [FAN]),
    ]


async def test_attribute_change_is_ignored(
    hass: HomeAssistant, calls: list[ServiceCall]
) -> None:
    """A change of the attributes only does not propagate."""
    hass.states.async_set(LIGHT, "off", {"brightness": 100})
    await hass.async_block_till_done(wait_background_tasks=True)

    assert calls == []


async def test_members_added_later_are_ignored(hass: HomeAssistant) -> None:
    """The first state of a member, as at startup, does not propagate."""
    await async_setup_link(hass)
    calls = record_service_calls(hass)

    await async_report(hass, SOURCE, "on")
    await async_report(hass, LIGHT, "off")

    assert calls == []


async def test_removed_state_is_ignored(
    hass: HomeAssistant, calls: list[ServiceCall]
) -> None:
    """Removing a member from the state machine does not propagate."""
    hass.states.async_remove(SOURCE)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert calls == []


async def test_fast_toggles_converge(
    hass: HomeAssistant, calls: list[ServiceCall]
) -> None:
    """Toggling before the followers confirm leaves everything in the last state."""
    await async_report(hass, SOURCE, "on")
    await async_report(hass, SOURCE, "off")
    await async_report(hass, SOURCE, "on")

    assert summary(calls) == [*TURN_ON, *TURN_OFF, *TURN_ON]

    # The devices report each step, all with the context of the last command
    for state in ("on", "off", "on"):
        await async_report(hass, LIGHT, state, calls[4].context)
        await async_report(hass, FAN, state, calls[5].context)

    assert len(calls) == 6


async def test_fast_toggles_coalesced_report(
    hass: HomeAssistant, calls: list[ServiceCall]
) -> None:
    """A device reporting only the final state causes no further calls."""
    await async_report(hass, SOURCE, "on")
    await async_report(hass, SOURCE, "off")
    await async_report(hass, SOURCE, "on")

    await async_report(hass, LIGHT, "on", calls[4].context)
    await async_report(hass, FAN, "on", calls[5].context)

    assert len(calls) == 6


async def test_press_with_our_context_is_propagated(
    hass: HomeAssistant, calls: list[ServiceCall]
) -> None:
    """A press is propagated although it carries the context of our command.

    Home Assistant gives a state the context of the last command for a few
    seconds, also when the change was made on the device itself.
    """
    await async_report(hass, SOURCE, "on")
    context = calls[0].context
    await async_report(hass, LIGHT, "on", context)
    await async_report(hass, FAN, "on", calls[1].context)
    calls.clear()

    await async_report(hass, LIGHT, "off", context)

    assert summary(calls) == [
        ("switch.turn_off", [SOURCE]),
        ("fan.turn_off", [FAN]),
    ]


async def test_two_sources_converge(
    hass: HomeAssistant, calls: list[ServiceCall]
) -> None:
    """With two sources in a row, everything converges to the last change."""
    await async_report(hass, SOURCE, "on")
    await async_report(hass, LIGHT, "on", calls[0].context)
    calls.clear()

    await async_report(hass, LIGHT, "off")

    assert summary(calls) == [
        ("switch.turn_off", [SOURCE]),
        ("fan.turn_off", [FAN]),
    ]

    # The fan executes both commands in order, the switch only had one
    await async_report(hass, SOURCE, "off", calls[0].context)
    await async_report(hass, FAN, "on")
    await async_report(hass, FAN, "off")

    assert len(calls) == 2


async def test_each_domain_gets_its_own_action(hass: HomeAssistant) -> None:
    """One call per domain, with all the members of that domain."""
    members = [SOURCE, "switch.other", LIGHT, FAN, "input_boolean.helper"]
    for entity_id in members:
        hass.states.async_set(entity_id, "off")
    await async_setup_link(hass, members)
    calls = record_service_calls(hass)

    await async_report(hass, SOURCE, "on")

    assert summary(calls) == [
        ("switch.turn_on", ["switch.other"]),
        ("light.turn_on", [LIGHT]),
        ("fan.turn_on", [FAN]),
        ("input_boolean.turn_on", ["input_boolean.helper"]),
    ]


async def test_failing_action(
    hass: HomeAssistant,
    calls: list[ServiceCall],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failing domain is logged and does not stop the others."""

    async def fail(call: ServiceCall) -> None:
        raise HomeAssistantError("Device offline")

    hass.services.async_register("light", "turn_on", fail)

    await async_report(hass, SOURCE, "on")

    assert summary(calls) == [("fan.turn_on", [FAN])]
    assert "Could not call light.turn_on for light.ceiling: Device offline" in (
        caplog.text
    )

    # The light never got the command, so it is already in the new target state
    await async_report(hass, SOURCE, "off")

    assert summary(calls) == [("fan.turn_on", [FAN]), ("fan.turn_off", [FAN])]


async def test_real_entities(hass: HomeAssistant) -> None:
    """Real entities follow each other without looping."""
    assert await async_setup_component(
        hass, "input_boolean", {"input_boolean": {"a": None, "b": None, "c": None}}
    )
    members = ["input_boolean.a", "input_boolean.b", "input_boolean.c"]
    await async_setup_link(hass, members)
    changes: list[str] = []
    hass.bus.async_listen(
        "state_changed", lambda event: changes.append(event.data["entity_id"])
    )

    for service, state in (("turn_on", "on"), ("turn_off", "off")):
        changes.clear()
        await hass.services.async_call(
            "input_boolean", service, {"entity_id": members[0]}, blocking=True
        )
        await hass.async_block_till_done(wait_background_tasks=True)

        for entity_id in members:
            assert (member := hass.states.get(entity_id))
            assert member.state == state
        assert sorted(changes) == members


async def test_no_listener_after_unload(
    hass: HomeAssistant, link: MockConfigEntry, calls: list[ServiceCall]
) -> None:
    """An unloaded link does nothing."""
    assert await hass.config_entries.async_unload(link.entry_id)

    await async_report(hass, SOURCE, "on")

    assert calls == []
