"""Shelly RPC client and LED configuration coordinator."""

from __future__ import annotations

import asyncio
import json
import logging
import math
from datetime import timedelta
from ipaddress import IPv4Address, IPv6Address, ip_address
from typing import Any

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

from .const import (
    DOMAIN,
    LED_MODES,
    OUTLET_COUNT,
    RGB_MAX_HA,
    RGB_MAX_SHELLY,
    RPC_PATH,
)

_LOGGER = logging.getLogger(__name__)


class ShellyRpcError(Exception):
    """Raised when Shelly RPC cannot complete successfully."""


class ShellyRpcClient:
    """Asynchronous client for a Shelly local RPC endpoint."""

    def __init__(self, hass: HomeAssistant, host: str) -> None:
        address = ip_address(host)
        if isinstance(address, IPv6Address):
            authority = f"[{address.compressed.replace('%', '%25')}]"
        else:
            authority = str(IPv4Address(address))
        self._url = f"http://{authority}{RPC_PATH}"
        self._session = async_get_clientsession(hass)

    async def async_call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        """Call a Shelly RPC method and return its result."""
        payload: dict[str, Any] = {"id": 1, "method": method}
        if params is not None:
            payload["params"] = params

        try:
            async with self._session.post(self._url, json=payload, timeout=10) as response:
                response.raise_for_status()
                body = await response.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, json.JSONDecodeError) as err:
            raise ShellyRpcError("Shelly RPC request failed") from err
        except (ValueError, TypeError) as err:
            raise ShellyRpcError("Shelly returned an invalid RPC response") from err

        if not isinstance(body, dict):
            raise ShellyRpcError("Shelly returned an invalid RPC response")
        if body.get("error") is not None or (
            isinstance(body.get("code"), int) and body["code"] != 0
        ):
            error = body.get("error", body)
            raise ShellyRpcError(f"Shelly RPC error: {error}")
        if "result" not in body:
            raise ShellyRpcError("Shelly RPC response is missing its result")
        return body["result"]


def shelly_to_ha_rgb(
    rgb: list[int | float] | tuple[int | float, int | float, int | float],
) -> tuple[int, int, int]:
    """Convert Shelly RGB channels (0-100) to Home Assistant (0-255)."""
    return tuple(
        max(0, min(RGB_MAX_HA, math.floor(channel * RGB_MAX_HA / RGB_MAX_SHELLY + 0.5)))
        for channel in rgb
    )


def ha_to_shelly_rgb(rgb: list[int] | tuple[int, int, int]) -> list[int]:
    """Convert Home Assistant RGB channels (0-255) to Shelly (0-100)."""
    return [
        max(0, min(RGB_MAX_SHELLY, math.floor(channel * RGB_MAX_SHELLY / RGB_MAX_HA + 0.5)))
        for channel in rgb
    ]


def _validate_rgb(rgb: Any, path: str) -> list[int | float]:
    if (
        not isinstance(rgb, list)
        or len(rgb) != 3
        or any(
            type(channel) not in (int, float)
            or not math.isfinite(channel)
            or not 0 <= channel <= RGB_MAX_SHELLY
            for channel in rgb
        )
    ):
        raise ValueError(
            f"Invalid Shelly RGB value at {path}: {rgb!r}; "
            "expected three finite numeric channels from 0 to 100"
        )
    return rgb


def validate_led_config(config: Any) -> dict[str, Any]:
    """Validate the configuration fields used by this integration."""
    try:
        leds = config["leds"]
        if not isinstance(leds, dict) or leds.get("mode") not in LED_MODES:
            raise ValueError("Invalid LED mode")
        colors = leds["colors"]
        if not isinstance(colors, dict):
            raise ValueError("Missing LED colors")
        for outlet in range(OUTLET_COUNT):
            outlet_key = f"switch:{outlet}"
            if outlet_key not in colors:
                continue
            color_config = colors[outlet_key]
            if not isinstance(color_config, dict):
                raise ValueError("Invalid outlet LED colors")
            for state in ("on", "off"):
                if state not in color_config:
                    continue
                state_config = color_config[state]
                if not isinstance(state_config, dict):
                    raise ValueError("Invalid outlet LED color state")
                if "rgb" in state_config:
                    _validate_rgb(state_config["rgb"], f"switch:{outlet}.{state}.rgb")
        return config
    except (KeyError, TypeError) as err:
        raise ValueError("Incomplete PowerStrip LED configuration") from err


class ShellyPowerStripCoordinator(DataUpdateCoordinator[dict[str, Any] | None]):
    """Coordinate device LED configuration and targeted configuration writes."""

    def __init__(
        self, hass: HomeAssistant, client: ShellyRpcClient, device_info: DeviceInfo
    ) -> None:
        super().__init__(
            hass,
            logger=_LOGGER,
            name="Shelly PowerStrip LED configuration",
            update_interval=timedelta(seconds=60),
        )
        self.client = client
        self.device_info = device_info
        self._write_lock = asyncio.Lock()

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            config = await self.client.async_call("POWERSTRIP_UI.GetConfig")
            return validate_led_config(config)
        except (ShellyRpcError, ValueError) as err:
            _LOGGER.warning(
                "Failed to retrieve valid Shelly PowerStrip LED configuration: %s",
                err,
                exc_info=True,
            )
            raise UpdateFailed(str(err)) from err

    async def async_set_mode(self, mode: str) -> None:
        """Set the global LED mode without changing other settings."""
        if mode not in LED_MODES:
            raise ValueError(f"Unsupported LED mode: {mode}")
        await self._async_set_config({"leds": {"mode": mode}})

    async def async_set_color(self, state: str, rgb: tuple[int, int, int]) -> None:
        """Set the shared color for all outlets while preserving other config."""
        if state not in ("on", "off"):
            raise ValueError("Invalid shared outlet color target")
        await self._async_set_config(
            {
                "leds": {
                    "colors": {
                        "switch:0": {
                            state: {"rgb": ha_to_shelly_rgb(rgb)}
                        }
                    }
                }
            }
        )

    async def _async_set_config(self, config: dict[str, Any]) -> None:
        async with self._write_lock:
            try:
                await self.client.async_call("POWERSTRIP_UI.SetConfig", {"config": config})
            except ShellyRpcError:
                self.async_set_updated_data(None)
                raise
            await self.async_refresh()

    @property
    def config(self) -> dict[str, Any] | None:
        """Return the latest validated configuration, if available."""
        return self.data if self.last_update_success else None

    @property
    def device_identifier(self) -> str:
        """Return this device's stable integration identifier."""
        return next(
            identifier
            for domain, identifier in self.device_info["identifiers"]
            if domain == DOMAIN
        )