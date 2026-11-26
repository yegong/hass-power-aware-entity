"""Config flow for Power Aware Entity."""

from __future__ import annotations

from typing import Any

import probatio
from homeassistant import config_entries
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import ATTR_FRIENDLY_NAME, UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
)

from .const import (
    CONF_DIAGNOSTIC_SENSOR_ENABLED,
    CONF_POWER_ENTITY_ID,
    CONF_STARTUP_TIMEOUT,
    CONF_TARGET_ENTITY_ID,
    DEFAULT_DIAGNOSTIC_SENSOR_ENABLED,
    DEFAULT_STARTUP_TIMEOUT,
    DOMAIN,
    MAX_STARTUP_TIMEOUT,
    MIN_STARTUP_TIMEOUT,
    SUPPORTED_TARGET_DOMAINS,
)
from .registry import find_entity_id_conflict
from .schema import diagnostic_entity_id, proxy_entity_id, split_entity_id


def _source_schema(defaults: dict[str, Any]) -> probatio.Schema:
    """Build source selection form."""

    return probatio.Schema(
        {
            probatio.Required(
                CONF_POWER_ENTITY_ID, default=defaults.get(CONF_POWER_ENTITY_ID)
            ): EntitySelector(EntitySelectorConfig(domain="switch")),
            probatio.Required(
                CONF_TARGET_ENTITY_ID, default=defaults.get(CONF_TARGET_ENTITY_ID)
            ): EntitySelector(
                EntitySelectorConfig(domain=list(SUPPORTED_TARGET_DOMAINS))
            ),
        }
    )


def _settings_schema(defaults: dict[str, Any]) -> probatio.Schema:
    """Build runtime policy settings form."""

    return probatio.Schema(
        {
            probatio.Required(
                CONF_STARTUP_TIMEOUT,
                default=defaults.get(CONF_STARTUP_TIMEOUT, DEFAULT_STARTUP_TIMEOUT),
            ): NumberSelector(
                NumberSelectorConfig(
                    min=MIN_STARTUP_TIMEOUT,
                    max=MAX_STARTUP_TIMEOUT,
                    step=1,
                    unit_of_measurement=UnitOfTime.SECONDS,
                )
            ),
            probatio.Required(
                CONF_DIAGNOSTIC_SENSOR_ENABLED,
                default=defaults.get(
                    CONF_DIAGNOSTIC_SENSOR_ENABLED,
                    DEFAULT_DIAGNOSTIC_SENSOR_ENABLED,
                ),
            ): BooleanSelector(),
        }
    )


def _resolve_entity(hass, value: str) -> str | None:
    """Resolve registry IDs accepted by entity selectors."""

    return er.async_resolve_entity_id(er.async_get(hass), value)


def _is_own_entity(hass, entity_id: str) -> bool:
    entry = er.async_get(hass).async_get(entity_id)
    return entry is not None and entry.platform == DOMAIN


class PowerAwareEntityConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure one power switch and one advanced target."""

    VERSION = 1
    _power_entity_id: str | None = None
    _target_entity_id: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> PowerAwareOptionsFlow:
        """Expose settings from the Helpers UI."""

        return PowerAwareOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select the physical power and advanced target entities."""

        errors: dict[str, str] = {}
        defaults = user_input or {}
        if user_input is not None:
            power = _resolve_entity(self.hass, user_input[CONF_POWER_ENTITY_ID])
            target = _resolve_entity(self.hass, user_input[CONF_TARGET_ENTITY_ID])
            if power is None or self.hass.states.get(power) is None:
                errors[CONF_POWER_ENTITY_ID] = "entity_not_found"
            elif target is None or self.hass.states.get(target) is None:
                errors[CONF_TARGET_ENTITY_ID] = "entity_not_found"
            elif split_entity_id(power)[0] != "switch":
                errors[CONF_POWER_ENTITY_ID] = "invalid_power_domain"
            elif split_entity_id(target)[0] not in SUPPORTED_TARGET_DOMAINS:
                errors[CONF_TARGET_ENTITY_ID] = "invalid_target_domain"
            elif _is_own_entity(self.hass, power) or _is_own_entity(self.hass, target):
                errors["base"] = "recursive_source"
            else:
                await self.async_set_unique_id(target)
                self._abort_if_unique_id_configured()
                self._power_entity_id = power
                self._target_entity_id = target
                return await self.async_step_settings()
        return self.async_show_form(
            step_id="user", data_schema=_source_schema(defaults), errors=errors
        )

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set timeout and diagnostics policy."""

        if self._power_entity_id is None or self._target_entity_id is None:
            return await self.async_step_user()
        errors: dict[str, str] = {}
        defaults = user_input or {}
        if user_input is not None:
            try:
                proxy_entity_id(self._target_entity_id)
                if user_input[CONF_DIAGNOSTIC_SENSOR_ENABLED]:
                    diagnostic_entity_id(self._target_entity_id)
            except ValueError:
                errors["base"] = "entity_id_too_long"
            else:
                conflict = find_entity_id_conflict(
                    self.hass,
                    self._target_entity_id,
                    bool(user_input[CONF_DIAGNOSTIC_SENSOR_ENABLED]),
                )
                if conflict:
                    errors["base"] = "entity_id_conflict"
                else:
                    target = self.hass.states.get(self._target_entity_id)
                    assert target is not None
                    title = str(
                        target.attributes.get(
                            ATTR_FRIENDLY_NAME, self._target_entity_id
                        )
                    )
                    return self.async_create_entry(
                        title=title,
                        data={
                            CONF_POWER_ENTITY_ID: self._power_entity_id,
                            CONF_TARGET_ENTITY_ID: self._target_entity_id,
                            CONF_STARTUP_TIMEOUT: int(user_input[CONF_STARTUP_TIMEOUT]),
                            CONF_DIAGNOSTIC_SENSOR_ENABLED: bool(
                                user_input[CONF_DIAGNOSTIC_SENSOR_ENABLED]
                            ),
                        },
                    )
        return self.async_show_form(
            step_id="settings",
            data_schema=_settings_schema(defaults),
            errors=errors,
            description_placeholders={"target_entity_id": self._target_entity_id},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change runtime settings while preserving source identity."""

        entry = self._get_reconfigure_entry()
        if user_input is None:
            return self.async_show_form(
                step_id="reconfigure", data_schema=_settings_schema(dict(entry.data))
            )
        conflict = find_entity_id_conflict(
            self.hass,
            entry.data[CONF_TARGET_ENTITY_ID],
            bool(user_input[CONF_DIAGNOSTIC_SENSOR_ENABLED]),
            config_entry_id=entry.entry_id,
        )
        if conflict:
            return self.async_show_form(
                step_id="reconfigure",
                data_schema=_settings_schema(user_input),
                errors={"base": "entity_id_conflict"},
            )
        return self.async_update_reload_and_abort(
            entry,
            data_updates={
                **entry.data,
                CONF_STARTUP_TIMEOUT: int(user_input[CONF_STARTUP_TIMEOUT]),
                CONF_DIAGNOSTIC_SENSOR_ENABLED: bool(
                    user_input[CONF_DIAGNOSTIC_SENSOR_ENABLED]
                ),
            },
        )


class PowerAwareOptionsFlow(OptionsFlowWithReload):
    """Compatibility options flow for the Helpers UI."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit timeout and diagnostics."""

        if user_input is None:
            return self.async_show_form(
                step_id="init",
                data_schema=_settings_schema(dict(self.config_entry.data)),
            )
        conflict = find_entity_id_conflict(
            self.hass,
            self.config_entry.data[CONF_TARGET_ENTITY_ID],
            bool(user_input[CONF_DIAGNOSTIC_SENSOR_ENABLED]),
            config_entry_id=self.config_entry.entry_id,
        )
        if conflict:
            return self.async_show_form(
                step_id="init",
                data_schema=_settings_schema(user_input),
                errors={"base": "entity_id_conflict"},
            )
        data = {
            **self.config_entry.data,
            CONF_STARTUP_TIMEOUT: int(user_input[CONF_STARTUP_TIMEOUT]),
            CONF_DIAGNOSTIC_SENSOR_ENABLED: bool(
                user_input[CONF_DIAGNOSTIC_SENSOR_ENABLED]
            ),
        }
        self.hass.config_entries.async_update_entry(self.config_entry, data=data)
        return self.async_create_entry(data={})
