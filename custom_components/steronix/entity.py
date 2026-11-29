"""The base entity of the Steronix integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, GateType
from .coordinator import SteronixCoordinator


class SteronixEntity(CoordinatorEntity[SteronixCoordinator]):
    """An entity of the one Steronix device a config entry is for."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SteronixCoordinator, key: str) -> None:
        super().__init__(coordinator)
        device = coordinator.data
        self._attr_unique_id = f"{device.id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device.id)},
            name=device.name or device.serial,
            manufacturer=MANUFACTURER,
            model=device.model_name,
            model_id=device.model,
            serial_number=device.serial,
            sw_version=device.firmware_version,
        )

    def _option(self, key: str, default: str) -> str:
        value = self.coordinator.config_entry.options.get(key, default)
        return str(value)

    def _gate_type(self, key: str, default: GateType) -> GateType:
        try:
            return GateType(self._option(key, default))
        except ValueError:
            return default


def portal_name(name: str | None) -> str | None:
    """The portal's name, or None when it has none."""
    if name is None:
        return None
    return name.strip() or None
