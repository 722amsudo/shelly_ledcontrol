"""Tests for the Shelly PowerStrip config flow."""

from __future__ import annotations

import asyncio

from aioresponses import aioresponses

from custom_components.shelly_powerstrip_led.const import DOMAIN
from tests.test_coordinator import make_config

RPC_URL = "http://192.0.2.10/rpc"


def rpc_result(result):
    return {"id": 1, "src": "shellypowerstripg4-aabbccddeeff", "result": result}


def device_info(**overrides):
    data = {
        "id": "shellypowerstripg4-aabbccddeeff",
        "mac": "AABBCCDDEEFF",
        "model": "PowerStrip Gen4",
        "app": "PowerStripG4",
        "gen": 4,
        "ver": "1.0.0",
    }
    data.update(overrides)
    return data


async def test_config_flow_success(hass, enable_custom_integrations):
    with aioresponses() as mocked:
        mocked.post(RPC_URL, payload=rpc_result(device_info()))
        mocked.post(RPC_URL, payload=rpc_result(make_config()))
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data={"host": "192.0.2.10"}
        )

    assert result["type"] == "create_entry"
    assert result["title"] == "Shelly PowerStrip Gen4"
    assert result["data"]["host"] == "192.0.2.10"
    assert result["result"].unique_id == "aabbccddeeff"


async def test_config_flow_accepts_sparse_documented_colors(
    hass, enable_custom_integrations
):
    sparse_config = {
        "leds": {
            "mode": "power",
            "colors": {
                "switch:0": {
                    "on": {"rgb": [0, 100, 0], "brightness": 100},
                    "off": {"rgb": [100, 0, 0], "brightness": 100},
                }
            },
        }
    }
    with aioresponses() as mocked:
        mocked.post(RPC_URL, payload=rpc_result(device_info()))
        mocked.post(RPC_URL, payload=rpc_result(sparse_config))
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": "user"}, data={"host": "192.0.2.10"}
        )

    assert result["type"] == "create_entry"


async def test_config_flow_rejects_non_ip(hass, enable_custom_integrations):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "powerstrip.local"}
    )

    assert result["type"] == "form"
    assert result["errors"] == {"host": "invalid_ip"}


async def test_config_flow_reports_unreachable_device(hass, enable_custom_integrations):
    with aioresponses() as mocked:
        mocked.post(RPC_URL, exception=asyncio.TimeoutError())
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": "user"},
            data={"host": "192.0.2.10"},
        )

    assert result["type"] == "form"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_config_flow_rejects_other_shelly_models(
    hass, enable_custom_integrations
):
    with aioresponses() as mocked:
        mocked.post(RPC_URL, payload=rpc_result(device_info(app="Plus1", gen=2)))
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": "user"},
            data={"host": "192.0.2.10"},
        )

    assert result["type"] == "form"
    assert result["errors"] == {"base": "unsupported_device"}