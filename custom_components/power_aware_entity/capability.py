"""Control-field allowlists for supported target domains."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

LIGHT_CONTROL_KEYS = frozenset(
    {
        "brightness",
        "brightness_pct",
        "color_name",
        "color_temp_kelvin",
        "effect",
        "flash",
        "hs_color",
        "profile",
        "rgb_color",
        "rgbw_color",
        "rgbww_color",
        "transition",
        "white",
        "xy_color",
    }
)
FAN_CONTROL_KEYS = frozenset({"percentage", "preset_mode", "direction", "oscillating"})

LIGHT_RESTORE_KEYS = LIGHT_CONTROL_KEYS - {
    "brightness_pct",
    "color_name",
    "flash",
    "profile",
    "transition",
    "white",
}
FAN_RESTORE_KEYS = FAN_CONTROL_KEYS


def filter_control_attributes(domain: str, values: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only public service controls for the selected domain."""

    allowed = LIGHT_CONTROL_KEYS if domain == "light" else FAN_CONTROL_KEYS
    return {
        key: value
        for key, value in values.items()
        if key in allowed and value is not None
    }


def restorable_attributes(domain: str, values: Mapping[str, Any]) -> dict[str, Any]:
    """Extract stable controls from a reported target state."""

    allowed = LIGHT_RESTORE_KEYS if domain == "light" else FAN_RESTORE_KEYS
    return {
        key: value
        for key, value in values.items()
        if key in allowed and value is not None
    }
