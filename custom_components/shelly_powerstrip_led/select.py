"""Global LED mode selector."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.core import HomeAssistant

from . import ShellyPowerStripConfigEntry
from .const import LED_MODES
from .coordinator import ShellyPowerStripCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ShellyPowerStripConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the single global LED mode selector."""
    async_add_entities([ShellyLedModeSelect(entry.runtime_data)])


class ShellyLedModeSelect(
    CoordinatorEntity[ShellyPowerStripCoordinator], SelectEntity
):
    """Select the operating mode for all four PowerStrip LEDs."""

    entity_description = SelectEntityDescription(
        key="powerstrip_mode",
        translation_key="powerstrip_mode",
        icon="mdi:led-strip-variant",
    )
    _attr_has_entity_name = True

    def __init__(self, coordinator: ShellyPowerStripCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = (
            f"{coordinator.device_identifier}_{self.entity_description.key}"
        )
        self._attr_options = list(LED_MODES)
        self._attr_device_info = coordinator.device_info

    @property
    def current_option(self) -> str | None:
        """Return the device's current global LED mode."""
        config = self.coordinator.config
        return config["leds"]["mode"] if config else None

    @property
    def available(self) -> bool:
        """Report availability only while current device state is known."""
        return super().available and self.coordinator.config is not None

    async def async_select_option(self, option: str) -> None:
        """Apply a global LED mode to the device."""
        if option not in LED_MODES:
            raise ValueError(f"Unsupported LED mode: {option}")
        await self.coordinator.async_set_mode(option)