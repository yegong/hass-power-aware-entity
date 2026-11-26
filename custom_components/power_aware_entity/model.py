"""Pure state model for a power-aware proxy entity."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class RuntimeStatus(StrEnum):
    """Normalized controller lifecycle states."""

    OFF = "off"
    STARTING = "starting"
    READY = "ready"
    FAULT = "fault"
    POWER_UNAVAILABLE = "power_unavailable"
    TARGET_UNAVAILABLE = "target_unavailable"


@dataclass(slots=True)
class DesiredState:
    """The latest user intent, independent from device availability."""

    is_on: bool = False
    attributes: dict[str, Any] = field(default_factory=dict)

    def turn_on(self, attributes: dict[str, Any] | None = None) -> None:
        """Record an on request and merge explicitly supplied controls."""

        self.is_on = True
        if attributes:
            self.attributes.update(
                {key: value for key, value in attributes.items() if value is not None}
            )

    def turn_off(self) -> None:
        """Record an off request while retaining the last on controls."""

        self.is_on = False


@dataclass(slots=True)
class PowerAwareState:
    """Deterministic lifecycle transitions shared by all proxy domains."""

    desired: DesiredState = field(default_factory=DesiredState)
    status: RuntimeStatus = RuntimeStatus.OFF
    power_state: str | None = None
    target_state: str | None = None
    fault_reason: str | None = None

    @staticmethod
    def is_available(state: str | None) -> bool:
        """Return whether a source has an explicit usable state."""

        return state not in (None, "unknown", "unavailable")

    def update_sources(self, power_state: str | None, target_state: str | None) -> None:
        """Update source snapshots without applying elapsed-time policy."""

        self.power_state = power_state
        self.target_state = target_state
        if not self.is_available(power_state):
            self.status = RuntimeStatus.POWER_UNAVAILABLE
            return
        if power_state == "off":
            self.status = RuntimeStatus.OFF
            self.fault_reason = None
            return
        if self.is_available(target_state):
            self.status = RuntimeStatus.READY
            self.fault_reason = None
            return
        if self.status is RuntimeStatus.FAULT:
            return
        self.status = (
            RuntimeStatus.STARTING
            if self.desired.is_on
            else RuntimeStatus.TARGET_UNAVAILABLE
        )

    def begin_starting(self) -> None:
        """Enter startup unless the target is already usable."""

        self.fault_reason = None
        self.status = (
            RuntimeStatus.READY
            if self.is_available(self.target_state)
            else RuntimeStatus.STARTING
        )

    def startup_timed_out(self) -> None:
        """Mark a powered but unavailable target as faulty."""

        if self.status is RuntimeStatus.STARTING:
            self.status = RuntimeStatus.FAULT
            self.fault_reason = "startup_timeout"
