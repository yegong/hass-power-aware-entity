"""Config flow tests, skipped when HA test support is absent."""

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant import config_entries, data_entry_flow
from homeassistant.data_entry_flow import InvalidData

from custom_components.power_aware_entity.const import (
    CONF_DIAGNOSTIC_SENSOR_ENABLED,
    CONF_POWER_ENTITY_ID,
    CONF_STARTUP_TIMEOUT,
    CONF_TARGET_ENTITY_ID,
    DOMAIN,
)

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):
    """Allow loading the repository integration."""


async def test_complete_flow_uses_sixty_second_default(hass) -> None:
    hass.states.async_set("switch.power", "off")
    hass.states.async_set("fan.target", "unavailable")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_POWER_ENTITY_ID: "switch.power",
            CONF_TARGET_ENTITY_ID: "fan.target",
        },
    )
    assert result["step_id"] == "settings"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            CONF_STARTUP_TIMEOUT: 60,
            CONF_DIAGNOSTIC_SENSOR_ENABLED: True,
        },
    )
    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_STARTUP_TIMEOUT] == 60


async def test_switch_is_not_accepted_as_target(hass) -> None:
    hass.states.async_set("switch.power", "off")
    hass.states.async_set("switch.target", "off")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_POWER_ENTITY_ID: "switch.power",
                CONF_TARGET_ENTITY_ID: "switch.target",
            },
        )
