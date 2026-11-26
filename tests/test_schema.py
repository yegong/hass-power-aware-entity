"""Tests for deterministic identifiers."""

import pytest

from custom_components.power_aware_entity.schema import (
    diagnostic_entity_id,
    proxy_entity_id,
    split_entity_id,
)


def test_generated_entity_ids() -> None:
    assert proxy_entity_id("light.desk") == "light.desk_power_aware"
    assert diagnostic_entity_id("fan.office") == (
        "sensor.office_power_aware_diagnostics"
    )


def test_invalid_entity_id() -> None:
    with pytest.raises(ValueError):
        split_entity_id("not_an_entity")


def test_generated_id_length_is_bounded() -> None:
    with pytest.raises(ValueError):
        proxy_entity_id(f"light.{'x' * 250}")
