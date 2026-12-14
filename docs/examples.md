# Examples

Entity names are placeholders: pick your own. Links are created in **Settings** > **Devices & services** > **Helpers**, the YAML below goes into the automation and script editors.

## Several wall switches for one light

A corridor with a switch at each end and one by the door, where only one of them is wired to the lamp.

- **Entities:** the light and the other switches.
- **Pause switch:** leave it off if you never need to pause the link.

Pressing any switch turns the light and the other switches on or off, and so does a dashboard or a voice assistant.

A socket is a `switch` in Home Assistant, so it can be linked the same way.

## Wall switch next to an always powered smart lamp

- **Entities:** the lamp and the switch.
- **Light turn-on settings:** for example brightness 100 % and 6500 K, if the wall switch should always give full light.

A lamp turned on from a dashboard or by voice keeps what you chose there.

## Indicator light which works the other way round

Some switches light their indicator while they are off and cannot be configured.

- **Entities:** the light and the switch.
- **Inverted entities:** the switch.

The switch is now off while the light is on, whichever of the two you operate.

## Water leak or door sensor

- **Entities:** two or more things which should come on together, such as a lamp and a siren socket.
- **Sensors:** the water leak sensors.

Any sensor reporting water turns everything on, and the last one drying turns it off.

## Motion light with switches

For the simple case, give the link the motion sensor and a time to ignore the sensors after a manual change. No automation is needed.

## Motion light with a manual mode you can cancel

A staircase with a lamp, two switches and a motion sensor:

- The lamp follows the sensor.
- A press on a switch starts a manual mode of 5 minutes. Another press, or motion during that time, starts the 5 minutes again.
- A dashboard button, or a voice assistant, goes back to automatic at once.

The link keeps the lamp and the two switches in the same state. Do **not** give it the sensor: scripts and automations do that part. The manual mode is simply a script which is running, so it needs no helper.

The link is called "Stairs" here, so its switch is `switch.stairs`.

Script **Stairs manual mode**:

```yaml
alias: Stairs manual mode
mode: restart
sequence:
  - delay:
      minutes: 5
```

Automation **Stairs: manual mode from the switches**. A press changes the switch before the lamp, while a change copied by the link reaches the switch after the lamp. The condition tells the two apart.

```yaml
alias: "Stairs: manual mode from the switches"
mode: restart
triggers:
  - trigger: state
    entity_id:
      - switch.stairs_upper
      - switch.stairs_lower
    from: ["on", "off"]
    to: ["on", "off"]
conditions:
  - condition: template
    value_template: >-
      {{ is_state('light.stairs', 'on') != (trigger.to_state.state == 'on') }}
actions:
  - action: script.turn_on
    target:
      entity_id: script.stairs_manual_mode
```

Automation **Stairs: motion**. It also runs when the manual mode ends, to bring the lamp back in line with the sensor.

```yaml
alias: "Stairs: motion"
mode: restart
triggers:
  - trigger: state
    entity_id: binary_sensor.stairs_motion
    from: ["off", "on"]
    to: ["on", "off"]
  - trigger: state
    entity_id: script.stairs_manual_mode
    from: "on"
    to: "off"
actions:
  - if:
      - condition: state
        entity_id: script.stairs_manual_mode
        state: "on"
    then:
      - action: script.turn_on
        target:
          entity_id: script.stairs_manual_mode
    else:
      - choose:
          - conditions:
              - condition: state
                entity_id: binary_sensor.stairs_motion
                state: "on"
            sequence:
              - action: light.turn_on
                target:
                  entity_id: light.stairs
          - conditions:
              - condition: state
                entity_id: binary_sensor.stairs_motion
                state: "off"
            sequence:
              - action: light.turn_off
                target:
                  entity_id: light.stairs
```

Script **Stairs automatic**, to expose to your voice assistant:

```yaml
alias: Stairs automatic
sequence:
  - action: script.turn_off
    target:
      entity_id: script.stairs_manual_mode
```

Dashboard card, shown only during the manual mode:

```yaml
type: conditional
conditions:
  - condition: state
    entity: script.stairs_manual_mode
    state: "on"
card:
  type: button
  entity: script.stairs_manual_mode
  name: Back to automatic
  icon: mdi:motion-sensor
  tap_action:
    action: perform-action
    perform_action: script.turn_on
    target:
      entity_id: script.stairs_automatic
```

## One button for several lights

A cellar with two lamps and a button at the top of the stairs: the button turns on one lamp, turns both off, and shows whether either is on. Each lamp can still be in a link with its own switches.

Create a **Template** > **Light** helper with these fields, the last one under the additional options:

```yaml
state: >-
  {{ is_state('light.cellar_east', 'on') or is_state('light.cellar_west', 'on') }}
turn_on:
  - action: light.turn_on
    target:
      entity_id: light.cellar_east
turn_off:
  - action: light.turn_off
    target:
      entity_id:
        - light.cellar_east
        - light.cellar_west
availability: >-
  {{ has_value('light.cellar_east') or has_value('light.cellar_west') }}
```

Then link the template light and the button. If the button may turn both lamps on, a light group does the same without templates.

## Flashing a linked light without clicking the switches

An alarm which blinks a linked lamp would also blink every switch. Pause the link while it runs.

- **Add a pause switch:** on.
- **Reference entity:** the lamp, so that the switches follow it again when the link is resumed.

```yaml
alias: "Stairs: pause the link while the alarm flashes"
mode: queued
triggers:
  - trigger: state
    entity_id: script.alarm_flash
    from: ["on", "off"]
    to: ["on", "off"]
  - trigger: homeassistant
    event: start
actions:
  - if:
      - condition: state
        entity_id: script.alarm_flash
        state: "on"
    then:
      - action: switch.turn_off
        target:
          entity_id: switch.stairs
    else:
      - action: switch.turn_on
        target:
          entity_id: switch.stairs
```
