"""Binary sensors: the device online, and its inputs as gate sensors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import UndefinedType

from .const import (
    DEFAULT_CLOSED_MEANS,
    DEFAULT_GATE_TYPE,
    GATE_ICONS,
    INPUTS,
    ClosedMeans,
    input_closed_key,
    input_gate_key,
)
from .coordinator import SteronixConfigEntry, SteronixCoordinator
from .entity import SteronixEntity, portal_name

# No limit: the coordinator does the reads.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SteronixConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([SteronixOnlineSensor(coordinator)])

    # An input appears once the device has reported it.
    added: set[int] = set()

    @callback
    def add_reported_inputs() -> None:
        new = [
            n
            for n in INPUTS
            if n not in added
            and (i := coordinator.data.input(n)) is not None
            and i.active is not None
        ]
        if new:
            added.update(new)
            async_add_entities(SteronixInputSensor(coordinator, n) for n in new)

    add_reported_inputs()
    entry.async_on_unload(coordinator.async_add_listener(add_reported_inputs))


class SteronixOnlineSensor(SteronixEntity, BinarySensorEntity):
    """Whether the device is connected to the cloud."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: SteronixCoordinator) -> None:
        super().__init__(coordinator, "online")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.online


class SteronixInputSensor(SteronixEntity, BinarySensorEntity):
    """An input as a gate sensor: on is open.

    The device reports an input active on a closed contact. By default a
    closed contact means the gate is closed; the options can turn that round.
    """

    _attr_device_class = BinarySensorDeviceClass.OPENING
    _attr_translation_key = "input"

    def __init__(self, coordinator: SteronixCoordinator, number: int) -> None:
        super().__init__(coordinator, f"input_{number}")
        self._number = number
        self._attr_translation_placeholders = {"number": str(number)}

    @property
    def name(self) -> str | UndefinedType | None:
        """The input's portal name; without one, "In N" in the user's language."""
        item = self.coordinator.data.input(self._number)
        name = portal_name(item.name) if item else None
        return name if name is not None else super().name

    @property
    def available(self) -> bool:
        item = self.coordinator.data.input(self._number)
        return (
            super().available
            and self.coordinator.data.online
            and item is not None
            and item.active is not None
        )

    @property
    def is_on(self) -> bool | None:
        item = self.coordinator.data.input(self._number)
        if item is None or item.active is None:
            return None
        closed_contact = item.active
        try:
            means = ClosedMeans(self._option(input_closed_key(self._number), DEFAULT_CLOSED_MEANS))
        except ValueError:
            means = DEFAULT_CLOSED_MEANS
        if means is ClosedMeans.GATE_OPEN:
            return closed_contact
        return not closed_contact

    @property
    def icon(self) -> str:
        closed_icon, open_icon = GATE_ICONS[
            self._gate_type(input_gate_key(self._number), DEFAULT_GATE_TYPE)
        ]
        return open_icon if self.is_on else closed_icon
