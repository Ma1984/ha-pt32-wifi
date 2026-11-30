"""A temperature sensor suitable for history and automations."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfTemperature

from .entity import PT32Entity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([PT32Temperature(entry.runtime_data)])


class PT32Temperature(PT32Entity, SensorEntity):
    """Use the same poll as the climate entity."""

    _attr_translation_key = "temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "temperature")

    @property
    def native_value(self):
        return self.coordinator.data.current_temperature
