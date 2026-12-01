"""Shared entity and device identity."""

from homeassistant.const import CONF_NAME
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_CONNECTION, DOMAIN


class PT32Entity(CoordinatorEntity):
    """Keep local and cloud entities separately selectable."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, suffix: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.entry
        self._attr_unique_id = f"{entry.entry_id}_{suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="ELEKTROBOCK",
            model="PT32 WiFi",
            name=entry.data.get(CONF_NAME, entry.title),
        )

    @property
    def extra_state_attributes(self):
        state = self.coordinator.data
        return {
            "connection": self.coordinator.entry.data[CONF_CONNECTION],
            "program": state.program,
            "automatic": state.automatic,
            "holiday": state.holiday,
            "holiday_planned": state.holiday_planned,
            "summer_mode": state.summer,
            "geofencing_active": state.geofencing_active,
        }
