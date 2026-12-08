"""Per-outlet ON and OFF LED color configuration lights."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ColorMode,
    LightEntity,
    LightEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import ShellyPowerStripConfigEntry
from .const import OUTLET_COUNT
from .coordinator import ShellyPowerStripCoordinator, shelly_to_ha_rgb


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ShellyPowerStripConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up eight color configuration light entities."""
    async_add_entities(
        ShellyLedColorLight(entry.runtime_data, outlet, state)
        for outlet in range(OUTLET_COUNT)
        for state in ("on", "off")
    )


class ShellyLedColorLight(
    CoordinatorEntity[ShellyPowerStripCoordinator], LightEntity
):
    """Expose one configured LED color through Home Assistant's RGB UI."""

    _attr_supported_color_modes = {ColorMode.RGB}

    def __init__(
        self, coordinator: ShellyPowerStripCoordinator, outlet: int, state: str
    ) -> None:
        description = LightEntityDescription(
            key=f"outlet_{outlet + 1}_{state}_color",
            translation_key=f"outlet_{outlet + 1}_{state}_color",
            icon="mdi:led-on" if state == "on" else "mdi:led-off",
        )
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = description.key
        self._outlet = outlet
        self._state = state
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        """Report unavailable when the device config cannot be confirmed."""
        return super().available and self.coordinator.config is not None

    @property
    def is_on(self) -> bool:
        """These entities represent stored colors, not physical outlet state."""
        return self.coordinator.config is not None

    @property
    def color_mode(self) -> ColorMode:
        """Return the native RGB color mode."""
        return ColorMode.RGB

    @property
    def rgb_color(self) -> tuple[int, int, int] | None:
        """Return the authoritative configured RGB value from the device."""
        config = self.coordinator.config
        if config is None:
            return None
        color_config = (
            config["leds"]["colors"]
            .get(f"switch:{self._outlet}", {})
            .get(self._state, {})
        )
        rgb = color_config.get("rgb")
        if rgb is None:
            return None
        return shelly_to_ha_rgb(rgb)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set this color if Home Assistant supplies an RGB value."""
        rgb = kwargs.get("rgb_color")
        if rgb is not None:
            await self.coordinator.async_set_color(
                self._outlet, self._state, tuple(rgb)
            )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Keep the stored configuration color; it is not an output toggle."""