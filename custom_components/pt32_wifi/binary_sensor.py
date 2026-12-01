"""Reported thermostat output state for heating-demand history and automations."""

from homeassistant.components.binary_sensor import BinarySensorEntity

from .entity import PT32Entity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([PT32HeatingDemand(entry.runtime_data)])


class PT32HeatingDemand(PT32Entity, BinarySensorEntity):
    """Report the PT32 relay bit, independently of its target and operating mode."""

    _attr_translation_key = "heating_demand"
    _attr_icon = "mdi:radiator"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "heating_demand")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.heating
