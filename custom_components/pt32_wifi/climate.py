"""Current temperature and confirmed target-temperature control."""

from homeassistant.components.climate import ATTR_HVAC_MODE, ClimateEntity, ClimateEntityFeature, HVACAction, HVACMode
from homeassistant.const import ATTR_TEMPERATURE, PRECISION_TENTHS, UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError

from .entity import PT32Entity
from .const import CONF_HEAT_ONLY
from .protocol import MAX_TEMPERATURE, MIN_TEMPERATURE, PT32Error, validate_temperature


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([PT32Climate(entry.runtime_data)])


class PT32Climate(PT32Entity, ClimateEntity):
    """Expose separate setpoint and AUTO/MANU controls; the device runs schedules."""

    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_precision = PRECISION_TENTHS
    _attr_target_temperature_step = 0.5
    _attr_min_temp = MIN_TEMPERATURE
    _attr_max_temp = MAX_TEMPERATURE
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE
    _enable_turn_on_off_backwards_compatibility = False

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "thermostat")

    @property
    def heat_only(self):
        return self.coordinator.entry.options.get(CONF_HEAT_ONLY, False)

    @property
    def native_current_temperature(self):
        return self.coordinator.data.current_temperature

    @property
    def native_target_temperature(self):
        return self.coordinator.data.target_temperature

    # Support older HA releases without overriding deprecated properties on new HA.
    if not hasattr(ClimateEntity, "native_temperature_unit"):
        _attr_temperature_unit = UnitOfTemperature.CELSIUS
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    @property
    def hvac_mode(self):
        state = self.coordinator.data
        if state.off or state.summer:
            return HVACMode.OFF
        return HVACMode.AUTO if state.automatic else HVACMode.HEAT

    @property
    def hvac_modes(self):
        if self.hvac_mode == HVACMode.OFF:
            return [HVACMode.OFF]
        if self.heat_only:
            return [HVACMode.HEAT]
        # HA uses HEAT for the device's fixed-setpoint MANU mode.
        return [HVACMode.AUTO, HVACMode.HEAT]

    @property
    def hvac_action(self):
        state = self.coordinator.data
        if state.off or state.summer:
            return HVACAction.OFF
        return HVACAction.HEATING if state.heating else HVACAction.IDLE

    async def async_set_temperature(self, **kwargs) -> None:
        if (ATTR_HVAC_MODE in kwargs and kwargs[ATTR_HVAC_MODE] != self.hvac_mode
                and not (self.heat_only and kwargs[ATTR_HVAC_MODE] in (HVACMode.AUTO, HVACMode.HEAT))):
            raise HomeAssistantError("Change AUTO/MANU separately with climate.set_hvac_mode; setting a temperature preserves the current operating mode")
        if ATTR_TEMPERATURE not in kwargs:
            return
        try:
            temperature = kwargs[ATTR_TEMPERATURE]
            validate_temperature(temperature)
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        try:
            if self.heat_only:
                await self.coordinator.client.set_automatic(False)
            state = await self.coordinator.client.set_temperature(temperature)
        except PT32Error as err:
            await self.coordinator.async_request_refresh()
            raise HomeAssistantError(str(err)) from err
        self.coordinator.async_set_updated_data(state)

    async def async_set_hvac_mode(self, hvac_mode) -> None:
        if hvac_mode == HVACMode.OFF and self.hvac_mode == HVACMode.OFF:
            return
        if hvac_mode not in (HVACMode.AUTO, HVACMode.HEAT):
            raise HomeAssistantError("Only AUTO and MANU are supported; MANU is shown as Heat in Home Assistant")
        if self.heat_only:
            hvac_mode = HVACMode.HEAT
        try:
            state = await self.coordinator.client.set_automatic(hvac_mode == HVACMode.AUTO)
        except PT32Error as err:
            await self.coordinator.async_request_refresh()
            raise HomeAssistantError(str(err)) from err
        self.coordinator.async_set_updated_data(state)
