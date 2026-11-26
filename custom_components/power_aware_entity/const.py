"""Constants for the Power Aware Entity integration."""

from typing import Final

DOMAIN: Final = "power_aware_entity"

CONF_POWER_ENTITY_ID: Final = "power_entity_id"
CONF_TARGET_ENTITY_ID: Final = "target_entity_id"
CONF_STARTUP_TIMEOUT: Final = "startup_timeout"
CONF_DIAGNOSTIC_SENSOR_ENABLED: Final = "diagnostic_sensor_enabled"

DEFAULT_STARTUP_TIMEOUT: Final = 60
MIN_STARTUP_TIMEOUT: Final = 1
MAX_STARTUP_TIMEOUT: Final = 600
DEFAULT_DIAGNOSTIC_SENSOR_ENABLED: Final = False

SUPPORTED_TARGET_DOMAINS: Final = ("fan", "light")
PLATFORMS: Final = ("fan", "light", "sensor")

PROXY_UNIQUE_ID_SUFFIX: Final = ":proxy"
DIAGNOSTIC_UNIQUE_ID_SUFFIX: Final = ":diagnostic"
