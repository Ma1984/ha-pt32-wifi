"""ELEKTROBOCK PT32 WiFi, with separate local and cloud entries."""

import logging
import ssl

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import CloudAccount, PT32Client
from .const import CLOUD, CONF_CONNECTION, CONF_SERIAL
from .coordinator import PT32Coordinator
from .protocol import InvalidAuth, PT32Error
from .transport import CloudTransport, LocalTransport

PLATFORMS = [Platform.CLIMATE, Platform.SENSOR]
_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Validate the configured connection before exposing any entities."""
    account = None
    try:
        if entry.data[CONF_CONNECTION] == CLOUD:
            account = CloudAccount(async_get_clientsession(hass), entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
            device = next((item for item in await account.devices() if item.serial == entry.data[CONF_SERIAL]), None)
            if device is None:
                raise ConfigEntryNotReady("The configured PT32 WiFi is no longer in this account")
            context = await hass.async_add_executor_job(ssl.create_default_context)
            transport = CloudTransport(device.serial, device.mqtt_password, context, async_get_clientsession(hass))
        else:
            transport = LocalTransport(entry.data[CONF_HOST], entry.data[CONF_PORT])
        coordinator = PT32Coordinator(hass, entry, PT32Client(transport), account)
        await coordinator.async_config_entry_first_refresh()
    except InvalidAuth as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except PT32Error as err:
        raise ConfigEntryNotReady(str(err)) from err
    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """All transport sessions close after each operation."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
