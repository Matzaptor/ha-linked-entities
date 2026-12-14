"""Keep the on/off state of a set of entities in sync."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
import logging
from typing import Any

from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Context,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
    split_entity_id,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import PENDING_TIMEOUT

_LOGGER = logging.getLogger(__name__)

_ON_OFF = (STATE_ON, STATE_OFF)


@dataclass(slots=True)
class _Command:
    """A state a member was asked for and has not reported yet."""

    state: str
    expires: datetime


class LinkedEntitiesSync:
    """Send the on/off changes of one member to all the others.

    A state change is either the report of a command sent from here or a new
    change to propagate. Contexts cannot tell them apart: an entity keeps the
    context of the last command for a few seconds, also for changes made on the
    device, and a slow device reports with a new context. Each command is
    therefore remembered until the member reports that state or it expires.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entity_ids: Sequence[str],
        is_enabled: Callable[[], bool],
        light_turn_on: Mapping[str, Any],
    ) -> None:
        """Initialize the synchronization."""
        self._hass = hass
        self._entity_ids = entity_ids
        self._is_enabled = is_enabled
        self._light_turn_on = light_turn_on
        # Oldest first
        self._commands: dict[str, list[_Command]] = {}

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Start tracking the members and return a callback to stop."""
        return async_track_state_change_event(
            self._hass, self._entity_ids, self._async_state_changed
        )

    @callback
    def async_align(self, reference: str, context: Context) -> None:
        """Ask the other members for the state of the reference."""
        if (state := self._async_expected_state(reference)) is not None:
            self._async_propagate(reference, state, context)

    @callback
    def _async_state_changed(self, event: Event[EventStateChangedData]) -> None:
        """Handle a state change of a member."""
        entity_id = event.data["entity_id"]
        old_state = event.data["old_state"]
        new_state = event.data["new_state"]

        if old_state and new_state and old_state.state == new_state.state:
            return

        if (
            old_state is None
            or new_state is None
            or old_state.state not in _ON_OFF
            or new_state.state not in _ON_OFF
        ):
            # Added, removed, unavailable or unknown: nothing to expect anymore
            self._commands.pop(entity_id, None)
            return

        if self._async_consume_report(entity_id, new_state.state):
            return

        if self._is_enabled():
            self._async_propagate(entity_id, new_state.state, new_state.context)

    @callback
    def _async_pending_commands(self, entity_id: str) -> list[_Command]:
        """Return the commands of a member which have not expired."""
        now = dt_util.utcnow()
        return [
            command
            for command in self._commands.get(entity_id, [])
            if command.expires > now
        ]

    @callback
    def _async_expected_state(self, entity_id: str) -> str | None:
        """Return the on/off state a member has or was last asked for."""
        current = self._hass.states.get(entity_id)
        if current is None or current.state not in _ON_OFF:
            return None
        if commands := self._async_pending_commands(entity_id):
            return commands[-1].state
        return current.state

    @callback
    def _async_consume_report(self, entity_id: str, state: str) -> bool:
        """Return if a state change is the report of a command sent from here."""
        if not (commands := self._async_pending_commands(entity_id)):
            return False

        for index, command in enumerate(commands):
            if command.state == state:
                # A device may skip the reports of the older commands
                self._commands[entity_id] = commands[index + 1 :]
                return True

        _LOGGER.debug(
            "Ignoring %s changing to %s while waiting for another state",
            entity_id,
            state,
        )
        return True

    @callback
    def _async_propagate(self, source: str, state: str, context: Context) -> None:
        """Ask the other members for the state of the source."""
        expires = dt_util.utcnow() + PENDING_TIMEOUT
        batches: dict[str, list[str]] = {}

        for entity_id in self._entity_ids:
            if entity_id == source:
                continue
            if self._async_expected_state(entity_id) in (None, state):
                continue
            self._commands[entity_id] = [
                *self._async_pending_commands(entity_id),
                _Command(state, expires),
            ]
            batches.setdefault(split_entity_id(entity_id)[0], []).append(entity_id)

        if batches:
            _LOGGER.debug("%s turned %s, updating %s", source, state, batches)

        service = SERVICE_TURN_ON if state == STATE_ON else SERVICE_TURN_OFF
        for domain, entity_ids in batches.items():
            self._hass.async_create_background_task(
                self._async_call(
                    domain, service, entity_ids, Context(parent_id=context.id)
                ),
                f"linked_entities {domain}.{service}",
            )

    async def _async_call(
        self, domain: str, service: str, entity_ids: list[str], context: Context
    ) -> None:
        """Call an action for the members of one domain."""
        data: dict[str, Any] = {ATTR_ENTITY_ID: entity_ids}
        if domain == LIGHT_DOMAIN and service == SERVICE_TURN_ON:
            data.update(self._light_turn_on)
        try:
            await self._hass.services.async_call(
                domain,
                service,
                data,
                blocking=True,
                context=context,
            )
        except HomeAssistantError as err:
            _LOGGER.warning(
                "Could not call %s.%s for %s: %s",
                domain,
                service,
                ", ".join(entity_ids),
                err,
            )
            for entity_id in entity_ids:
                self._commands.pop(entity_id, None)
