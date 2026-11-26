"""Home Assistant lifecycle tests, skipped when HA test support is absent."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.components.fan import FanEntityFeature
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.power_aware_entity.const import (
    CONF_DIAGNOSTIC_SENSOR_ENABLED,
    CONF_POWER_ENTITY_ID,
    CONF_STARTUP_TIMEOUT,
    CONF_TARGET_ENTITY_ID,
    DOMAIN,
)

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):
    """Allow loading the repository integration."""


async def _setup(hass, *, diagnostics: bool = True, timeout: int = 60):
    calls: list[tuple[str, str, dict]] = []

    async def record(call):
        calls.append((call.domain, call.service, dict(call.data)))
        if call.domain == "switch":
            hass.states.async_set(
                "switch.lamp_power",
                STATE_ON if call.service == "turn_on" else STATE_OFF,
            )

    hass.services.async_register("switch", "turn_on", record)
    hass.services.async_register("switch", "turn_off", record)
    hass.services.async_register("light", "turn_on", record)
    hass.states.async_set("switch.lamp_power", STATE_OFF)
    hass.states.async_set(
        "light.lamp",
        STATE_UNAVAILABLE,
        {"supported_color_modes": ["brightness"]},
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Lamp",
        unique_id="light.lamp",
        data={
            CONF_POWER_ENTITY_ID: "switch.lamp_power",
            CONF_TARGET_ENTITY_ID: "light.lamp",
            CONF_STARTUP_TIMEOUT: timeout,
            CONF_DIAGNOSTIC_SENSOR_ENABLED: diagnostics,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry, calls


async def _setup_fan(hass):
    calls: list[tuple[str, str, dict]] = []

    async def record(call):
        calls.append((call.domain, call.service, dict(call.data)))
        if call.domain == "switch":
            hass.states.async_set(
                "switch.fan_power",
                STATE_ON if call.service == "turn_on" else STATE_OFF,
            )

    hass.services.async_register("switch", "turn_on", record)
    hass.services.async_register("switch", "turn_off", record)
    hass.states.async_set("switch.fan_power", STATE_OFF)
    hass.states.async_set(
        "fan.target",
        STATE_UNAVAILABLE,
        {
            "supported_features": int(
                FanEntityFeature.SET_SPEED
                | FanEntityFeature.PRESET_MODE
                | FanEntityFeature.OSCILLATE
            ),
            "preset_modes": ["sleep"],
            "percentage_step": 5,
        },
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Fan",
        unique_id="fan.target",
        data={
            CONF_POWER_ENTITY_ID: "switch.fan_power",
            CONF_TARGET_ENTITY_ID: "fan.target",
            CONF_STARTUP_TIMEOUT: 60,
            CONF_DIAGNOSTIC_SENSOR_ENABLED: False,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry, calls


async def test_turn_on_waits_then_applies_latest_light_state(hass) -> None:
    entry, calls = await _setup(hass)

    await hass.services.async_call(
        "light",
        "turn_on",
        {"entity_id": "light.lamp_power_aware", "brightness": 123},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert ("switch", "turn_on", {"entity_id": "switch.lamp_power"}) in calls
    assert hass.states.get("sensor.lamp_power_aware_diagnostics").state == "starting"

    with patch(
        "homeassistant.core.ServiceRegistry.async_call", new_callable=AsyncMock
    ) as service:
        hass.states.async_set(
            "light.lamp",
            STATE_OFF,
            {"supported_color_modes": ["brightness"]},
        )
        await hass.async_block_till_done()
        assert service.await_args.args[:3] == (
            "light",
            "turn_on",
            {"entity_id": "light.lamp", "brightness": 123},
        )
    assert hass.states.get("sensor.lamp_power_aware_diagnostics").state == "ready"
    assert entry.runtime_data.controller.state.desired.attributes == {"brightness": 123}


async def test_timeout_fault_and_late_recovery(hass) -> None:
    _entry, _calls = await _setup(hass, timeout=5)
    await hass.services.async_call(
        "light",
        "turn_on",
        {"entity_id": "light.lamp_power_aware", "brightness": 77},
        blocking=True,
    )
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()

    proxy = hass.states.get("light.lamp_power_aware")
    diagnostic = hass.states.get("sensor.lamp_power_aware_diagnostics")
    assert proxy is not None and diagnostic is not None
    assert proxy.state == STATE_UNAVAILABLE
    assert diagnostic.state == "fault"
    assert diagnostic.attributes["fault_reason"] == "startup_timeout"
    assert "startup_timeout" not in diagnostic.attributes

    with patch(
        "homeassistant.core.ServiceRegistry.async_call", new_callable=AsyncMock
    ) as service:
        hass.states.async_set(
            "light.lamp",
            STATE_OFF,
            {"supported_color_modes": ["brightness"]},
        )
        await hass.async_block_till_done()
        assert service.await_args.args[:3] == (
            "light",
            "turn_on",
            {"entity_id": "light.lamp", "brightness": 77},
        )
    assert hass.states.get("sensor.lamp_power_aware_diagnostics").state == "ready"


async def test_fan_capabilities_and_deferred_controls(hass) -> None:
    entry, calls = await _setup_fan(hass)
    await hass.services.async_call(
        "fan",
        "turn_on",
        {
            "entity_id": "fan.target_power_aware",
            "percentage": 35,
            "preset_mode": "sleep",
        },
        blocking=True,
    )
    await hass.async_block_till_done()
    assert ("switch", "turn_on", {"entity_id": "switch.fan_power"}) in calls
    assert entry.runtime_data.controller.state.desired.attributes == {
        "percentage": 35,
        "preset_mode": "sleep",
    }

    with patch(
        "homeassistant.core.ServiceRegistry.async_call", new_callable=AsyncMock
    ) as service:
        hass.states.async_set(
            "fan.target",
            STATE_OFF,
            {
                "supported_features": int(
                    FanEntityFeature.SET_SPEED | FanEntityFeature.PRESET_MODE
                ),
                "preset_modes": ["sleep"],
                "percentage_step": 5,
            },
        )
        await hass.async_block_till_done()
        assert service.await_args.args[:3] == (
            "fan",
            "turn_on",
            {
                "entity_id": "fan.target",
                "percentage": 35,
                "preset_mode": "sleep",
            },
        )
