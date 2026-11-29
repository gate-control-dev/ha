"""The coordinator: the device's state, kept current by long polling."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from steronix import (
    Device,
    DeviceWatcher,
    SteronixAuthenticationError,
    SteronixClient,
    SteronixError,
)

from .const import CONF_FALLBACK_INTERVAL, DEFAULT_FALLBACK_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

#: How long to wait before following the device again after an unexpected
#: error in the watch, in seconds.
RESTART_DELAY = 60

type SteronixConfigEntry = ConfigEntry[SteronixCoordinator]


class SteronixCoordinator(DataUpdateCoordinator[Device]):
    """Holds the device's last state.

    It is not polled on a timer: ``async_watch`` follows the device by long
    polling (``GET /device?wait=30``), with plain polling every
    ``fallback_interval`` seconds while long polling does not work, and pushes
    each new state to the entities.
    """

    config_entry: SteronixConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: SteronixConfigEntry, client: SteronixClient
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=None,
        )
        self.client = client
        self.fallback_interval: int = entry.options.get(
            CONF_FALLBACK_INTERVAL, DEFAULT_FALLBACK_INTERVAL
        )

    async def _async_update_data(self) -> Device:
        try:
            return (await self.client.get_device()).device
        except SteronixAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except SteronixError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err

    def watcher(self) -> DeviceWatcher:
        return DeviceWatcher(self.client, fallback_interval=self.fallback_interval)

    async def async_watch(self) -> None:
        """Follow the device until the entry unloads or the token stops working."""
        while True:
            try:
                async for update in self.watcher().updates():
                    if isinstance(update, SteronixError):
                        self.async_set_update_error(update)
                    else:
                        self.async_set_updated_data(update)
            except SteronixAuthenticationError as err:
                _LOGGER.info("The Steronix token no longer works; asking for a new one")
                self.async_set_update_error(err)
                self.config_entry.async_start_reauth(self.hass)
                return
            except Exception as err:
                _LOGGER.exception("Following the Steronix device failed; trying again soon")
                self.async_set_update_error(err)
            await asyncio.sleep(RESTART_DELAY)
