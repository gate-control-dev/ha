"""Setup, unload, options and the watch that keeps the device current (AC-22)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from steronix import (
    SteronixAuthenticationError,
    SteronixConnectionError,
)

from custom_components.steronix.const import CONF_FALLBACK_INTERVAL
from custom_components.steronix.coordinator import SteronixCoordinator

from .conftest import FakeWatch, device

# Kept before the fixtures replace it.
REAL_WATCHER = SteronixCoordinator.watcher

ONLINE = "binary_sensor.osiedle_nowa_connectivity"
IN1 = "binary_sensor.osiedle_nowa_gate_closed"


async def test_setup_and_unload(hass: HomeAssistant, setup: MockConfigEntry) -> None:
    assert setup.state is ConfigEntryState.LOADED
    assert hass.states.get(ONLINE).state == STATE_ON
    assert await hass.config_entries.async_unload(setup.entry_id)
    assert setup.state is ConfigEntryState.NOT_LOADED


async def test_cannot_connect_retries_later(
    hass: HomeAssistant, entry: MockConfigEntry, patched: MagicMock, client: MagicMock
) -> None:
    client.get_device.side_effect = SteronixConnectionError("down")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_ended_token_at_setup_asks_for_a_new_one(
    hass: HomeAssistant, entry: MockConfigEntry, patched: MagicMock, client: MagicMock
) -> None:
    client.get_device.side_effect = SteronixAuthenticationError(401)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH]


async def test_watch_pushes_changes(
    hass: HomeAssistant, setup: MockConfigEntry, watch: FakeWatch
) -> None:
    assert hass.states.get(IN1).state == "off"  # active = closed contact = gate closed
    watch.push(device(inputs=[{"number": 1, "name": "Gate closed", "active": False}]))
    await hass.async_block_till_done()
    assert hass.states.get(IN1).state == "on"


async def test_watch_error_makes_entities_unavailable_until_back(
    hass: HomeAssistant, setup: MockConfigEntry, watch: FakeWatch
) -> None:
    watch.push(SteronixConnectionError("down"))
    await hass.async_block_till_done()
    assert hass.states.get(ONLINE).state == STATE_UNAVAILABLE
    watch.push(device())
    await hass.async_block_till_done()
    assert hass.states.get(ONLINE).state == STATE_ON


async def test_token_ended_while_watching_starts_reauth(
    hass: HomeAssistant, setup: MockConfigEntry, watch: FakeWatch
) -> None:
    watch.fail(SteronixAuthenticationError(401))
    await hass.async_block_till_done()
    assert hass.states.get(ONLINE).state == STATE_UNAVAILABLE
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH]
    assert watch.started == 1


async def test_unexpected_error_restarts_the_watch(
    hass: HomeAssistant, setup: MockConfigEntry, watch: FakeWatch
) -> None:
    with patch("custom_components.steronix.coordinator.RESTART_DELAY", 0):
        watch.fail(RuntimeError("bug"))
        await hass.async_block_till_done()
        assert hass.states.get(ONLINE).state == STATE_UNAVAILABLE
        watch.push(device())
        await hass.async_block_till_done()
    assert watch.started == 2
    assert hass.states.get(ONLINE).state == STATE_ON


async def test_options_apply_without_reload(
    hass: HomeAssistant, setup: MockConfigEntry, patched: MagicMock
) -> None:
    calls = patched.call_count
    hass.config_entries.async_update_entry(setup, options={"input_1_closed": "open"})
    await hass.async_block_till_done()
    assert hass.states.get(IN1).state == "on"
    assert patched.call_count == calls  # not set up again


async def test_new_interval_reloads(
    hass: HomeAssistant, setup: MockConfigEntry, patched: MagicMock, watch: FakeWatch
) -> None:
    calls = patched.call_count
    hass.config_entries.async_update_entry(setup, options={CONF_FALLBACK_INTERVAL: 30})
    await hass.async_block_till_done()
    assert patched.call_count == calls + 1
    assert setup.runtime_data.fallback_interval == 30
    assert setup.state is ConfigEntryState.LOADED


async def test_real_watcher_uses_the_interval(hass: HomeAssistant, setup: MockConfigEntry) -> None:
    watcher = REAL_WATCHER(setup.runtime_data)
    assert watcher._fallback_interval == 10
    assert watcher.long_polling
