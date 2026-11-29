"""Fixtures: a Steronix client whose answers a test sets, and a watch it drives."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from steronix import Device, DeviceResult, SteronixError, TokenInfo

from custom_components.steronix.const import CONF_TOKEN, CONF_URL, DOMAIN

TOKEN = "stx_" + "a" * 64
URL = "https://evo-lab.cloud/api/integrations/v1"
DEVICE_ID = "fa5fd3ae-4d2e-4d58-b5e5-19ed5497680f"

DEVICE_JSON: dict[str, Any] = {
    "id": DEVICE_ID,
    "serial": "310000001",
    "name": "Osiedle Nowa",
    "model": "310",
    "modelName": "Steronix Pro",
    "firmwareVersion": "2.11.1",
    "online": True,
    "lastSeenAt": "2026-11-29T19:17:55.624068Z",
    "relays": [
        {"number": 1, "name": "Brama", "allowed": True},
        {"number": 2, "allowed": True},
    ],
    "inputs": [
        {"number": 1, "name": "Gate closed", "active": True},
        {"number": 2, "active": False},
    ],
}


def device(**changes: Any) -> Device:
    return Device.from_json({**DEVICE_JSON, **changes})


def token_info(device_id: str = DEVICE_ID) -> TokenInfo:
    return TokenInfo.from_json(
        {
            "id": "01a228bb-adfe-74a3-9dfa-3dadd9558c88",
            "name": "HA Dom",
            "kind": "home_assistant",
            "deviceId": device_id,
            "relays": [1, 2],
        }
    )


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components/ in every test."""


class FakeWatch:
    """The watch the coordinator runs; a test says what it yields or raises."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[tuple[bool, Any]] = asyncio.Queue()
        self.started = 0

    def watcher(self) -> FakeWatch:
        self.started += 1
        return self

    async def updates(self) -> AsyncIterator[Device | SteronixError]:
        while True:
            raise_it, item = await self.queue.get()
            if raise_it:
                raise item
            yield item

    def push(self, item: Device | SteronixError) -> None:
        """Yield a new state, or an error the watch keeps going after."""
        self.queue.put_nowait((False, item))

    def fail(self, err: BaseException) -> None:
        """Raise ``err`` from the watch."""
        self.queue.put_nowait((True, err))


@pytest.fixture
def client() -> MagicMock:
    """The SteronixClient everywhere in the integration."""
    mock = MagicMock()
    mock.get_token = AsyncMock(return_value=token_info())
    mock.get_device = AsyncMock(return_value=DeviceResult(device(), '"1"'))
    mock.open_relay = AsyncMock()
    return mock


@pytest.fixture
def watch() -> FakeWatch:
    return FakeWatch()


@pytest.fixture
def patched(client: MagicMock, watch: FakeWatch) -> Generator[MagicMock]:
    with (
        patch("custom_components.steronix.SteronixClient", return_value=client) as cls,
        patch("custom_components.steronix.config_flow.SteronixClient", return_value=client),
        patch(
            "custom_components.steronix.coordinator.SteronixCoordinator.watcher",
            lambda self: watch.watcher(),
        ),
    ):
        yield cls


@pytest.fixture
def entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Osiedle Nowa",
        unique_id=DEVICE_ID,
        data={CONF_TOKEN: TOKEN, CONF_URL: URL},
    )


@pytest.fixture
async def setup(hass: HomeAssistant, entry: MockConfigEntry, patched: MagicMock) -> MockConfigEntry:
    """A loaded entry."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
