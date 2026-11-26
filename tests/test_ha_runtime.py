"""Home Assistant lifecycle tests, skipped when HA test support is absent."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.components.fan import FanEntityFeature
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError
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


async def _setup(
    hass,
    *,
    diagnostics: bool = True,
    timeout: int = 60,
    initial_power: str = STATE_OFF,
    initial_target: str = STATE_UNAVAILABLE,
):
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
    hass.states.async_set("switch.lamp_power", initial_power)
    hass.states.async_set(
        "light.lamp",
        initial_target,
        {
            "supported_color_modes": ["brightness"],
            "color_mode": "brightness" if initial_target == STATE_ON else None,
            "brightness": 90 if initial_target == STATE_ON else None,
        },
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


async def test_fast_power_cycle_does_not_trust_stale_source_states(hass) -> None:
    entry, _calls = await _setup(hass)
    controller = entry.runtime_data.controller
    hass.states.async_set("switch.lamp_power", STATE_ON)
    hass.states.async_set(
        "light.lamp",
        STATE_ON,
        {"supported_color_modes": ["brightness"], "brightness": 90},
    )
    controller.restore_desired(True, {"brightness": 90})
    await hass.async_block_till_done()

    with patch(
        "homeassistant.core.ServiceRegistry.async_call", new_callable=AsyncMock
    ) as service:
        # Neither source has reported the power cut yet. Reopening must still
        # enqueue an ON command after the preceding OFF command.
        await controller.async_turn_off()
        await controller.async_turn_on({})

        power_calls = [
            call.args[:3]
            for call in service.await_args_list
            if call.args and call.args[0] == "switch"
        ]
        assert power_calls == [
            ("switch", "turn_off", {"entity_id": "switch.lamp_power"}),
            ("switch", "turn_on", {"entity_id": "switch.lamp_power"}),
        ]

    await hass.async_block_till_done()
    assert hass.states.get("light.lamp_power_aware").state == STATE_ON

    # A stale OFF report from the target's previous power cycle must not
    # release the new ON intent. It is reconciled and remains optimistic.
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
            {"entity_id": "light.lamp", "brightness": 90},
        )
    assert hass.states.get("light.lamp_power_aware").state == STATE_ON


@pytest.mark.parametrize(
    ("case", "unavailable_phase", "recovery", "expected"),
    [
        ("target_never_unavailable", None, None, "ready"),
        ("target_unavailable_before_reopen", "before", STATE_ON, "ready"),
        ("target_unavailable_after_reopen", "after", STATE_ON, "ready"),
        ("target_off_after_reopen", "after", STATE_OFF, "ready"),
        ("target_unavailable_before_timeout", "before", None, "fault"),
        ("target_unavailable_after_timeout", "after", None, "fault"),
    ],
    ids=lambda value: (
        value if isinstance(value, str) and value.startswith("target_") else None
    ),
)
async def test_target_report_timing_matrix(
    hass, case, unavailable_phase, recovery, expected
) -> None:
    """Cover target reports before, after, and absent from a fast power cycle."""

    entry, _calls = await _setup(
        hass,
        timeout=5,
        initial_power=STATE_ON,
        initial_target=STATE_ON,
    )
    controller = entry.runtime_data.controller
    controller.restore_desired(True, {"brightness": 90})

    with patch("homeassistant.core.ServiceRegistry.async_call", new_callable=AsyncMock):
        await controller.async_turn_off()
        if unavailable_phase == "before":
            hass.states.async_set(
                "light.lamp",
                STATE_UNAVAILABLE,
                {"supported_color_modes": ["brightness"]},
            )
            await hass.async_block_till_done()

        await controller.async_turn_on({})

        if unavailable_phase == "after":
            delayed_state = STATE_OFF if recovery == STATE_OFF else STATE_UNAVAILABLE
            hass.states.async_set(
                "light.lamp",
                delayed_state,
                {"supported_color_modes": ["brightness"]},
            )
            await hass.async_block_till_done()

        diagnostic = hass.states.get("sensor.lamp_power_aware_diagnostics")
        assert diagnostic is not None, case
        if unavailable_phase and recovery != STATE_OFF:
            assert diagnostic.state == "starting", case

        if recovery == STATE_ON:
            hass.states.async_set(
                "light.lamp",
                STATE_ON,
                {
                    "supported_color_modes": ["brightness"],
                    "color_mode": "brightness",
                    "brightness": 90,
                },
            )
            await hass.async_block_till_done()
        elif expected == "fault":
            async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
            await hass.async_block_till_done()

    diagnostic = hass.states.get("sensor.lamp_power_aware_diagnostics")
    assert diagnostic is not None
    assert diagnostic.state == expected, case


@pytest.mark.parametrize(
    "report_timing",
    ["normal", "off_after_reopen", "no_intermediate_off"],
)
async def test_power_report_timing_matrix(hass, report_timing) -> None:
    """Cover normal, late, and absent intermediate power reports."""

    entry, _calls = await _setup(
        hass,
        initial_power=STATE_ON,
        initial_target=STATE_ON,
    )
    controller = entry.runtime_data.controller
    controller.restore_desired(True, {"brightness": 90})

    with patch(
        "homeassistant.core.ServiceRegistry.async_call", new_callable=AsyncMock
    ) as service:
        await controller.async_turn_off()
        if report_timing == "normal":
            hass.states.async_set("switch.lamp_power", STATE_OFF)
            await hass.async_block_till_done()

        await controller.async_turn_on({})

        if report_timing == "off_after_reopen":
            hass.states.async_set("switch.lamp_power", STATE_OFF)
            await hass.async_block_till_done()

        if report_timing != "no_intermediate_off":
            hass.states.async_set("switch.lamp_power", STATE_ON)
            await hass.async_block_till_done()

        power_calls = [
            call.args[:2]
            for call in service.await_args_list
            if call.args and call.args[0] == "switch"
        ]
        assert power_calls[:2] == [
            ("switch", "turn_off"),
            ("switch", "turn_on"),
        ]

    assert controller.state.desired.is_on is True
    assert hass.states.get("light.lamp_power_aware").state == STATE_ON
    assert hass.states.get("sensor.lamp_power_aware_diagnostics").state == "ready"


async def test_deferred_light_color_uses_one_exclusive_descriptor(hass) -> None:
    entry, _calls = await _setup(hass)
    controller = entry.runtime_data.controller

    with patch("homeassistant.core.ServiceRegistry.async_call", new_callable=AsyncMock):
        await controller.async_turn_on({"rgb_color": (1, 2, 3)})
        await controller.async_turn_on({"color_temp_kelvin": 3000})

    assert controller.state.desired.attributes == {"color_temp_kelvin": 3000}

    with patch(
        "homeassistant.core.ServiceRegistry.async_call", new_callable=AsyncMock
    ) as service:
        hass.states.async_set(
            "switch.lamp_power",
            STATE_ON,
        )
        hass.states.async_set(
            "light.lamp",
            STATE_OFF,
            {
                "supported_color_modes": ["color_temp", "rgb"],
                "min_color_temp_kelvin": 2000,
                "max_color_temp_kelvin": 6500,
            },
        )
        await hass.async_block_till_done()

        target_calls = [
            call.args[:3]
            for call in service.await_args_list
            if call.args and call.args[0] == "light"
        ]
        assert target_calls
        assert target_calls[-1][2] == {
            "entity_id": "light.lamp",
            "color_temp_kelvin": 3000,
        }
    controller.async_stop()


async def test_diagnostic_leaves_starting_when_deferred_command_fails(hass) -> None:
    entry, _calls = await _setup(
        hass,
        initial_power=STATE_ON,
        initial_target=STATE_UNAVAILABLE,
    )
    controller = entry.runtime_data.controller
    with patch("homeassistant.core.ServiceRegistry.async_call", new_callable=AsyncMock):
        await controller.async_turn_on({"brightness": 90})
    await hass.async_block_till_done()
    assert hass.states.get("sensor.lamp_power_aware_diagnostics").state == "starting"

    with patch(
        "homeassistant.core.ServiceRegistry.async_call",
        new_callable=AsyncMock,
        side_effect=HomeAssistantError("target rejected command"),
    ):
        hass.states.async_set(
            "light.lamp",
            STATE_OFF,
            {"supported_color_modes": ["brightness"]},
        )
        await hass.async_block_till_done()

    assert hass.states.get("sensor.lamp_power_aware_diagnostics").state == "ready"
    controller.async_stop()
