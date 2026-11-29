"""A button per relay the token may open."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import UndefinedType

from steronix import (
    Actor,
    ActorType,
    SteronixAuthenticationError,
    SteronixDeviceOfflineError,
    SteronixError,
    SteronixNoAnswerError,
    SteronixRateLimitError,
    SteronixRelayBlockedError,
    SteronixRelayNotAllowedError,
    SteronixUnavailableError,
)
from steronix.const import ACTOR_FIELD_MAX

from .const import DEFAULT_GATE_TYPE, DOMAIN, GATE_ICONS, relay_gate_key
from .coordinator import SteronixConfigEntry, SteronixCoordinator
from .entity import SteronixEntity, portal_name

# No limit: the coordinator does the reads, and each press is its own open.
PARALLEL_UPDATES = 0

#: Error → translation key of the error Home Assistant shows.
_ERRORS: tuple[tuple[type[SteronixError], str], ...] = (
    (SteronixDeviceOfflineError, "device_offline"),
    (SteronixRelayBlockedError, "relay_blocked"),
    (SteronixNoAnswerError, "no_answer"),
    (SteronixRateLimitError, "rate_limited"),
    (SteronixRelayNotAllowedError, "relay_not_allowed"),
    (SteronixUnavailableError, "unavailable"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteronixConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        SteronixRelayButton(coordinator, relay.number)
        for relay in coordinator.data.relays
        if relay.allowed
    )


class SteronixRelayButton(SteronixEntity, ButtonEntity):
    """Opens one relay. The actor is the Home Assistant user who pressed it."""

    _attr_translation_key = "relay"

    def __init__(self, coordinator: SteronixCoordinator, number: int) -> None:
        super().__init__(coordinator, f"relay_{number}")
        self._number = number
        self._attr_translation_placeholders = {"number": str(number)}

    @property
    def name(self) -> str | UndefinedType | None:
        """The relay's portal name; without one, "Relay N" in the user's language.

        A name set in Home Assistant wins over both.
        """
        relay = self.coordinator.data.relay(self._number)
        name = portal_name(relay.name) if relay else None
        return name if name is not None else super().name

    @property
    def available(self) -> bool:
        relay = self.coordinator.data.relay(self._number)
        return (
            super().available
            and self.coordinator.data.online
            and relay is not None
            and relay.allowed
        )

    @property
    def icon(self) -> str:
        gate = self._gate_type(relay_gate_key(self._number), DEFAULT_GATE_TYPE)
        return GATE_ICONS[gate][1]

    async def async_press(self) -> None:
        actor = await self._actor()
        try:
            await self.coordinator.client.open_relay(self._number, actor)
        except SteronixAuthenticationError as err:
            self.coordinator.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except SteronixError as err:
            key = next((k for cls, k in _ERRORS if isinstance(err, cls)), "cannot_connect")
            placeholders = {"error": str(err)}
            if isinstance(err, SteronixRateLimitError):
                placeholders["seconds"] = str(round(err.retry_after or 0))
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=key,
                translation_placeholders=placeholders,
            ) from err

    async def _actor(self) -> Actor:
        """Who pressed: the Home Assistant user, else an automation."""
        user_id = self._context.user_id if self._context else None
        user = await self.hass.auth.async_get_user(user_id) if user_id else None
        if user is None or user.system_generated:
            return Actor.automation()
        login = next(
            (
                c.data.get("username")
                for c in user.credentials
                if c.auth_provider_type == "homeassistant"
            ),
            None,
        )
        return Actor(
            ActorType.USER,
            id=user.id[:ACTOR_FIELD_MAX],
            name=(user.name or "")[:ACTOR_FIELD_MAX] or None,
            login=login[:ACTOR_FIELD_MAX] if isinstance(login, str) else None,
        )
