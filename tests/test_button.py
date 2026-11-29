"""Relay buttons: names, icons, availability, the actor and the errors (AC-16, AC-19, AC-20)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from homeassistant.auth.models import Credentials
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN
from homeassistant.components.button import SERVICE_PRESS
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import ATTR_ENTITY_ID, ATTR_FRIENDLY_NAME, ATTR_ICON, STATE_UNAVAILABLE
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockUser
from steronix import (
    Actor,
    ActorType,
    DeviceResult,
    SteronixAuthenticationError,
    SteronixConnectionError,
    SteronixDeviceOfflineError,
    SteronixError,
    SteronixNoAnswerError,
    SteronixRateLimitError,
    SteronixRelayBlockedError,
    SteronixRelayNotAllowedError,
    SteronixResponseError,
    SteronixUnavailableError,
)

from custom_components.steronix.const import DOMAIN

from .conftest import DEVICE_ID, FakeWatch, device

BRAMA = "button.osiedle_nowa_brama"
RELAY2 = "button.osiedle_nowa_relay_2"


async def press(hass: HomeAssistant, entity_id: str, context: Context | None = None) -> None:
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: entity_id}, blocking=True, context=context
    )


async def test_buttons_named_like_the_relays(hass: HomeAssistant, setup: MockConfigEntry) -> None:
    assert hass.states.get(BRAMA).attributes[ATTR_FRIENDLY_NAME] == "Osiedle Nowa Brama"
    # Unnamed on the portal: "Relay 2" in the user's language.
    assert hass.states.get(RELAY2).attributes[ATTR_FRIENDLY_NAME] == "Osiedle Nowa Relay 2"
    registry = er.async_get(hass)
    assert registry.async_get(BRAMA).unique_id == f"{DEVICE_ID}_relay_1"


async def test_only_allowed_relays_get_a_button(
    hass: HomeAssistant, entry: MockConfigEntry, patched: MagicMock, client: MagicMock
) -> None:
    client.get_device.return_value = DeviceResult(
        device(relays=[{"number": 1, "allowed": True}, {"number": 2, "allowed": False}]), '"1"'
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("button.osiedle_nowa_relay_1") is not None
    assert hass.states.get(RELAY2) is None


async def test_portal_rename_followed_unless_renamed_in_ha(
    hass: HomeAssistant, setup: MockConfigEntry, watch: FakeWatch
) -> None:
    registry = er.async_get(hass)
    registry.async_update_entity(RELAY2, name="My gate")
    await hass.async_block_till_done()
    watch.push(
        device(
            relays=[
                {"number": 1, "name": "Wjazd", "allowed": True},
                {"number": 2, "name": "Szlaban", "allowed": True},
            ]
        )
    )
    await hass.async_block_till_done()
    assert hass.states.get(BRAMA).attributes[ATTR_FRIENDLY_NAME] == "Osiedle Nowa Wjazd"
    assert hass.states.get(RELAY2).attributes[ATTR_FRIENDLY_NAME] == "My gate"


@pytest.mark.parametrize(
    ("gate", "icon"),
    [(None, "mdi:gate-open"), ("barrier", "mdi:boom-gate-up"), ("sliding", "mdi:gate-arrow-right")],
)
async def test_button_icon_is_the_open_icon_of_its_type(
    hass: HomeAssistant, setup: MockConfigEntry, gate: str | None, icon: str
) -> None:
    if gate:
        hass.config_entries.async_update_entry(setup, options={"relay_1_gate": gate})
        await hass.async_block_till_done()
    assert hass.states.get(BRAMA).attributes[ATTR_ICON] == icon


async def test_offline_device_buttons_unavailable(
    hass: HomeAssistant, setup: MockConfigEntry, watch: FakeWatch
) -> None:
    watch.push(device(online=False))
    await hass.async_block_till_done()
    assert hass.states.get(BRAMA).state == STATE_UNAVAILABLE
    watch.push(device())
    await hass.async_block_till_done()
    assert hass.states.get(BRAMA).state != STATE_UNAVAILABLE


async def test_press_by_a_user_sends_their_login(
    hass: HomeAssistant, setup: MockConfigEntry, client: MagicMock, hass_admin_user: MockUser
) -> None:
    hass_admin_user.name = "Ivan"
    hass_admin_user.credentials.append(
        Credentials(
            auth_provider_type="homeassistant",
            auth_provider_id=None,
            data={"username": "ivan@example.com"},
            is_new=False,
        )
    )
    await press(hass, BRAMA, Context(user_id=hass_admin_user.id))
    client.open_relay.assert_awaited_once_with(
        1,
        Actor(ActorType.USER, id=hass_admin_user.id, name="Ivan", login="ivan@example.com"),
    )


async def test_press_by_a_user_without_a_login(
    hass: HomeAssistant, setup: MockConfigEntry, client: MagicMock, hass_admin_user: MockUser
) -> None:
    hass_admin_user.name = "Ivan"
    await press(hass, RELAY2, Context(user_id=hass_admin_user.id))
    client.open_relay.assert_awaited_once_with(
        2, Actor(ActorType.USER, id=hass_admin_user.id, name="Ivan")
    )


async def test_press_by_an_automation(
    hass: HomeAssistant, setup: MockConfigEntry, client: MagicMock
) -> None:
    await press(hass, BRAMA)
    client.open_relay.assert_awaited_once_with(1, Actor.automation())


async def test_press_by_a_system_user_is_an_automation(
    hass: HomeAssistant, setup: MockConfigEntry, client: MagicMock
) -> None:
    system = await hass.auth.async_create_system_user("Supervisor", group_ids=["system-admin"])
    await press(hass, BRAMA, Context(user_id=system.id))
    client.open_relay.assert_awaited_once_with(1, Actor.automation())


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (SteronixDeviceOfflineError(409), "device_offline"),
        (SteronixRelayBlockedError(409), "relay_blocked"),
        (SteronixNoAnswerError(504), "no_answer"),
        (SteronixRateLimitError(429, retry_after=2), "rate_limited"),
        (SteronixRelayNotAllowedError(403), "relay_not_allowed"),
        (SteronixUnavailableError(503), "unavailable"),
        (SteronixConnectionError("down"), "cannot_connect"),
        (SteronixResponseError(500), "cannot_connect"),
    ],
)
async def test_press_errors_are_translated(
    hass: HomeAssistant,
    setup: MockConfigEntry,
    client: MagicMock,
    error: SteronixError,
    key: str,
) -> None:
    client.open_relay.side_effect = error
    with pytest.raises(HomeAssistantError) as info:
        await press(hass, BRAMA)
    assert info.value.translation_key == key
    assert client.open_relay.await_count == 1  # never retried


async def test_rate_limit_says_when(
    hass: HomeAssistant, setup: MockConfigEntry, client: MagicMock
) -> None:
    await async_get_translations(hass, "en", "exceptions", {DOMAIN})
    client.open_relay.side_effect = SteronixRateLimitError(429, retry_after=2)
    with pytest.raises(HomeAssistantError) as info:
        await press(hass, BRAMA)
    assert info.value.translation_placeholders["seconds"] == "2"
    assert str(info.value) == "Too many opens. Try again in 2 s"


async def test_press_with_an_ended_token_asks_for_a_new_one(
    hass: HomeAssistant, setup: MockConfigEntry, client: MagicMock
) -> None:
    client.open_relay.side_effect = SteronixAuthenticationError(401)
    with pytest.raises(HomeAssistantError) as info:
        await press(hass, BRAMA)
    assert info.value.translation_key == "auth_failed"
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH]
