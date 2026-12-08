# Shelly PowerStrip Gen4 LED Control

A local Home Assistant custom integration for configuring the built-in LEDs on a Shelly PowerStrip Gen4. It does not control outlets or expose power and energy measurements.

## Installation

Copy `custom_components/shelly_powerstrip_led` into the `custom_components` directory of your Home Assistant configuration, then restart Home Assistant. Alternatively, install it with HACS as a custom repository of type **Integration**.

## Configuration

In Home Assistant, go to **Settings → Devices & services → Add integration**, search for **Shelly PowerStrip Gen4 LED Control**, and enter the device's IPv4 or IPv6 address. Hostnames are not accepted. The integration connects directly to `http://<address>/rpc` and requires no cloud account.

The device must be reachable over local HTTP RPC. HTTP authentication is not supported. The integration creates one global **LED mode** selector (`power`, `switch`, or `off`) and two shared color configuration lights: **All outlets ON Color** and **All outlets OFF Color**. The device firmware only accepts `switch:0` for LED color configuration, and those colors apply to all four outlets. The light entities are color controls for stored LED configuration; they do not represent outlet state. Their ON/OFF commands do not switch outlets or change the stored color.

Changes are sent as targeted `POWERSTRIP_UI.SetConfig` updates to `colors.switch:0` and then read back with `POWERSTRIP_UI.GetConfig`. Color writes contain only the ON/OFF branch and RGB value; device-managed brightness and unrelated settings are not included. Configuration is polled every 60 seconds to detect changes made outside Home Assistant.

## Development

Install test dependencies with `pip install -r requirements_test.txt`, then run `pytest`. Tests mock the Shelly RPC endpoint and do not require a physical device.