"""Tests for PowerStrip LED RPC updates and color conversion."""

from __future__ import annotations

from copy import deepcopy

import pytest
from homeassistant.helpers.device_registry import DeviceInfo

from custom_components.shelly_powerstrip_led.const import DOMAIN
from custom_components.shelly_powerstrip_led.coordinator import (
    ShellyPowerStripCoordinator,
    ShellyRpcError,
    ha_to_shelly_rgb,
    shelly_to_ha_rgb,
    validate_led_config,
)
from custom_components.shelly_powerstrip_led.light import ShellyLedColorLight
from custom_components.shelly_powerstrip_led.select import ShellyLedModeSelect


def make_config() -> dict:
    return {
        "leds": {
            "mode": "power",
            "colors": {
                f"switch:{outlet}": {
                    "on": {"rgb": [outlet * 10, 20, 30], "brightness": 61},
                    "off": {"rgb": [40, 50, outlet * 10], "brightness": 27},
                }
                for outlet in range(4)
            },
            "power": {"brightness": 88},
        },
        "night_mode": {"enable": True, "brightness": 9},
        "controls": {"switch:0": {"in_mode": "momentary"}},
    }


class StubRpcClient:
    """In-memory Shelly RPC endpoint that applies only supplied config fields."""

    def __init__(self) -> None:
        self.config = make_config()
        self.calls: list[tuple[str, dict | None]] = []
        self.fail_reads = False
        self.fail_writes = False

    async def async_call(self, method: str, params: dict | None = None):
        self.calls.append((method, deepcopy(params)))
        if method == "POWERSTRIP_UI.GetConfig":
            if self.fail_reads:
                raise ShellyRpcError("device unavailable")
            return deepcopy(self.config)
        if method == "POWERSTRIP_UI.SetConfig":
            if self.fail_writes:
                raise ShellyRpcError("update rejected")
            self._merge(self.config, params["config"])
            return {"restart_required": False}
        raise AssertionError(f"Unexpected RPC method: {method}")

    @classmethod
    def _merge(cls, target: dict, patch: dict) -> None:
        for key, value in patch.items():
            if isinstance(value, dict) and isinstance(target.get(key), dict):
                cls._merge(target[key], value)
            else:
                target[key] = deepcopy(value)


def make_coordinator(
    hass, client: StubRpcClient, device_id: str = "aabbccddeeff"
) -> ShellyPowerStripCoordinator:
    device_info = DeviceInfo(
        identifiers={(DOMAIN, device_id)},
        manufacturer="Shelly",
        model="PowerStrip Gen4",
        name="Shelly PowerStrip Gen4",
    )
    return ShellyPowerStripCoordinator(hass, client, device_info)


def test_light_unique_ids_are_device_scoped(hass):
    first = ShellyLedColorLight(
        make_coordinator(hass, StubRpcClient(), "aabbccddeeff"), "on"
    )
    second = ShellyLedColorLight(
        make_coordinator(hass, StubRpcClient(), "112233445566"), "on"
    )

    assert first.unique_id == "aabbccddeeff_led_when_on"
    assert second.unique_id == "112233445566_led_when_on"
    assert first.unique_id != second.unique_id


def test_select_unique_ids_are_device_scoped(hass):
    first = ShellyLedModeSelect(make_coordinator(hass, StubRpcClient()))
    second = ShellyLedModeSelect(
        make_coordinator(hass, StubRpcClient(), "112233445566")
    )

    assert first.unique_id == "aabbccddeeff_powerstrip_mode"
    assert second.unique_id == "112233445566_powerstrip_mode"


@pytest.mark.parametrize(
    ("shelly", "ha"),
    [
        ([0, 0, 0], (0, 0, 0)),
        ([100, 0, 0], (255, 0, 0)),
        ([0, 100, 0], (0, 255, 0)),
        ([0, 0, 100], (0, 0, 255)),
        ([0.0, 0.0, 100.0], (0, 0, 255)),
        ([50, 25, 75], (128, 64, 191)),
    ],
)
def test_rgb_conversion(shelly, ha):
    assert shelly_to_ha_rgb(shelly) == ha
    assert ha_to_shelly_rgb(ha) == [
        round(channel * 100 / 255) for channel in ha
    ]


@pytest.mark.parametrize(
    "state",
    ("on", "off"),
)
async def test_set_shared_color_is_targeted_and_preserves_other_config(hass, state):
    client = StubRpcClient()
    coordinator = make_coordinator(hass, client)
    await coordinator.async_refresh()

    before = deepcopy(coordinator.config)
    await coordinator.async_set_color(state, (255, 128, 0))

    assert client.calls[1] == (
        "POWERSTRIP_UI.SetConfig",
        {
            "config": {
                "leds": {
                    "colors": {
                        "switch:0": {state: {"rgb": [100, 50, 0]}}
                    }
                }
            }
        },
    )
    assert client.config["leds"]["colors"]["switch:0"][state]["brightness"] == (
        before["leds"]["colors"]["switch:0"][state]["brightness"]
    )
    assert client.config["night_mode"] == before["night_mode"]
    assert client.config["controls"] == before["controls"]
    assert coordinator.config["leds"]["colors"]["switch:0"][state]["rgb"] == [
        100,
        50,
        0,
    ]


async def test_set_mode_is_global_and_triggers_refresh(hass):
    client = StubRpcClient()
    coordinator = make_coordinator(hass, client)
    await coordinator.async_refresh()

    await coordinator.async_set_mode("switch")

    assert client.calls[1] == (
        "POWERSTRIP_UI.SetConfig",
        {"config": {"leds": {"mode": "switch"}}},
    )
    assert client.calls[2][0] == "POWERSTRIP_UI.GetConfig"
    assert coordinator.config["leds"]["mode"] == "switch"


async def test_coordinator_hides_stale_data_and_recovers(hass):
    client = StubRpcClient()
    coordinator = make_coordinator(hass, client)
    await coordinator.async_refresh()
    assert coordinator.config is not None
    light = ShellyLedColorLight(coordinator, "on")
    assert light.available
    assert light.rgb_color == (0, 51, 77)

    client.fail_reads = True
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert coordinator.config is None
    assert not light.available
    assert light.rgb_color is None

    client.fail_reads = False
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.config is not None
    assert light.available
    assert light.rgb_color == (0, 51, 77)


async def test_failed_write_marks_configuration_unavailable(hass):
    client = StubRpcClient()
    coordinator = make_coordinator(hass, client)
    await coordinator.async_refresh()
    client.fail_writes = True

    with pytest.raises(ShellyRpcError):
        await coordinator.async_set_color("on", (10, 20, 30))

    assert coordinator.config is None
    client.fail_writes = False
    await coordinator.async_refresh()
    assert coordinator.config is not None


def test_invalid_led_config_is_rejected():
    with pytest.raises(ValueError):
        validate_led_config({"leds": {"mode": "power"}})
    with pytest.raises(ValueError):
        validate_led_config(
            {
                "leds": {
                    "mode": "power",
                    "colors": {"switch:0": {"on": {"rgb": [101, 0, 0]}}},
                }
            }
        )
    with pytest.raises(ValueError):
        validate_led_config(
            {"leds": {"mode": "power", "colors": {"switch:0": None}}}
        )


def test_config_accepts_shelly_decimal_rgb_channels():
    config = {
        "leds": {
            "mode": "switch",
            "colors": {
                "switch:0": {
                    "on": {"rgb": [0.0, 0.0, 100.0], "brightness": 100.0},
                    "off": {"rgb": [100.0, 0.0, 0.0], "brightness": 100.0},
                },
                "power": {"brightness": 100.0},
            },
        }
    }

    assert validate_led_config(config) is config


async def test_sparse_config_keeps_missing_colors_unknown_and_editable(hass):
    client = StubRpcClient()
    client.config = {
        "leds": {
            "mode": "power",
            "colors": {
                "switch:0": {
                    "on": {"rgb": [12, 34, 56], "brightness": 75},
                }
            },
        }
    }
    coordinator = make_coordinator(hass, client)
    await coordinator.async_refresh()

    missing_color = ShellyLedColorLight(coordinator, "off")
    assert missing_color.available
    assert missing_color.rgb_color is None

    await missing_color.async_turn_on(rgb_color=(255, 0, 0))

    assert client.calls[1] == (
        "POWERSTRIP_UI.SetConfig",
        {
            "config": {
                "leds": {
                    "colors": {"switch:0": {"off": {"rgb": [100, 0, 0]}}}
                }
            }
        },
    )
    assert missing_color.rgb_color == (255, 0, 0)