# Design

## Parts

| File | Responsibility |
|---|---|
| `sync.py` | The synchronization. Knows entity ids and states, nothing about config entries or entities of this integration. |
| `__init__.py` | Starts the synchronization for a config entry and follows renamed members. |
| `diagnostics.py` | The downloadable state of a link. |
| `issues.py` | The repair issue about entities which do not exist. |
| `switch.py` | The optional switch that pauses a link, and its removal when the option is turned off. |
| `config_flow.py` | Creating and editing a link. |

## Telling a report from a new change

Every state change of a member is either the answer to a command the link sent, which must be ignored, or a change to copy.

The state context cannot decide this:

- An entity keeps the context of the last command for a few seconds (`CONTEXT_RECENT_TIME_SECONDS`), also for a change made on the device itself. Ignoring "our own context" loses a wall switch pressed right after a synchronization.
- A slow device reports later, with a new context.

So the link remembers, per member, the states it asked for and has not seen yet, oldest first. A change to one of them is a report: it removes that entry and the older ones, which a device may skip. An entry expires after `PENDING_TIMEOUT`.

The context of each command is still a child of the context of the change that caused it, so the logbook can show the cause.

## Guards against loops

- A member is called only if its expected state differs from the target. The expected state is the last one asked for, or the current one.
- Only `on` and `off` count. A change from or to anything else is never copied and clears what was expected from that member.

## Known trade-off

While a state is expected from a member, a change of that member cannot be told apart from the report. A device that reports only the last of several quick commands leaves entries behind until they expire.

## Aligning on resume

The members of a link are equals, so there is no state to restore without being told which one to trust. The reference entity is that member. Only turning the switch from off to on aligns: restoring its state at startup does not, because members may still be `unknown`.

## Inverted members

The link has one logical state. An inverted member translates it on the way in and on the way out; expected states are kept as the member reports them.

## Sensors

A sensor is an input, not a member: it is never commanded. A change of a member which is not the report of a command is, by definition, made by someone else, so it starts the hold. The link needs no help from contexts or helpers to know that.

## Turn-on settings

They are added to the `light.turn_on` call of the link and nowhere else. A light that was already turned on by someone else is never called, so it keeps its settings. Home Assistant drops what a light does not support.

## The pause switch is optional

Most links never need pausing, so the switch is an option. Pausing stays an entity, not a setting, because automations must be able to do it. Links made before the option existed are migrated (minor version 2) to keep their switch.

## Entity ids

Members are stored as entity ids. A renamed member or reference is updated in the options. A removed one stays listed, so that it works again if it comes back, and a repair issue names it until it does or the options change.

An entity is missing only if it is neither in the registry nor in the states. The check waits for Home Assistant to be running, because entities without a unique id appear while their integration loads.
