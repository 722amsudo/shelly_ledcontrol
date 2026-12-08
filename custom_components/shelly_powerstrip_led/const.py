"""Constants for the Shelly PowerStrip LED integration."""

from homeassistant.const import Platform

DOMAIN = "shelly_powerstrip_led"
CONF_HOST = "host"

PLATFORMS = (Platform.SELECT, Platform.LIGHT)
UPDATE_INTERVAL = 60

RPC_PATH = "/rpc"
MODE_POWER = "power"
MODE_SWITCH = "switch"
MODE_OFF = "off"
LED_MODES = (MODE_POWER, MODE_SWITCH, MODE_OFF)
OUTLET_COUNT = 4
RGB_MAX_SHELLY = 100
RGB_MAX_HA = 255