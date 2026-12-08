"""Config flow for Shelly PowerStrip Gen4 LED control."""

from __future__ import annotations

import logging
from ipaddress import ip_address
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN
from .coordinator import (
    ShellyRpcClient,
    ShellyRpcError,
    validate_led_config,
)

_LOGGER = logging.getLogger(__name__)


class ShellyPowerStripConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a user-configured PowerStrip device."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Ask for an IP address and verify the device locally."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                address = ip_address(user_input[CONF_HOST])
            except ValueError:
                errors[CONF_HOST] = "invalid_ip"
            else:
                host = str(address)
                client = ShellyRpcClient(self.hass, host)
                try:
                    device_info = await client.async_call("Shelly.GetDeviceInfo")
                    if not _is_powerstrip_gen4(device_info):
                        errors["base"] = "unsupported_device"
                    else:
                        led_config = await client.async_call("POWERSTRIP_UI.GetConfig")
                        validate_led_config(led_config)
                        unique_id = str(
                            device_info.get("mac") or device_info.get("id") or ""
                        ).lower()
                        if not unique_id:
                            errors["base"] = "invalid_response"
                        else:
                            await self.async_set_unique_id(unique_id)
                            self._abort_if_unique_id_configured()
                            return self.async_create_entry(
                                title="Shelly PowerStrip Gen4",
                                data={
                                    CONF_HOST: host,
                                    "device_id": device_info.get("id", unique_id),
                                    "mac": device_info.get("mac", unique_id),
                                    "model": device_info.get("model", "PowerStrip Gen4"),
                                    "firmware": device_info.get("ver")
                                    or device_info.get("fw_id", ""),
                                },
                            )
                except ShellyRpcError as err:
                    _LOGGER.warning(
                        "Shelly PowerStrip setup RPC failed: %s", err, exc_info=True
                    )
                    errors["base"] = "cannot_connect"
                except (AttributeError, TypeError, ValueError) as err:
                    _LOGGER.exception(
                        "Shelly PowerStrip returned an invalid setup response: %s", err
                    )
                    errors["base"] = "invalid_response"

        schema = vol.Schema({vol.Required(CONF_HOST): cv.string})
        return self.async_show_form(
            step_id="user", data_schema=schema, errors=errors
        )


def _is_powerstrip_gen4(device_info: Any) -> bool:
    """Return whether Shelly.GetDeviceInfo identifies the requested product."""
    if not isinstance(device_info, dict) or device_info.get("gen") != 4:
        return False
    app = device_info.get("app", "")
    model = device_info.get("model", "")
    return any(
        "powerstrip" in value.lower()
        for value in (app, model)
        if isinstance(value, str)
    )