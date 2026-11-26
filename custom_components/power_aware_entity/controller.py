"""Coordinate power, target availability, timeout, and deferred controls."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime
from functools import partial
from time import monotonic
from typing import Any

from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import Context, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later, async_track_state_change_event

from .capability import (
    filter_control_attributes,
    merge_control_attributes,
    restorable_attributes,
)
from .model import PowerAwareState, RuntimeStatus

_LOGGER = logging.getLogger(__name__)


class PowerAwareController:
    """Own the runtime state for one power switch and one target."""

    def __init__(
        self,
        hass: HomeAssistant,
        power_entity_id: str,
        target_entity_id: str,
        startup_timeout: int,
    ) -> None:
        self.hass = hass
        self.power_entity_id = power_entity_id
        self.target_entity_id = target_entity_id
        self.target_domain = target_entity_id.partition(".")[0]
        self.startup_timeout = startup_timeout
        self.state = PowerAwareState()
        self.last_on_attributes: dict[str, Any] = {}
        self.started_at: datetime | None = None
        self._started_monotonic: float | None = None
        self._cancel_timeout: Callable[[], None] | None = None
        self._unsub_states: Callable[[], None] | None = None
        self._subscribers: set[Callable[[], None]] = set()
        self._lock = asyncio.Lock()
        self._requested_power_on: bool | None = None
        self._power_cycle_generation = 0
        self._target_command_pending = False

    @property
    def target_state(self):
        """Return the current target state object."""

        return self.hass.states.get(self.target_entity_id)

    @property
    def power_state(self):
        """Return the current power state object."""

        return self.hass.states.get(self.power_entity_id)

    @property
    def startup_elapsed(self) -> int | None:
        """Return runtime startup age only while waiting for availability."""

        if (
            self.state.status is not RuntimeStatus.STARTING
            or self._started_monotonic is None
        ):
            return None
        return max(0, int(monotonic() - self._started_monotonic))

    @property
    def available(self) -> bool:
        """Return proxy availability."""

        power = self.power_state
        target = self.target_state
        if power is None or not PowerAwareState.is_available(power.state):
            return False
        if power.state == STATE_OFF:
            return True
        if target is not None and PowerAwareState.is_available(target.state):
            return True
        return self.state.status not in (
            RuntimeStatus.FAULT,
            RuntimeStatus.POWER_UNAVAILABLE,
        )

    @property
    def is_on(self) -> bool:
        """Return the effective proxy on state."""

        if not self.state.desired.is_on:
            return False
        power = self.power_state
        if power is None or power.state != STATE_ON:
            return False
        target = self.target_state
        if target is not None and PowerAwareState.is_available(target.state):
            if self._target_command_pending:
                return True
            return target.state == STATE_ON
        return True

    async def async_start(self) -> None:
        """Subscribe to both source entities."""

        power = self.power_state
        target = self.target_state
        self.state.update_sources(
            power.state if power else None, target.state if target else None
        )
        self._requested_power_on = power is not None and power.state == STATE_ON
        if target is not None and target.state == STATE_ON:
            self.last_on_attributes = restorable_attributes(
                self.target_domain, target.attributes
            )
        self._unsub_states = async_track_state_change_event(
            self.hass,
            [self.power_entity_id, self.target_entity_id],
            self._async_source_changed,
        )

    @callback
    def async_stop(self) -> None:
        """Release listeners and timers."""

        if self._unsub_states:
            self._unsub_states()
            self._unsub_states = None
        self._cancel_startup_timer()

    @callback
    def subscribe(self, subscriber: Callable[[], None]) -> Callable[[], None]:
        """Register an entity update callback."""

        self._subscribers.add(subscriber)

        @callback
        def unsubscribe() -> None:
            self._subscribers.discard(subscriber)

        return unsubscribe

    @callback
    def _notify(self) -> None:
        for subscriber in tuple(self._subscribers):
            subscriber()

    def restore_desired(self, is_on: bool, attributes: dict[str, Any]) -> None:
        """Restore persisted intent without issuing a command."""

        self.state.desired.is_on = is_on
        self.state.desired.attributes = filter_control_attributes(
            self.target_domain, attributes
        )
        if is_on:
            self.last_on_attributes = dict(self.state.desired.attributes)
            power = self.power_state
            target = self.target_state
            if (
                power is not None
                and power.state == STATE_ON
                and (target is None or not PowerAwareState.is_available(target.state))
            ):
                self._begin_startup()

    def _turn_desired_on(self, controls: dict[str, Any]) -> None:
        """Merge user intent without retaining exclusive Light colors."""

        self.state.desired.is_on = True
        self.state.desired.attributes = merge_control_attributes(
            self.target_domain,
            self.state.desired.attributes,
            controls,
        )

    async def async_turn_on(self, attributes: dict[str, Any]) -> None:
        """Power on and apply controls now or after target startup."""

        async with self._lock:
            controls = filter_control_attributes(self.target_domain, attributes)
            if not controls and not self.state.desired.attributes:
                controls = dict(self.last_on_attributes)
            self._turn_desired_on(controls)
            power = self.power_state
            target = self.target_state
            self.state.update_sources(
                power.state if power else None, target.state if target else None
            )
            if power is None or not PowerAwareState.is_available(power.state):
                self._notify()
                return
            new_power_cycle = self._requested_power_on is not True
            self._requested_power_on = True
            if new_power_cycle:
                self._power_cycle_generation += 1
            if new_power_cycle or power.state != STATE_ON:
                self._begin_startup(force=new_power_cycle)
                await self.hass.services.async_call(
                    "switch",
                    "turn_on",
                    {"entity_id": self.power_entity_id},
                    blocking=True,
                    context=Context(),
                )
                power = self.power_state
                target = self.target_state
                self.state.update_sources(
                    power.state if power else None,
                    target.state if target else None,
                )
                if (
                    power is not None
                    and power.state == STATE_ON
                    and target is not None
                    and PowerAwareState.is_available(target.state)
                ):
                    await self._async_apply_desired()
            elif target is not None and PowerAwareState.is_available(target.state):
                await self._async_apply_desired()
            else:
                self._begin_startup()
            self._notify()

    async def async_turn_off(self) -> None:
        """Cut power immediately and retain the previous on controls."""

        async with self._lock:
            target = self.target_state
            if target is not None and target.state == STATE_ON:
                self.last_on_attributes = restorable_attributes(
                    self.target_domain, target.attributes
                )
            self.state.desired.turn_off()
            self._requested_power_on = False
            self._target_command_pending = False
            self._cancel_startup_timer()
            await self.hass.services.async_call(
                "switch",
                "turn_off",
                {"entity_id": self.power_entity_id},
                blocking=True,
                context=Context(),
            )
            power = self.power_state
            target = self.target_state
            self.state.update_sources(
                power.state if power else None, target.state if target else None
            )
            self._notify()

    async def async_control(self, service: str, attributes: dict[str, Any]) -> None:
        """Store one advanced control and execute it when possible."""

        controls = filter_control_attributes(self.target_domain, attributes)
        self._turn_desired_on(controls)
        power = self.power_state
        target = self.target_state
        if power is None or power.state != STATE_ON:
            await self.async_turn_on(controls)
            return
        if target is None or not PowerAwareState.is_available(target.state):
            self._begin_startup()
            self._notify()
            return
        await self.hass.services.async_call(
            self.target_domain,
            service,
            {"entity_id": self.target_entity_id, **attributes},
            blocking=False,
            context=Context(),
        )
        self._notify()

    @callback
    def _begin_startup(self, *, force: bool = False) -> None:
        """Start one non-extendable timeout for the current power cycle."""

        if not force and self._cancel_timeout:
            return
        if force:
            self._cancel_startup_timer()
        target = self.target_state
        self.state.begin_starting(target.state if target else None)
        if self.state.status is RuntimeStatus.READY:
            return
        self.started_at = datetime.now().astimezone()
        self._started_monotonic = monotonic()
        self._cancel_timeout = async_call_later(
            self.hass,
            self.startup_timeout,
            partial(
                self._async_startup_timeout,
                generation=self._power_cycle_generation,
            ),
        )

    @callback
    def _cancel_startup_timer(self) -> None:
        if self._cancel_timeout:
            self._cancel_timeout()
            self._cancel_timeout = None
        self._started_monotonic = None

    async def _async_startup_timeout(self, _now: datetime, *, generation: int) -> None:
        if generation != self._power_cycle_generation:
            return
        self._cancel_timeout = None
        self.state.startup_timed_out()
        self._notify()

    async def _async_source_changed(self, event: Event) -> None:
        """React to external power changes and target availability."""

        entity_id = event.data["entity_id"]
        old_state = event.data.get("old_state")
        new_state = event.data.get("new_state")
        if new_state is None:
            return
        power = self.power_state
        target = self.target_state
        previous_status = self.state.status
        self.state.update_sources(
            power.state if power else None, target.state if target else None
        )

        try:
            if entity_id == self.power_entity_id:
                if new_state.state == STATE_OFF:
                    self._requested_power_on = False
                    self._target_command_pending = False
                    self._cancel_startup_timer()
                elif new_state.state == STATE_ON and (
                    old_state is None or old_state.state != STATE_ON
                ):
                    new_power_cycle = self._requested_power_on is not True
                    self._requested_power_on = True
                    if new_power_cycle:
                        self._power_cycle_generation += 1
                    if not self.state.desired.is_on:
                        self._turn_desired_on(self.last_on_attributes)
                    if target is None or not PowerAwareState.is_available(target.state):
                        self._begin_startup(force=new_power_cycle)
                    else:
                        self._cancel_startup_timer()
                        if new_power_cycle:
                            await self._async_apply_desired()

            if entity_id == self.target_entity_id:
                if new_state.state == STATE_ON:
                    self._target_command_pending = False
                    self.last_on_attributes = restorable_attributes(
                        self.target_domain, new_state.attributes
                    )
                became_available = PowerAwareState.is_available(new_state.state) and (
                    old_state is None
                    or not PowerAwareState.is_available(old_state.state)
                )
                if became_available and power is not None and power.state == STATE_ON:
                    self._cancel_startup_timer()
                    self.state.update_sources(power.state, new_state.state)
                    if self.state.desired.is_on:
                        await self._async_apply_desired()
                elif (
                    new_state.state == STATE_OFF
                    and power is not None
                    and power.state == STATE_ON
                    and self.state.desired.is_on
                ):
                    await self._async_apply_desired()
                elif (
                    not PowerAwareState.is_available(new_state.state)
                    and power is not None
                    and power.state == STATE_ON
                    and self.state.desired.is_on
                    and previous_status is RuntimeStatus.READY
                ):
                    self._begin_startup()
        except HomeAssistantError:
            self._target_command_pending = False
            _LOGGER.exception(
                "Unable to reconcile %s after a source state change",
                self.target_entity_id,
            )
        finally:
            self._notify()

    async def _async_apply_desired(self) -> None:
        """Apply the complete latest desired state to an available target."""

        if not self.state.desired.is_on:
            return
        self._target_command_pending = True
        try:
            controls = dict(self.state.desired.attributes)
            if self.target_domain == "fan":
                turn_on_data = {
                    key: value
                    for key, value in controls.items()
                    if key in ("percentage", "preset_mode")
                }
            else:
                turn_on_data = controls
            await self.hass.services.async_call(
                self.target_domain,
                "turn_on",
                {"entity_id": self.target_entity_id, **turn_on_data},
                blocking=False,
                context=Context(),
            )
            if self.target_domain == "fan":
                if "direction" in controls:
                    await self.hass.services.async_call(
                        "fan",
                        "set_direction",
                        {
                            "entity_id": self.target_entity_id,
                            "direction": controls["direction"],
                        },
                        blocking=False,
                        context=Context(),
                    )
                if "oscillating" in controls:
                    await self.hass.services.async_call(
                        "fan",
                        "oscillate",
                        {
                            "entity_id": self.target_entity_id,
                            "oscillating": controls["oscillating"],
                        },
                        blocking=False,
                        context=Context(),
                    )
        except HomeAssistantError:
            self._target_command_pending = False
            raise
        _LOGGER.debug("Applied deferred state to %s", self.target_entity_id)
