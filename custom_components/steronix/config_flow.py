"""Config flow of the Steronix integration: paste a token."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from steronix import (
    DEFAULT_BASE_URL,
    Device,
    SteronixAuthenticationError,
    SteronixClient,
    SteronixError,
    SteronixRateLimitError,
    TokenInfo,
    check_base_url,
)

from .const import (
    CONF_FALLBACK_INTERVAL,
    CONF_TOKEN,
    CONF_URL,
    DEFAULT_CLOSED_MEANS,
    DEFAULT_FALLBACK_INTERVAL,
    DEFAULT_GATE_TYPE,
    DOMAIN,
    INPUTS,
    MAX_FALLBACK_INTERVAL,
    MIN_FALLBACK_INTERVAL,
    ClosedMeans,
    GateType,
    input_closed_key,
    input_gate_key,
    relay_gate_key,
)
from .coordinator import SteronixConfigEntry

_LOGGER = logging.getLogger(__name__)

TOKEN_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
URL_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.URL))
SECTION_ADVANCED = "advanced"


class SteronixConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a Steronix device with a token from the portal."""

    VERSION = 1

    async def _check(
        self, token: str, url: str
    ) -> tuple[TokenInfo, Device, None] | tuple[None, None, str]:
        """Read the token and its device; the error key when that fails."""
        try:
            check_base_url(url)
        except ValueError:
            return None, None, "invalid_url"
        client = SteronixClient(async_get_clientsession(self.hass), token, base_url=url)
        try:
            info = await client.get_token()
            device = (await client.get_device()).device
        except SteronixAuthenticationError:
            return None, None, "invalid_auth"
        except SteronixRateLimitError:
            return None, None, "too_many_requests"
        except SteronixError:
            return None, None, "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error while checking a Steronix token")
            return None, None, "unknown"
        return info, device, None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            url = user_input.get(SECTION_ADVANCED, {}).get(CONF_URL, DEFAULT_BASE_URL).strip()
            info, device, error = await self._check(token, url)
            if error is None and info is not None and device is not None:
                await self.async_set_unique_id(info.device_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=device.name or device.serial,
                    data={CONF_TOKEN: token, CONF_URL: url},
                )
            errors["base"] = error or "unknown"

        schema = vol.Schema(
            {
                vol.Required(CONF_TOKEN): TOKEN_SELECTOR,
                # The server: production unless told otherwise.
                vol.Optional(SECTION_ADVANCED): section(
                    vol.Schema({vol.Optional(CONF_URL, default=DEFAULT_BASE_URL): URL_SELECTOR}),
                    {"collapsed": True},
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The token stopped working: ask for a new one."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            token = user_input[CONF_TOKEN].strip()
            info, _, error = await self._check(token, entry.data.get(CONF_URL, DEFAULT_BASE_URL))
            if error is None and info is not None:
                await self.async_set_unique_id(info.device_id)
                # A token for another device is refused.
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                return self.async_update_reload_and_abort(entry, data_updates={CONF_TOKEN: token})
            errors["base"] = error or "unknown"
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_TOKEN): TOKEN_SELECTOR}),
            description_placeholders={"name": entry.title},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: SteronixConfigEntry) -> SteronixOptionsFlow:
        return SteronixOptionsFlow()


def _select(options: list[str], key: str) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(options=options, translation_key=key, mode=SelectSelectorMode.DROPDOWN)
    )


class SteronixOptionsFlow(OptionsFlow):
    """Gate type per relay and input, what a closed input means, the fallback interval."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            user_input[CONF_FALLBACK_INTERVAL] = int(user_input[CONF_FALLBACK_INTERVAL])
            return self.async_create_entry(data=user_input)

        entry: SteronixConfigEntry = self.config_entry
        device = entry.runtime_data.data
        gate = _select([t.value for t in GateType], "gate_type")
        closed = _select([m.value for m in ClosedMeans], "closed_means")
        schema: dict[Any, Any] = {}
        for relay in device.relays:
            if relay.allowed:
                schema[vol.Required(relay_gate_key(relay.number), default=DEFAULT_GATE_TYPE)] = gate
        for n in INPUTS:
            schema[vol.Required(input_gate_key(n), default=DEFAULT_GATE_TYPE)] = gate
            schema[vol.Required(input_closed_key(n), default=DEFAULT_CLOSED_MEANS)] = closed
        schema[vol.Required(CONF_FALLBACK_INTERVAL, default=DEFAULT_FALLBACK_INTERVAL)] = (
            NumberSelector(
                NumberSelectorConfig(
                    min=MIN_FALLBACK_INTERVAL,
                    max=MAX_FALLBACK_INTERVAL,
                    step=1,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement="s",
                )
            )
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(vol.Schema(schema), entry.options),
        )
