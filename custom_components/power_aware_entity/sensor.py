"""Optional runtime diagnostic sensor."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PowerAwareRuntime
from .controller import PowerAwareController
from .model import RuntimeStatus
from .registry import diagnostic_unique_id
from .schema import diagnostic_entity_id, proxy_entity_id


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the explicitly enabled diagnostic sensor."""

    runtime: PowerAwareRuntime = entry.runtime_data
    async_add_entities(
        [
            PowerAwareDiagnosticSensor(
                runtime.controller,
                entry.entry_id,
                runtime.target_name,
                runtime.target_device,
            )
        ]
    )


class PowerAwareDiagnosticSensor(SensorEntity):
    """Expose runtime health without repeating configuration."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "diagnostics"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self, controller: PowerAwareController, entry_id: str, name: str, device
    ) -> None:
        self._controller = controller
        self.device_entry = device
        self._attr_unique_id = diagnostic_unique_id(entry_id)
        self._attr_translation_placeholders = {"target_name": name}
        self.entity_id = diagnostic_entity_id(controller.target_entity_id)

    @property
    def native_value(self) -> str:
        return self._controller.state.status.value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        controller = self._controller
        power = controller.power_state
        target = controller.target_state
        attributes: dict[str, Any] = {
            "power_entity_id": controller.power_entity_id,
            "target_entity_id": controller.target_entity_id,
            "proxy_entity_id": proxy_entity_id(controller.target_entity_id),
            "power_state": power.state if power else None,
            "target_state": target.state if target else None,
            "desired_state": "on" if controller.state.desired.is_on else "off",
            "pending_command": controller.state.status is RuntimeStatus.STARTING,
        }
        if controller.state.fault_reason is not None:
            attributes["fault_reason"] = controller.state.fault_reason
        elapsed = controller.startup_elapsed
        if elapsed is not None:
            attributes["startup_elapsed"] = elapsed
        if controller.started_at is not None:
            attributes["last_power_on_at"] = controller.started_at.isoformat()
        return attributes

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._controller.subscribe(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()
