"""Shelly PowerStrip Gen4 LED configuration integration."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo

from .const import CONF_HOST, DOMAIN, PLATFORMS, UPDATE_INTERVAL
from .coordinator import ShellyPowerStripCoordinator, ShellyRpcClient

type ShellyPowerStripConfigEntry = ConfigEntry[ShellyPowerStripCoordinator]


async def async_setup_entry(
    hass: HomeAssistant, entry: ShellyPowerStripConfigEntry
) -> bool:
    """Set up a PowerStrip LED configuration entry."""
    client = ShellyRpcClient(hass, entry.data[CONF_HOST])
    host = entry.data[CONF_HOST]
    device_id = str(entry.unique_id).lower()
    url_host = f"[{host.replace('%', '%25')}]" if ":" in host else host
    device_info = DeviceInfo(
        identifiers={(DOMAIN, device_id)},
        manufacturer="Shelly",
        model=entry.data["model"],
        name=f"Shelly PowerStrip Gen4 {device_id}",
        sw_version=entry.data["firmware"],
        configuration_url=f"http://{url_host}",
    )
    coordinator = ShellyPowerStripCoordinator(hass, client, device_info)
    coordinator.update_interval = timedelta(seconds=UPDATE_INTERVAL)

    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: ShellyPowerStripConfigEntry
) -> bool:
    """Unload a PowerStrip LED configuration entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)