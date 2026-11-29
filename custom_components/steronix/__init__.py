"""The Steronix integration: open the relays of a Steronix gate controller."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from steronix import DEFAULT_BASE_URL, SteronixClient

from .const import CONF_FALLBACK_INTERVAL, CONF_TOKEN, CONF_URL, DEFAULT_FALLBACK_INTERVAL
from .coordinator import SteronixConfigEntry, SteronixCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.BUTTON]


async def async_setup_entry(hass: HomeAssistant, entry: SteronixConfigEntry) -> bool:
    """Set up a Steronix device from a config entry."""
    client = SteronixClient(
        async_get_clientsession(hass),
        entry.data[CONF_TOKEN],
        base_url=entry.data.get(CONF_URL, DEFAULT_BASE_URL),
    )
    coordinator = SteronixCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(
        hass, coordinator.async_watch(), f"{entry.domain} watch {entry.entry_id}"
    )
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SteronixConfigEntry) -> bool:
    """Unload a config entry; its watch is cancelled with it."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_options_updated(hass: HomeAssistant, entry: SteronixConfigEntry) -> None:
    """Apply new options: icons and input meaning at once, the interval by reload."""
    coordinator = entry.runtime_data
    interval = entry.options.get(CONF_FALLBACK_INTERVAL, DEFAULT_FALLBACK_INTERVAL)
    if interval != coordinator.fallback_interval:
        await hass.config_entries.async_reload(entry.entry_id)
        return
    coordinator.async_update_listeners()
