"""Tests for service attribute filtering."""

from custom_components.power_aware_entity.capability import (
    filter_control_attributes,
    merge_control_attributes,
    restorable_attributes,
)


def test_light_controls_reject_diagnostic_attributes() -> None:
    values = {
        "brightness": 100,
        "rgb_color": (1, 2, 3),
        "supported_color_modes": ["rgb"],
        "friendly_name": "Private name",
    }
    assert filter_control_attributes("light", values) == {
        "brightness": 100,
        "rgb_color": (1, 2, 3),
    }


def test_transient_light_controls_are_not_restored() -> None:
    values = {"brightness": 50, "flash": "short", "transition": 2}
    assert restorable_attributes("light", values) == {"brightness": 50}


def test_light_state_restores_only_descriptor_matching_color_mode() -> None:
    values = {
        "color_mode": "rgb",
        "rgb_color": (1, 2, 3),
        "hs_color": (10, 20),
        "xy_color": (0.1, 0.2),
        "brightness": 100,
    }
    assert restorable_attributes("light", values) == {
        "rgb_color": (1, 2, 3),
        "brightness": 100,
    }


def test_new_light_color_replaces_previous_descriptor() -> None:
    assert merge_control_attributes(
        "light",
        {"rgb_color": (1, 2, 3), "brightness": 100},
        {"color_temp_kelvin": 3000},
    ) == {"brightness": 100, "color_temp_kelvin": 3000}


def test_fan_controls() -> None:
    values = {
        "percentage": 35,
        "preset_mode": "sleep",
        "oscillating": True,
        "direction": "forward",
        "percentage_step": 5,
    }
    assert filter_control_attributes("fan", values) == {
        "percentage": 35,
        "preset_mode": "sleep",
        "oscillating": True,
        "direction": "forward",
    }
