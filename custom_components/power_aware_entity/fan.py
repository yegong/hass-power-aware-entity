"""Power-aware Fan proxy."""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_SUPPORTED_FEATURES
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PowerAwareRuntime
from .entity import PowerAwareEntityMixin


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a Fan proxy."""

    runtime: PowerAwareRuntime = entry.runtime_data
    async_add_entities(
        [
            PowerAwareFan(
                runtime.controller,
                entry.entry_id,
                runtime.target_name,
                runtime.target_device,
            )
        ]
    )


class PowerAwareFan(PowerAwareEntityMixin, FanEntity):
    """Expose exactly the target Fan's advanced feature surface."""

    @property
    def supported_features(self) -> FanEntityFeature:
        target = self._controller.target_state
        value = target.attributes.get(ATTR_SUPPORTED_FEATURES, 0) if target else 0
        return (
            FanEntityFeature(int(value or 0))
            | FanEntityFeature.TURN_ON
            | FanEntityFeature.TURN_OFF
        )

    @property
    def percentage(self) -> int | None:
        return self._attribute("percentage")

    @property
    def percentage_step(self) -> float:
        return self._capability_attribute("percentage_step") or 1

    @property
    def preset_mode(self) -> str | None:
        return self._attribute("preset_mode")

    @property
    def preset_modes(self) -> list[str] | None:
        return self._capability_attribute("preset_modes")

    @property
    def oscillating(self) -> bool | None:
        return self._attribute("oscillating")

    @property
    def current_direction(self) -> str | None:
        return self._attribute("direction")

    def _attribute(self, key: str):
        target = self._controller.target_state
        if target is not None and self._controller.state.is_available(target.state):
            return target.attributes.get(key)
        return self._controller.state.desired.attributes.get(key)

    def _capability_attribute(self, key: str):
        target = self._controller.target_state
        return target.attributes.get(key) if target is not None else None

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        controls = {"percentage": percentage, "preset_mode": preset_mode, **kwargs}
        await self._controller.async_turn_on(controls)

    async def async_set_percentage(self, percentage: int) -> None:
        await self._controller.async_control(
            "set_percentage", {"percentage": percentage}
        )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self._controller.async_control(
            "set_preset_mode", {"preset_mode": preset_mode}
        )

    async def async_oscillate(self, oscillating: bool) -> None:
        await self._controller.async_control("oscillate", {"oscillating": oscillating})

    async def async_set_direction(self, direction: str) -> None:
        await self._controller.async_control("set_direction", {"direction": direction})
