"""Tests for the config and options flows."""

from typing import Any

import pytest

from custom_components.linked_entities.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from .conftest import FAN, LIGHT, LINK, MEMBERS, SOURCE, async_setup_link


async def async_submit_user_step(
    hass: HomeAssistant, user_input: dict[str, Any]
) -> Any:
    """Start a config flow and submit the form."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] is None

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input
    )
    await hass.async_block_till_done()
    return result


async def test_create(hass: HomeAssistant) -> None:
    """A link is created with the name as title."""
    result = await async_submit_user_step(
        hass, {"name": "Hallway", "entities": MEMBERS}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Hallway"
    assert result["options"] == {
        "name": "Hallway",
        "entities": MEMBERS,
        "pause_switch": False,
    }
    # No entity unless asked for
    assert hass.states.get(LINK) is None


async def test_create_with_pause_switch(hass: HomeAssistant) -> None:
    """The pause switch is added on request."""
    result = await async_submit_user_step(
        hass, {"name": "Hallway", "entities": MEMBERS, "pause_switch": True}
    )

    assert result["options"]["pause_switch"] is True
    assert hass.states.get(LINK)


@pytest.mark.parametrize(
    "entities",
    [
        pytest.param([], id="none"),
        pytest.param([SOURCE], id="one"),
        pytest.param([SOURCE, SOURCE], id="duplicate"),
    ],
)
async def test_min_entities(hass: HomeAssistant, entities: list[str]) -> None:
    """A link needs two different entities."""
    result = await async_submit_user_step(
        hass, {"name": "Hallway", "entities": entities}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "min_entities"}


async def test_already_linked(hass: HomeAssistant, link: MockConfigEntry) -> None:
    """An entity can only be in one link."""
    result = await async_submit_user_step(
        hass, {"name": "Other", "entities": ["switch.other", LIGHT]}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "already_linked"}


async def test_second_link(hass: HomeAssistant, link: MockConfigEntry) -> None:
    """Links with different entities can exist side by side."""
    result = await async_submit_user_step(
        hass, {"name": "Other", "entities": ["switch.other", "light.other"]}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_options(hass: HomeAssistant, link: MockConfigEntry) -> None:
    """Members can be changed, keeping the current ones allowed."""
    result = await hass.config_entries.options.async_init(link.entry_id)
    assert result["type"] is FlowResultType.FORM
    schema = result["data_schema"]
    assert schema
    assert schema.schema["entities"].config["exclude_entities"] == [LINK]

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"entities": [SOURCE, FAN]}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert link.options == {
        "name": "Hallway",
        "entities": [SOURCE, FAN],
        "pause_switch": True,
    }
    assert link.title == "Hallway"


@pytest.mark.parametrize(
    ("entities", "error"),
    [
        pytest.param([SOURCE], "min_entities", id="min_entities"),
        pytest.param([SOURCE, "switch.other"], "already_linked", id="already_linked"),
    ],
)
async def test_options_errors(
    hass: HomeAssistant,
    link: MockConfigEntry,
    entities: list[str],
    error: str,
) -> None:
    """The options are validated like the initial configuration."""
    await async_setup_link(hass, ["switch.other", "switch.another"], "Other")
    result = await hass.config_entries.options.async_init(link.entry_id)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"entities": entities}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    assert link.options["entities"] == MEMBERS


async def test_reference_and_turn_on(hass: HomeAssistant) -> None:
    """The reference and the turn-on settings are stored."""
    result = await async_submit_user_step(
        hass,
        {
            "name": "Hallway",
            "entities": MEMBERS,
            "reference_entity": LIGHT,
            "turn_on": {"brightness_pct": 50.0, "color_temp_kelvin": 6500.0},
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {
        "name": "Hallway",
        "entities": MEMBERS,
        "pause_switch": False,
        "reference_entity": LIGHT,
        "turn_on": {"brightness_pct": 50, "color_temp_kelvin": 6500},
    }


@pytest.mark.parametrize(
    ("turn_on", "stored"),
    [
        pytest.param({}, None, id="empty"),
        pytest.param({"set_color": False, "rgb_color": [0, 0, 0]}, None, id="unused"),
        pytest.param(
            {"set_color": True, "rgb_color": [255, 0, 0]},
            {"set_color": True, "rgb_color": [255, 0, 0]},
            id="color",
        ),
    ],
)
async def test_turn_on_color(
    hass: HomeAssistant,
    turn_on: dict[str, Any],
    stored: dict[str, Any] | None,
) -> None:
    """A color is only stored when it is to be used."""
    result = await async_submit_user_step(
        hass, {"name": "Hallway", "entities": MEMBERS, "turn_on": turn_on}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"].get("turn_on") == stored


@pytest.mark.parametrize(
    ("user_input", "error"),
    [
        pytest.param(
            {"inverted": ["light.other"]},
            "inverted_not_member",
            id="inverted_not_member",
        ),
        pytest.param(
            {"reference_entity": LIGHT, "inverted": [LIGHT]},
            "reference_inverted",
            id="reference_inverted",
        ),
        pytest.param(
            {"reference_entity": "light.other"},
            "reference_not_member",
            id="reference_not_member",
        ),
        pytest.param(
            {
                "turn_on": {
                    "color_temp_kelvin": 3000,
                    "set_color": True,
                    "rgb_color": [255, 0, 0],
                }
            },
            "color_conflict",
            id="color_conflict",
        ),
        pytest.param(
            {"turn_on": {"set_color": True}}, "color_missing", id="color_missing"
        ),
    ],
)
async def test_settings_errors(
    hass: HomeAssistant, user_input: dict[str, Any], error: str
) -> None:
    """Contradictory settings are refused."""
    result = await async_submit_user_step(
        hass, {"name": "Hallway", "entities": MEMBERS, **user_input}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


async def test_options_clear_settings(hass: HomeAssistant) -> None:
    """The current settings are suggested and can be removed."""
    link = await async_setup_link(
        hass, reference_entity=LIGHT, turn_on={"brightness_pct": 50}
    )
    result = await hass.config_entries.options.async_init(link.entry_id)
    schema = result["data_schema"]
    assert schema
    turn_on = schema.schema["turn_on"].schema.schema
    assert [
        marker.description
        for marker in turn_on
        if marker == "brightness_pct" and marker.description
    ] == [{"suggested_value": 50}]

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"entities": MEMBERS, "turn_on": {}}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert link.options == {
        "name": "Hallway",
        "entities": MEMBERS,
        "pause_switch": True,
    }


async def test_sensors(hass: HomeAssistant) -> None:
    """Sensors and the hold time are stored."""
    result = await async_submit_user_step(
        hass,
        {
            "name": "Hallway",
            "entities": MEMBERS,
            "sensors": ["binary_sensor.motion"],
            "sensor_hold": 5.0,
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["sensors"] == ["binary_sensor.motion"]
    assert result["options"]["sensor_hold"] == 5


async def test_hold_without_sensors(hass: HomeAssistant) -> None:
    """A hold time means nothing without sensors."""
    result = await async_submit_user_step(
        hass,
        {"name": "Hallway", "entities": MEMBERS, "sensors": [], "sensor_hold": 5},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "hold_without_sensors"}


async def test_inverted(hass: HomeAssistant) -> None:
    """Inverted members are stored."""
    result = await async_submit_user_step(
        hass,
        {
            "name": "Hallway",
            "entities": MEMBERS,
            "reference_entity": LIGHT,
            "inverted": [SOURCE],
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["inverted"] == [SOURCE]
