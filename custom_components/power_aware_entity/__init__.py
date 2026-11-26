"""Set up the Power Aware Entity helper integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .controller import PowerAwareController


@dataclass(slots=True)
class PowerAwareRuntime:
    """Objects shared by the proxy and diagnostic platforms."""

    controller: PowerAwareController
    target_name: str
    target_device: Any | None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up one power-aware target."""

    from homeassistant.const import ATTR_FRIENDLY_NAME
    from homeassistant.helpers.device import async_entity_id_to_device

    from .const import (
        CONF_DIAGNOSTIC_SENSOR_ENABLED,
        CONF_POWER_ENTITY_ID,
        CONF_STARTUP_TIMEOUT,
        CONF_TARGET_ENTITY_ID,
    )
    from .controller import PowerAwareController
    from .registry import inherit_target_area, remove_disabled_diagnostic

    target_entity_id = entry.data[CONF_TARGET_ENTITY_ID]
    target = hass.states.get(target_entity_id)
    power = hass.states.get(entry.data[CONF_POWER_ENTITY_ID])
    if target is None or power is None:
        from homeassistant.config_entries import ConfigEntryNotReady

        raise ConfigEntryNotReady("Power or target entity is not available")

    controller = PowerAwareController(
        hass,
        entry.data[CONF_POWER_ENTITY_ID],
        target_entity_id,
        int(entry.data[CONF_STARTUP_TIMEOUT]),
    )
    target_name = str(target.attributes.get(ATTR_FRIENDLY_NAME, target_entity_id))
    target_device = async_entity_id_to_device(hass, target_entity_id)
    entry.runtime_data = PowerAwareRuntime(controller, target_name, target_device)
    await controller.async_start()

    platforms = [target.domain]
    if entry.data[CONF_DIAGNOSTIC_SENSOR_ENABLED]:
        platforms.append("sensor")
    else:
        remove_disabled_diagnostic(hass, entry.entry_id)
    await hass.config_entries.async_forward_entry_setups(entry, platforms)
    inherit_target_area(hass, entry.entry_id, target_entity_id)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload platforms and controller listeners."""

    from .const import CONF_DIAGNOSTIC_SENSOR_ENABLED, CONF_TARGET_ENTITY_ID

    platforms = [entry.data[CONF_TARGET_ENTITY_ID].partition(".")[0]]
    if entry.data[CONF_DIAGNOSTIC_SENSOR_ENABLED]:
        platforms.append("sensor")
    unloaded = await hass.config_entries.async_unload_platforms(entry, platforms)
    if unloaded:
        entry.runtime_data.controller.async_stop()
    return unloaded


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload after helper options change."""

    await hass.config_entries.async_reload(entry.entry_id)
