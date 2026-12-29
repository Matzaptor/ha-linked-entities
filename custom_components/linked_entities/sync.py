"""Keep the on/off state of a set of entities in sync."""

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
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
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import PENDING_TIMEOUT

_LOGGER = logging.getLogger(__name__)

_ON_OFF = (STATE_ON, STATE_OFF)
_OPPOSITE = {STATE_ON: STATE_OFF, STATE_OFF: STATE_ON}


@dataclass(slots=True)
class _Command:
    """A state a member was asked for and has not reported yet."""

    state: str
    expires: datetime


class LinkedEntitiesSync:
    """Send the on/off changes of one member to all the others.

    An inverted member is kept in the opposite state of the other members.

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
        *,
        is_enabled: Callable[[], bool],
        light_turn_on: Mapping[str, Any],
        sensor_ids: Sequence[str] = (),
        sensor_hold: timedelta = timedelta(),
        inverted: Collection[str] = (),
    ) -> None:
        """Initialize the synchronization."""
        self._hass = hass
        self._entity_ids = entity_ids
        self._is_enabled = is_enabled
        self._light_turn_on = light_turn_on
        self._sensor_ids = sensor_ids
        self._sensor_hold = sensor_hold
        self._inverted = inverted
        # Set while a change made by hand keeps the sensors out
        self._cancel_hold: CALLBACK_TYPE | None = None
        # Oldest first
        self._commands: dict[str, list[_Command]] = {}

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Start tracking members and sensors and return a callback to stop."""
        unsubscribers = [
            async_track_state_change_event(
                self._hass, self._entity_ids, self._async_state_changed
            )
        ]
        if self._sensor_ids:
            unsubscribers.append(
                async_track_state_change_event(
                    self._hass, self._sensor_ids, self._async_sensor_changed
                )
            )

        @callback
        def async_stop() -> None:
            for unsubscribe in unsubscribers:
                unsubscribe()
            self._async_cancel_hold()

        return async_stop

    @callback
    def async_diagnostics(self) -> dict[str, Any]:
        """Return the reports waited for and whether the sensors are held."""
        return {
            "pending_commands": {
                entity_id: [
                    {"state": command.state, "expires": command.expires}
                    for command in commands
                ]
                for entity_id in self._entity_ids
                if (commands := self._async_pending_commands(entity_id))
            },
            "sensor_hold_running": self._cancel_hold is not None,
        }

    @callback
    def async_align(self, reference: str, context: Context) -> None:
        """Ask the other members for the state of the reference."""
        if (state := self._async_expected_state(reference)) is not None:
            self._async_propagate(
                reference, self._async_translate(reference, state), context
            )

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
            if self._sensor_ids and self._sensor_hold:
                self._async_start_hold()
            self._async_propagate(
                entity_id,
                self._async_translate(entity_id, new_state.state),
                new_state.context,
            )

    @callback
    def _async_translate(self, entity_id: str, state: str) -> str:
        """Convert between the state of a member and the state of the link."""
        return _OPPOSITE[state] if entity_id in self._inverted else state

    @callback
    def _async_sensor_changed(self, event: Event[EventStateChangedData]) -> None:
        """Handle a sensor turning on or off."""
        old_state = event.data["old_state"]
        new_state = event.data["new_state"]
        if (
            old_state is None
            or new_state is None
            or old_state.state == new_state.state
            or old_state.state not in _ON_OFF
            or new_state.state not in _ON_OFF
            or not self._is_enabled()
        ):
            return

        if self._cancel_hold:
            # Activity while held: count again from now
            self._async_start_hold()
            return

        self._async_apply_sensors(event.data["entity_id"], new_state.context)

    @callback
    def _async_apply_sensors(self, source: str, context: Context) -> None:
        """Turn the members on if any sensor is on, off if all are off."""
        states = {
            state.state
            for sensor_id in self._sensor_ids
            if (state := self._hass.states.get(sensor_id))
        }
        if STATE_ON in states:
            self._async_propagate(source, STATE_ON, context)
        elif STATE_OFF in states:
            self._async_propagate(source, STATE_OFF, context)

    @callback
    def _async_start_hold(self) -> None:
        """Keep the sensors out for a while, starting over if already held."""
        self._async_cancel_hold()
        self._cancel_hold = async_call_later(
            self._hass, self._sensor_hold, self._async_hold_ended
        )

    @callback
    def _async_cancel_hold(self) -> None:
        """Forget a running hold."""
        if self._cancel_hold:
            self._cancel_hold()
            self._cancel_hold = None

    @callback
    def _async_hold_ended(self, now: datetime) -> None:
        """Hand the members back to the sensors."""
        self._cancel_hold = None
        if self._is_enabled():
            self._async_apply_sensors("sensors", Context())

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
        """Ask the members other than the source for the state of the link."""
        expires = dt_util.utcnow() + PENDING_TIMEOUT
        batches: dict[tuple[str, str], list[str]] = {}

        for entity_id in self._entity_ids:
            if entity_id == source:
                continue
            target = self._async_translate(entity_id, state)
            if self._async_expected_state(entity_id) in (None, target):
                continue
            self._commands[entity_id] = [
                *self._async_pending_commands(entity_id),
                _Command(target, expires),
            ]
            service = SERVICE_TURN_ON if target == STATE_ON else SERVICE_TURN_OFF
            domain = split_entity_id(entity_id)[0]
            batches.setdefault((domain, service), []).append(entity_id)

        if batches:
            _LOGGER.debug(
                "%s turned %s, updating %s",
                source,
                state,
                {
                    f"{domain}.{service}": ids
                    for (domain, service), ids in batches.items()
                },
            )

        for (domain, service), entity_ids in batches.items():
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
