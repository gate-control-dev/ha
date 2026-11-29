"""Online and input sensors: states, names, icons and meaning (AC-16, AC-19..AC-21)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from homeassistant.const import ATTR_DEVICE_CLASS, ATTR_FRIENDLY_NAME, ATTR_ICON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry
from steronix import DeviceResult

from custom_components.steronix.const import DOMAIN

from .conftest import DEVICE_ID, FakeWatch, device

ONLINE = "binary_sensor.osiedle_nowa_connectivity"
IN1 = "binary_sensor.osiedle_nowa_gate_closed"
IN2 = "binary_sensor.osiedle_nowa_in_2"


def inputs(in1: bool | None, in2: bool | None = False) -> list[dict[str, object]]:
    return [
        {"number": 1, "name": "Gate closed", **({} if in1 is None else {"active": in1})},
        {"number": 2, **({} if in2 is None else {"active": in2})},
    ]


async def test_device_and_sensors(hass: HomeAssistant, setup: MockConfigEntry) -> None:
    dev = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, DEVICE_ID), setup.entry_id)
    assert dev is not None
    assert (dev.name, dev.manufacturer, dev.model, dev.model_id, dev.serial_number) == (
        "Osiedle Nowa",
        "EVO Lab",
        "Steronix Pro",
        "310",
        "310000001",
    )
    assert dev.sw_version == "2.11.1"

    online = hass.states.get(ONLINE)
    assert online.state == "on"
    assert online.attributes[ATTR_DEVICE_CLASS] == "connectivity"

    in1 = hass.states.get(IN1)
    assert in1.attributes[ATTR_DEVICE_CLASS] == "opening"
    assert in1.attributes[ATTR_FRIENDLY_NAME] == "Osiedle Nowa Gate closed"
    # Unnamed on the portal: "In 2" in the user's language.
    assert hass.states.get(IN2).attributes[ATTR_FRIENDLY_NAME] == "Osiedle Nowa In 2"


async def test_online_follows_the_device(
    hass: HomeAssistant, setup: MockConfigEntry, watch: FakeWatch
) -> None:
    watch.push(device(online=False))
    await hass.async_block_till_done()
    assert hass.states.get(ONLINE).state == "off"
    # An input of an offline device is not current.
    assert hass.states.get(IN1).state == STATE_UNAVAILABLE


async def test_an_input_appears_once_reported(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    patched: MagicMock,
    client: MagicMock,
    watch: FakeWatch,
) -> None:
    client.get_device.return_value = DeviceResult(device(inputs=inputs(None, None)), '"1"')
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(IN1) is None
    assert hass.states.get(IN2) is None

    watch.push(device(inputs=inputs(True, None)))
    await hass.async_block_till_done()
    assert hass.states.get(IN1).state == "off"
    assert hass.states.get(IN2) is None

    # Reported once, then unknown again: the sensor stays, unavailable.
    watch.push(device(inputs=inputs(None, None)))
    await hass.async_block_till_done()
    assert hass.states.get(IN1).state == STATE_UNAVAILABLE


@pytest.mark.parametrize(
    ("gate", "closed_icon", "open_icon"),
    [
        (None, "mdi:gate", "mdi:gate-open"),
        ("swing", "mdi:gate", "mdi:gate-open"),
        ("barrier", "mdi:boom-gate", "mdi:boom-gate-up"),
        ("sliding", "mdi:gate", "mdi:gate-arrow-right"),
    ],
)
async def test_icon_follows_gate_type_and_state(
    hass: HomeAssistant,
    setup: MockConfigEntry,
    watch: FakeWatch,
    gate: str | None,
    closed_icon: str,
    open_icon: str,
) -> None:
    if gate:
        hass.config_entries.async_update_entry(setup, options={"input_1_gate": gate})
        await hass.async_block_till_done()
    watch.push(device(inputs=inputs(True)))  # closed contact: closed
    await hass.async_block_till_done()
    state = hass.states.get(IN1)
    assert (state.state, state.attributes[ATTR_ICON]) == ("off", closed_icon)

    watch.push(device(inputs=inputs(False)))  # open contact: open
    await hass.async_block_till_done()
    state = hass.states.get(IN1)
    assert (state.state, state.attributes[ATTR_ICON]) == ("on", open_icon)


async def test_closed_contact_can_mean_open(
    hass: HomeAssistant, setup: MockConfigEntry, watch: FakeWatch
) -> None:
    watch.push(device(inputs=inputs(True)))
    await hass.async_block_till_done()
    assert hass.states.get(IN1).state == "off"

    hass.config_entries.async_update_entry(
        setup, options={"input_1_closed": "open", "input_1_gate": "barrier"}
    )
    await hass.async_block_till_done()
    state = hass.states.get(IN1)
    assert (state.state, state.attributes[ATTR_ICON]) == ("on", "mdi:boom-gate-up")


async def test_unknown_option_values_fall_back(hass: HomeAssistant, setup: MockConfigEntry) -> None:
    hass.config_entries.async_update_entry(
        setup, options={"input_1_closed": "sideways", "input_1_gate": "drawbridge"}
    )
    await hass.async_block_till_done()
    state = hass.states.get(IN1)
    assert (state.state, state.attributes[ATTR_ICON]) == ("off", "mdi:gate")
