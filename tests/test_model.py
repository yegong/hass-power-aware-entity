"""Tests for the pure runtime model."""

from custom_components.power_aware_entity.model import (
    DesiredState,
    PowerAwareState,
    RuntimeStatus,
)


def test_desired_state_retains_advanced_controls_when_off() -> None:
    desired = DesiredState()
    desired.turn_on({"brightness": 120})
    desired.turn_off()

    assert desired.is_on is False
    assert desired.attributes == {"brightness": 120}


def test_power_off_always_reports_off() -> None:
    state = PowerAwareState()
    state.desired.turn_on({"percentage": 40})
    state.update_sources("off", "unavailable")

    assert state.status is RuntimeStatus.OFF


def test_powered_unavailable_target_starts_then_faults() -> None:
    state = PowerAwareState()
    state.desired.turn_on()
    state.update_sources("on", "unavailable")
    assert state.status is RuntimeStatus.STARTING

    state.startup_timed_out()
    assert state.status is RuntimeStatus.FAULT
    assert state.fault_reason == "startup_timeout"


def test_late_target_recovers_from_fault() -> None:
    state = PowerAwareState()
    state.desired.turn_on()
    state.update_sources("on", "unavailable")
    state.startup_timed_out()
    state.update_sources("on", "off")

    assert state.status is RuntimeStatus.READY
    assert state.fault_reason is None


def test_unavailable_power_takes_precedence() -> None:
    state = PowerAwareState()
    state.desired.turn_on()
    state.update_sources("unavailable", "on")

    assert state.status is RuntimeStatus.POWER_UNAVAILABLE


def test_explicit_target_is_ready() -> None:
    state = PowerAwareState()
    state.desired.turn_on()
    state.update_sources("on", "off")

    assert state.status is RuntimeStatus.READY
