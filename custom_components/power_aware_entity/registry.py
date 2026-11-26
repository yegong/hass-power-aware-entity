"""Entity Registry helpers."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import DIAGNOSTIC_UNIQUE_ID_SUFFIX, DOMAIN, PROXY_UNIQUE_ID_SUFFIX
from .schema import diagnostic_entity_id, proxy_entity_id


def proxy_unique_id(config_entry_id: str) -> str:
    """Return the stable proxy unique ID."""

    return f"{config_entry_id}{PROXY_UNIQUE_ID_SUFFIX}"


def diagnostic_unique_id(config_entry_id: str) -> str:
    """Return the stable diagnostics unique ID."""

    return f"{config_entry_id}{DIAGNOSTIC_UNIQUE_ID_SUFFIX}"


def find_entity_id_conflict(
    hass: HomeAssistant,
    target_entity_id: str,
    diagnostic_enabled: bool,
    *,
    config_entry_id: str | None = None,
) -> str | None:
    """Return a generated entity ID already owned by another entity."""

    registry = er.async_get(hass)
    target_domain = target_entity_id.partition(".")[0]
    candidates = [
        (
            proxy_entity_id(target_entity_id),
            target_domain,
            proxy_unique_id(config_entry_id) if config_entry_id else None,
        )
    ]
    if diagnostic_enabled:
        candidates.append(
            (
                diagnostic_entity_id(target_entity_id),
                "sensor",
                diagnostic_unique_id(config_entry_id) if config_entry_id else None,
            )
        )
    for expected, domain, unique_id in candidates:
        if unique_id and registry.async_get_entity_id(domain, DOMAIN, unique_id):
            continue
        if registry.async_get(expected) is not None or hass.states.get(expected):
            return expected
    return None


def remove_disabled_diagnostic(hass: HomeAssistant, config_entry_id: str) -> None:
    """Remove a diagnostic registry entry disabled by reconfiguration."""

    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "sensor", DOMAIN, diagnostic_unique_id(config_entry_id)
    )
    if entity_id is not None:
        registry.async_remove(entity_id)


def inherit_target_area(
    hass: HomeAssistant, config_entry_id: str, target_entity_id: str
) -> None:
    """Copy an explicit target entity area to newly generated entities."""

    registry = er.async_get(hass)
    target = registry.async_get(target_entity_id)
    if target is None or target.area_id is None:
        return
    for entry in tuple(registry.entities.values()):
        if (
            entry.config_entry_id == config_entry_id
            and entry.platform == DOMAIN
            and entry.area_id is None
        ):
            registry.async_update_entity(entry.entity_id, area_id=target.area_id)
