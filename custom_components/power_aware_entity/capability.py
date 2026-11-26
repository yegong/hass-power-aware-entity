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

LIGHT_COLOR_DESCRIPTOR_KEYS = frozenset(
    {
        "profile",
        "color_name",
        "color_temp_kelvin",
        "hs_color",
        "rgb_color",
        "rgbw_color",
        "rgbww_color",
        "xy_color",
        "white",
    }
)
LIGHT_COLOR_MODE_KEYS = {
    "color_temp": "color_temp_kelvin",
    "hs": "hs_color",
    "rgb": "rgb_color",
    "rgbw": "rgbw_color",
    "rgbww": "rgbww_color",
    "xy": "xy_color",
}


def _one_light_color_descriptor(
    values: Mapping[str, Any], controls: dict[str, Any]
) -> dict[str, Any]:
    """Keep one HA-exclusive color descriptor from a state snapshot."""

    descriptors = [key for key in LIGHT_COLOR_DESCRIPTOR_KEYS if key in controls]
    if len(descriptors) <= 1:
        return controls
    selected = LIGHT_COLOR_MODE_KEYS.get(str(values.get("color_mode", "")))
    if selected not in controls:
        selected = descriptors[0]
    return {
        key: value
        for key, value in controls.items()
        if key not in LIGHT_COLOR_DESCRIPTOR_KEYS or key == selected
    }


def filter_control_attributes(domain: str, values: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only public service controls for the selected domain."""

    allowed = LIGHT_CONTROL_KEYS if domain == "light" else FAN_CONTROL_KEYS
    controls = {
        key: value
        for key, value in values.items()
        if key in allowed and value is not None
    }
    return (
        _one_light_color_descriptor(values, controls) if domain == "light" else controls
    )


def restorable_attributes(domain: str, values: Mapping[str, Any]) -> dict[str, Any]:
    """Extract stable controls from a reported target state."""

    allowed = LIGHT_RESTORE_KEYS if domain == "light" else FAN_RESTORE_KEYS
    controls = {
        key: value
        for key, value in values.items()
        if key in allowed and value is not None
    }
    return (
        _one_light_color_descriptor(values, controls) if domain == "light" else controls
    )


def merge_control_attributes(
    domain: str,
    current: Mapping[str, Any],
    updates: Mapping[str, Any],
) -> dict[str, Any]:
    """Merge controls while replacing HA-exclusive Light color descriptors."""

    merged = dict(current)
    if domain == "light" and LIGHT_COLOR_DESCRIPTOR_KEYS.intersection(updates):
        for key in LIGHT_COLOR_DESCRIPTOR_KEYS:
            merged.pop(key, None)
    merged.update(updates)
    return merged
