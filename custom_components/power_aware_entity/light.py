"""Power-aware Light proxy."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ColorMode, LightEntity, LightEntityFeature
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
    """Set up a Light proxy."""

    runtime: PowerAwareRuntime = entry.runtime_data
    async_add_entities(
        [
            PowerAwareLight(
                runtime.controller,
                entry.entry_id,
                runtime.target_name,
                runtime.target_device,
            )
        ]
    )


class PowerAwareLight(PowerAwareEntityMixin, LightEntity):
    """Expose the target Light capabilities through power-aware control."""

    @property
    def supported_color_modes(self) -> set[ColorMode] | None:
        target = self._controller.target_state
        values = target.attributes.get("supported_color_modes") if target else None
        return {ColorMode(value) for value in values} if values else None

    @property
    def color_mode(self) -> ColorMode | None:
        value = self._attribute("color_mode")
        if value:
            return ColorMode(value)
        desired = self._controller.state.desired.attributes
        for key, mode in (
            ("rgbww_color", ColorMode.RGBWW),
            ("rgbw_color", ColorMode.RGBW),
            ("rgb_color", ColorMode.RGB),
            ("hs_color", ColorMode.HS),
            ("xy_color", ColorMode.XY),
            ("color_temp_kelvin", ColorMode.COLOR_TEMP),
            ("brightness", ColorMode.BRIGHTNESS),
        ):
            if key in desired and mode in (self.supported_color_modes or set()):
                return mode
        modes = self.supported_color_modes
        return next(iter(modes)) if modes else None

    @property
    def brightness(self) -> int | None:
        return self._attribute("brightness")

    @property
    def color_temp_kelvin(self) -> int | None:
        return self._attribute("color_temp_kelvin")

    @property
    def min_color_temp_kelvin(self) -> int:
        return self._capability_attribute("min_color_temp_kelvin") or 2000

    @property
    def max_color_temp_kelvin(self) -> int:
        return self._capability_attribute("max_color_temp_kelvin") or 6500

    @property
    def hs_color(self):
        return self._attribute("hs_color")

    @property
    def rgb_color(self):
        return self._attribute("rgb_color")

    @property
    def rgbw_color(self):
        return self._attribute("rgbw_color")

    @property
    def rgbww_color(self):
        return self._attribute("rgbww_color")

    @property
    def xy_color(self):
        return self._attribute("xy_color")

    @property
    def effect(self) -> str | None:
        return self._attribute("effect")

    @property
    def effect_list(self) -> list[str] | None:
        return self._capability_attribute("effect_list")

    def _attribute(self, key: str):
        target = self._controller.target_state
        if target is not None and self._controller.state.is_available(target.state):
            return target.attributes.get(key)
        return self._controller.state.desired.attributes.get(key)

    def _capability_attribute(self, key: str):
        target = self._controller.target_state
        return target.attributes.get(key) if target is not None else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Power on and forward or defer all supported Light controls."""

        await self._controller.async_turn_on(kwargs)

    @property
    def supported_features(self) -> LightEntityFeature:
        target = self._controller.target_state
        value = target.attributes.get(ATTR_SUPPORTED_FEATURES, 0) if target else 0
        return LightEntityFeature(int(value or 0))
