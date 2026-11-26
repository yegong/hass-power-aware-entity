"""Deterministic entity identifier helpers."""

from __future__ import annotations

MAX_ENTITY_ID_LENGTH = 255


def split_entity_id(entity_id: str) -> tuple[str, str]:
    """Split and minimally validate an entity ID."""

    domain, separator, object_id = entity_id.partition(".")
    if not separator or not domain or not object_id:
        raise ValueError(f"Invalid entity ID: {entity_id}")
    return domain, object_id


def proxy_entity_id(target_entity_id: str) -> str:
    """Return the deterministic initial entity ID for a proxy."""

    domain, object_id = split_entity_id(target_entity_id)
    entity_id = f"{domain}.{object_id}_power_aware"
    if len(entity_id) > MAX_ENTITY_ID_LENGTH:
        raise ValueError("Generated proxy entity ID is too long")
    return entity_id


def diagnostic_entity_id(target_entity_id: str) -> str:
    """Return the deterministic initial ID for the optional sensor."""

    _, object_id = split_entity_id(target_entity_id)
    entity_id = f"sensor.{object_id}_power_aware_diagnostics"
    if len(entity_id) > MAX_ENTITY_ID_LENGTH:
        raise ValueError("Generated diagnostic entity ID is too long")
    return entity_id
