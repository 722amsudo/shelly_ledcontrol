"""Tests for the local JSON-RPC HTTP client."""

import asyncio

import pytest
from aioresponses import aioresponses

from custom_components.shelly_powerstrip_led.coordinator import (
    ShellyRpcClient,
    ShellyRpcError,
)


async def test_rpc_posts_json_and_returns_result(hass):
    with aioresponses() as mocked:
        mocked.post("http://192.0.2.20/rpc", payload={"id": 1, "result": {"ok": True}})
        result = await ShellyRpcClient(hass, "192.0.2.20").async_call(
            "POWERSTRIP_UI.SetConfig", {"config": {"leds": {"mode": "off"}}}
        )

    assert result == {"ok": True}
    request = mocked.requests[("POST", "http://192.0.2.20/rpc")][0]
    assert request.kwargs["json"] == {
        "id": 1,
        "method": "POWERSTRIP_UI.SetConfig",
        "params": {"config": {"leds": {"mode": "off"}}},
    }


@pytest.mark.parametrize(
    "response",
    [
        {"id": 1, "error": {"code": -1, "message": "Rejected"}},
        {"id": 1, "code": -1},
        {"not": "an RPC envelope"},
    ],
)
async def test_rpc_rejects_error_or_malformed_envelopes(hass, response):
    with aioresponses() as mocked:
        mocked.post("http://192.0.2.20/rpc", payload=response)
        with pytest.raises(ShellyRpcError):
            await ShellyRpcClient(hass, "192.0.2.20").async_call("Shelly.GetDeviceInfo")


async def test_rpc_rejects_non_json(hass):
    with aioresponses() as mocked:
        mocked.post("http://192.0.2.20/rpc", body="not json")
        with pytest.raises(ShellyRpcError):
            await ShellyRpcClient(hass, "192.0.2.20").async_call("Shelly.GetDeviceInfo")


async def test_rpc_timeout_is_reported(hass):
    with aioresponses() as mocked:
        mocked.post("http://192.0.2.20/rpc", exception=asyncio.TimeoutError())
        with pytest.raises(ShellyRpcError):
            await ShellyRpcClient(hass, "192.0.2.20").async_call("Shelly.GetDeviceInfo")


async def test_rpc_brackets_ipv6_endpoint(hass):
    with aioresponses() as mocked:
        mocked.post("http://[2001:db8::1]/rpc", payload={"id": 1, "result": {}})
        result = await ShellyRpcClient(hass, "2001:db8::1").async_call(
            "Shelly.GetDeviceInfo"
        )

    assert result == {}