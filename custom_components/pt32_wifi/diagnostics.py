"""Provide protocol diagnostics without account or network credentials."""

from .const import CONF_CONNECTION, VERSION


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    state = coordinator.data
    return {
        "integration_version": VERSION,
        "connection": entry.data[CONF_CONNECTION],
        "last_update_success": coordinator.last_update_success,
        "mqtt_exchange": getattr(coordinator.client.transport, "last_exchange", {}),
        "state": None if state is None else {
            "current_temperature": state.current_temperature,
            "target_temperature": state.target_temperature,
            "automatic": state.automatic,
            "off": state.off,
            "summer": state.summer,
            "geofencing_active": state.geofencing_active,
            "program": state.program,
            "status_payload": state.raw_payload.hex(),
        },
    }
