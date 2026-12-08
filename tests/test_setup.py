"""Tests for integration setup, entities, availability, and unload."""

from aioresponses import aioresponses
from homeassistant.const import CONF_HOST
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shelly_powerstrip_led.const import DOMAIN
from tests.test_coordinator import make_config


async def test_setup_creates_mac_qualified_entities_and_unloads(
    hass, enable_custom_integrations
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="aabbccddeeff",
        data={
            CONF_HOST: "192.0.2.11",
            "device_id": "shellypowerstripg4-aabbccddeeff",
            "mac": "AABBCCDDEEFF",
            "model": "PowerStrip Gen4",
            "firmware": "1.0.0",
        },
    )
    entry.add_to_hass(hass)

    with aioresponses() as mocked:
        mocked.post(
            "http://192.0.2.11/rpc",
            payload={"id": 1, "src": "shellypowerstripg4-aabbccddeeff", "result": make_config()},
            repeat=True,
        )
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    entry_entities = [
        entity
        for entity in registry.entities.values()
        if entity.config_entry_id == entry.entry_id
    ]
    assert len(entry_entities) == 3
    assert {entity.entity_id for entity in entry_entities} == {
        "select.shelly_powerstrip_gen4_aabbccddeeff_powerstrip_mode",
        "light.shelly_powerstrip_gen4_aabbccddeeff_led_when_on",
        "light.shelly_powerstrip_gen4_aabbccddeeff_led_when_off",
    }
    assert await hass.config_entries.async_unload(entry.entry_id)