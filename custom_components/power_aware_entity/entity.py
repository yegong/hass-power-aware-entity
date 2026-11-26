"""Shared proxy entity behavior."""

from __future__ import annotations

from typing import Any

from homeassistant.const import STATE_ON
from homeassistant.core import callback
from homeassistant.helpers.restore_state import RestoreEntity

from .controller import PowerAwareController
from .registry import proxy_unique_id
from .schema import proxy_entity_id


class PowerAwareEntityMixin(RestoreEntity):
    """Map a platform API to one power-aware controller."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "proxy"

    def __init__(
        self, controller: PowerAwareController, entry_id: str, name: str, device
    ) -> None:
        self._controller = controller
        self.device_entry = device
        self._attr_unique_id = proxy_unique_id(entry_id)
        self._attr_translation_placeholders = {"target_name": name}
        self.entity_id = proxy_entity_id(controller.target_entity_id)

    @property
    def available(self) -> bool:
        """Return whether the power path is healthy."""

        return self._controller.available

    @property
    def is_on(self) -> bool:
        """Return the effective target state."""

        return self._controller.is_on

    async def async_added_to_hass(self) -> None:
        """Restore intent and subscribe to controller updates."""

        await super().async_added_to_hass()
        restored = await self.async_get_last_state()
        if restored is not None:
            self._controller.restore_desired(
                restored.state == STATE_ON, dict(restored.attributes)
            )
        self.async_on_remove(self._controller.subscribe(self._handle_update))

    @callback
    def _handle_update(self) -> None:
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Cut power without waiting for the target protocol."""

        await self._controller.async_turn_off()
