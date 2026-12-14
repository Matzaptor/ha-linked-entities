# Linked entities

A Home Assistant helper that keeps the on/off state of two or more entities in sync, in every direction.

Turn any member on or off and the others follow, whoever made the change: a wall switch, a dashboard, a voice assistant, a scene or an automation. A typical use is a wall switch that is not wired to the lamp it should control, such as a Zigbee switch next to an always-powered Wi-Fi light.

Members can be `switch`, `light`, `fan` and `input_boolean` entities.

## Requirements

Home Assistant 2026.12.2 or newer.

## Installation

1. Go to **Settings** > **Marketplace**.
2. Select **Add from link** and enter `https://github.com/Matzaptor/ha-linked-entities`.
3. Open **Linked entities**, select **Install** and restart Home Assistant.

## Setup

1. Go to **Settings** > **Devices & services** > **Helpers**.
2. Select **Create helper** > **Linked entities**.
3. Give the link a name and pick its entities.

Each entity can be in one link only. To change the members, open the options of the helper.

If you already sync these entities with automations, disable those automations first.

## The link switch

Each link adds one switch, named after the link. Turn it off to pause the link, for example from an automation that flashes a light as an alarm. Turning it back on does not align the members: the next change does.

It is a configuration entity, so it is not exposed to voice assistants by default. If you never need to pause a link, disable the entity: the link is then always active.

## Behavior

- Only changes between on and off are copied. Brightness, color and fan speed are not.
- Changes from or to `unavailable` or `unknown` are never copied, so a restart or a device reconnecting does not toggle anything.
- After sending a command, the link waits up to 10 seconds for each member to report it. Such a report is not treated as a new change.
- The last change wins.

## Limitations

- A device that takes more than 10 seconds to report a command can be seen as changed again.
- If a device reports only the last of several quick commands, a press on it within the following 10 seconds can be ignored.
- Members are not aligned after a restart, or when one comes back online.
- A removed entity stays listed in the link until you change its members. Renaming an entity is followed.
- There is no protection against a device that keeps flapping.
- After a restart a device can be `unknown` until it reports. Its first change out of `unknown` is not copied.

Covers, valves, locks and media players are not supported.

## Troubleshooting

To see which change made the link act, enable debug logging with this action, from **Developer tools** > **Actions**:

```yaml
action: logger.set_level
data:
  custom_components.linked_entities: debug
```

The log then shows lines such as `switch.hallway turned on, updating {'light': ['light.hallway']}`.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/design.md](docs/design.md).

This project is written with the help of an AI coding assistant. Bug reports are welcome in the [issue tracker](https://github.com/Matzaptor/ha-linked-entities/issues).

## License

Apache-2.0
