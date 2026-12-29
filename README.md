# Linked entities

[![Tests](https://github.com/Matzaptor/ha-linked-entities/actions/workflows/tests.yml/badge.svg)](https://github.com/Matzaptor/ha-linked-entities/actions/workflows/tests.yml)
[![Validate](https://github.com/Matzaptor/ha-linked-entities/actions/workflows/validate.yml/badge.svg)](https://github.com/Matzaptor/ha-linked-entities/actions/workflows/validate.yml)
[![Latest release](https://img.shields.io/github/v/release/Matzaptor/ha-linked-entities)](https://github.com/Matzaptor/ha-linked-entities/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Matzaptor/ha-linked-entities/total)](https://github.com/Matzaptor/ha-linked-entities/releases)

A Home Assistant helper that keeps the on/off state of two or more entities in sync, in every direction, and can let sensors turn them on and off.

Turn any member on or off and the others follow, whoever made the change: a wall switch, a dashboard, a voice assistant, a scene or an automation. A typical use is a wall switch that is not wired to the lamp it should control, such as a Zigbee switch next to an always-powered Wi-Fi light.

Members can be `switch`, `light`, `fan` and `input_boolean` entities.

## Requirements

Home Assistant 2026.11.0 or newer.

## Installation

[![Open your Home Assistant instance and open this repository.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Matzaptor&repository=ha-linked-entities&category=integration)

Use the button above, or:

1. Go to **Settings** > **Marketplace**.
2. Search for **Linked entities** and open it.
3. Select **Install** and restart Home Assistant.

## Setup

1. Go to **Settings** > **Devices & services** > **Helpers**.
2. Select **Create helper** > **Linked entities**.
3. Give the link a name and pick its entities.

Each entity can be in one link only. To change a link, open the options of the helper.

### Optional settings

| Setting | What it does |
|---|---|
| Add a pause switch | Adds a switch which pauses and resumes the link. Off by default. |
| Reference entity | When a paused link is resumed, the other members take its state. It must be one of the members. |
| Inverted entities | Members kept in the opposite state of the others. The reference entity cannot be one. |
| Sensors | Binary sensors, such as motion or water leak sensors, which turn the members on and off. |
| Ignore sensors after a manual change | Minutes during which the sensors have no say after you operated a member yourself. |
| Light turn-on settings | Brightness, and either a color temperature or a color, used when the link turns a light on. |

The turn-on settings are for lights turned on by another member, such as a wall switch. A light turned on directly keeps what you chose, and the switches follow it. Leave the fields empty to turn lights on as they were last.

If you already sync these entities with automations, disable those automations first.

## Inverted entities

An inverted member is off while the others are on. This works both ways: operating it does the opposite to the others, and turning another member on turns it off. A typical use is a wall switch whose indicator light is on while the switch is off, and cannot be configured.

## Sensors

When a sensor turns on, the members are turned on. When the last one turns off, they are turned off. A sensor becoming `unavailable` or `unknown` does nothing. The sensors are only an input: they are never changed, and there is no delay, so use a sensor which stays on for as long as you want.

With a time set to ignore them after a manual change, turning a member on or off yourself (a wall switch, a dashboard, a voice assistant, another automation) holds the sensors back. Each sensor change during that time starts the count again. When the time is over, the members follow the sensors again: if none is on, they are turned off. A restart ends the hold.

Pausing the link pauses the sensors too.

For anything more elaborate, such as conditions on the time of day, use an automation.

## The pause switch

Turn on **Add a pause switch** to get one switch, named after the link. Turn it off to pause the link, for example from an automation that flashes a light as an alarm. Without it, the link is always active and adds no entity.

When you turn it back on, the members take the state of the reference entity. Without a reference entity nothing changes until the next change of a member. A restart never aligns anything, and neither does a reference that is `unavailable` or `unknown`.

It is a configuration entity, so it is not exposed to voice assistants by default.

Links made before version 0.5.0 keep their switch until you turn the option off.

## Examples

[docs/examples.md](docs/examples.md) shows complete setups: several switches for one light, an inverted indicator, water leak sensors, one button for several lights, and a motion light with a manual mode.

## Behavior

- Only changes between on and off are copied. Brightness, color and fan speed are not copied from one member to another.
- Changes from or to `unavailable` or `unknown` are never copied, so a restart or a device reconnecting does not toggle anything.
- After sending a command, the link waits up to 10 seconds for each member to report it. Such a report is not treated as a new change.
- The last change wins.

## Limitations

- A device that takes more than 10 seconds to report a command can be seen as changed again.
- If a device reports only the last of several quick commands, a press on it within the following 10 seconds can be ignored.
- Members are not aligned after a restart, or when one comes back online.
- A removed entity stays listed in the link until you change its members: a [repair](https://www.home-assistant.io/integrations/repairs/) tells you which one. Renaming an entity is followed.
- There is no protection against a device that keeps flapping.
- After a restart a device can be `unknown` until it reports. Its first change out of `unknown` is not copied.

Covers, valves, locks and media players are not supported.

## Troubleshooting

To see what a link is doing now, download its diagnostics: go to **Settings** > **Devices & services** > **Helpers**, open the menu of the link and select **Download diagnostics**. The file lists the settings of the link, the state of its entities and sensors, the reports it is waiting for and whether the sensors are held back. It contains entity ids and the name of the link, which can reveal names of rooms or people: read it before you share it.

To see which change made the link act, enable debug logging with this action, from **Developer tools** > **Actions**:

```yaml
action: logger.set_level
data:
  custom_components.linked_entities: debug
```

The log then shows lines such as `switch.hallway turned on, updating {'light.turn_on': ['light.hallway']}`.

## Removal

1. Go to **Settings** > **Devices & services** > **Helpers** and delete every link.
2. Open **Linked entities** in the Marketplace and remove it.
3. Restart Home Assistant.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/design.md](docs/design.md).

This project is written with the help of an AI coding assistant. Bug reports are welcome in the [issue tracker](https://github.com/Matzaptor/ha-linked-entities/issues).

## License

Apache-2.0
