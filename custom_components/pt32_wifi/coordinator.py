"""Polling and state shared by both thermostat entities."""

from datetime import timedelta
import logging

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CLOUD, CONF_CONNECTION, CONF_HEAT_ONLY, CONF_ON_DEMAND, CONF_POLL_INTERVAL, CONF_SERIAL, DEFAULT_CLOUD_INTERVAL, DEFAULT_LOCAL_INTERVAL, DOMAIN
from .protocol import InvalidAuth, PT32Error

_LOGGER = logging.getLogger(__name__)


class PT32Coordinator(DataUpdateCoordinator):
    """Request fresh status and preserve the previous reading on failure."""

    def __init__(self, hass, entry, client, account=None) -> None:
        self.entry = entry
        self.client = client
        self.account = account
        default_interval = DEFAULT_CLOUD_INTERVAL if entry.data[CONF_CONNECTION] == CLOUD else DEFAULT_LOCAL_INTERVAL
        interval = entry.options.get(CONF_POLL_INTERVAL, entry.data.get(CONF_POLL_INTERVAL, default_interval))
        # Without an interval HA connects only at startup, for a control or for homeassistant.update_entity.
        update_interval = None if entry.options.get(CONF_ON_DEMAND, False) else timedelta(seconds=interval)
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=update_interval)

    async def _async_update_data(self):
        try:
            try:
                state = await self.client.read()
            except InvalidAuth:
                if self.account is None:
                    raise
                devices = await self.account.devices()
                device = next((item for item in devices if item.serial == self.entry.data[CONF_SERIAL]), None)
                if device is None:
                    raise UpdateFailed("The thermostat is no longer available to this account")
                self.client.transport.password = device.mqtt_password
                state = await self.client.read()
            if self.entry.options.get(CONF_HEAT_ONLY, False) and state.automatic and not (state.off or state.summer or state.geofencing_active):
                state = await self.client.set_automatic(False)
            return state
        except InvalidAuth as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except PT32Error as err:
            raise UpdateFailed(str(err)) from err
