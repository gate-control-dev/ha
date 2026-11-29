"""The config flow: setup, re-authentication and options (AC-16, AC-17)."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry
from steronix import (
    DeviceResult,
    SteronixAuthenticationError,
    SteronixConnectionError,
    SteronixRateLimitError,
    SteronixUnavailableError,
)

from custom_components.steronix.const import CONF_FALLBACK_INTERVAL, CONF_TOKEN, CONF_URL, DOMAIN

from .conftest import DEVICE_ID, DEVICE_JSON, TOKEN, URL, device, token_info

DEV_URL = "https://dev.evo-lab.cloud/api/integrations/v1"


async def test_user_creates_the_device(hass: HomeAssistant, patched: MagicMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert set(map(str, result["data_schema"].schema)) == {CONF_TOKEN, "advanced"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: f"  {TOKEN} "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Osiedle Nowa"
    assert result["data"] == {CONF_TOKEN: TOKEN, CONF_URL: URL}
    assert result["result"].unique_id == DEVICE_ID
    patched.assert_called_with(patched.call_args.args[0], TOKEN, base_url=URL)


async def test_advanced_section_picks_the_server(hass: HomeAssistant, patched: MagicMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: TOKEN, "advanced": {CONF_URL: DEV_URL}}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_URL] == DEV_URL


async def test_http_server_refused(hass: HomeAssistant, patched: MagicMock) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_TOKEN: TOKEN, "advanced": {CONF_URL: "http://dev.evo-lab.cloud/api"}},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_url"}


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (SteronixAuthenticationError(401), "invalid_auth"),
        (SteronixRateLimitError(429, retry_after=5), "too_many_requests"),
        (SteronixUnavailableError(503), "cannot_connect"),
        (SteronixConnectionError("down"), "cannot_connect"),
        (RuntimeError("bug"), "unknown"),
    ],
)
async def test_user_errors_then_recovers(
    hass: HomeAssistant, patched: MagicMock, client: MagicMock, error: Exception, key: str
) -> None:
    client.get_token.side_effect = error
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}

    client.get_token.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_same_device_twice(
    hass: HomeAssistant, patched: MagicMock, entry: MockConfigEntry
) -> None:
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_new_token_same_device(
    hass: HomeAssistant, setup: MockConfigEntry, client: MagicMock
) -> None:
    result = await setup.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    assert result["description_placeholders"] == {"name": "Osiedle Nowa"}

    client.get_token.side_effect = SteronixAuthenticationError(401)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "stx_old"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    client.get_token.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "stx_new"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert setup.data[CONF_TOKEN] == "stx_new"
    assert setup.data[CONF_URL] == URL


async def test_reauth_token_for_another_device(
    hass: HomeAssistant, setup: MockConfigEntry, client: MagicMock
) -> None:
    result = await setup.start_reauth_flow(hass)
    client.get_token.return_value = token_info("another-device")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "stx_other"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert setup.data[CONF_TOKEN] == TOKEN


async def test_options(hass: HomeAssistant, setup: MockConfigEntry) -> None:
    result = await hass.config_entries.options.async_init(setup.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert set(map(str, result["data_schema"].schema)) == {
        "relay_1_gate",
        "relay_2_gate",
        "input_1_gate",
        "input_1_closed",
        "input_2_gate",
        "input_2_closed",
        CONF_FALLBACK_INTERVAL,
    }
    options = {
        "relay_1_gate": "barrier",
        "relay_2_gate": "swing",
        "input_1_gate": "sliding",
        "input_1_closed": "open",
        "input_2_gate": "swing",
        "input_2_closed": "closed",
        CONF_FALLBACK_INTERVAL: 15.0,
    }
    result = await hass.config_entries.options.async_configure(result["flow_id"], options)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert setup.options == {**options, CONF_FALLBACK_INTERVAL: 15}


async def test_options_only_allowed_relays(
    hass: HomeAssistant, entry: MockConfigEntry, patched: MagicMock, client: MagicMock
) -> None:
    relays = [{"number": 1, "allowed": True}, {"number": 2, "allowed": False}]
    client.get_device.return_value = DeviceResult(device(relays=relays), '"1"')
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    keys = set(map(str, result["data_schema"].schema))
    assert "relay_1_gate" in keys
    assert "relay_2_gate" not in keys
    assert DEVICE_JSON["relays"][1]["allowed"] is True  # the shared sample is untouched
