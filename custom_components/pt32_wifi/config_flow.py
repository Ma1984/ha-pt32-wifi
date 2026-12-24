"""Configure local IP/port or cloud account/device through the UI."""

import logging
import ssl

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import CloudAccount, PT32Client
from .const import CLOUD, CONF_CONNECTION, CONF_HEAT_ONLY, CONF_ON_DEMAND, CONF_POLL_INTERVAL, CONF_SERIAL, DEFAULT_CLOUD_INTERVAL, DEFAULT_LOCAL_INTERVAL, DEFAULT_PORT, DOMAIN, LOCAL
from .protocol import CannotConnect, InvalidAuth, PT32Error, UnsupportedResponse
from .transport import CloudTransport, LocalTransport

_LOGGER = logging.getLogger(__name__)


def _local_schema(defaults=None):
    defaults = defaults or {}
    return vol.Schema({
        vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "")): str,
        vol.Required(CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
        vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, "PT32 WiFi Local")): str,
    })


def _cloud_schema():
    return vol.Schema({
        vol.Required(CONF_USERNAME): str,
        vol.Required(CONF_PASSWORD): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
    })


def _error_key(error):
    if isinstance(error, InvalidAuth):
        return "invalid_auth"
    if isinstance(error, UnsupportedResponse):
        return "unsupported_response"
    return "cannot_connect"


class PT32WifiConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Validate either path before creating an entry."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        return self.async_show_menu(step_id="user", menu_options=[LOCAL, CLOUD])

    async def async_step_local(self, user_input=None):
        errors = {}
        if user_input is not None:
            user_input = dict(user_input)
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            try:
                if not user_input[CONF_HOST] or "://" in user_input[CONF_HOST] or "/" in user_input[CONF_HOST]:
                    raise CannotConnect("Enter an IP address or hostname without a URL scheme")
                await PT32Client(LocalTransport(user_input[CONF_HOST], user_input[CONF_PORT])).read()
            except PT32Error as err:
                errors["base"] = _error_key(err)
            else:
                unique_id = f"local_{user_input[CONF_HOST].casefold()}_{user_input[CONF_PORT]}"
                await self.async_set_unique_id(unique_id)
                if self.source == config_entries.SOURCE_RECONFIGURE:
                    entry = self._get_reconfigure_entry()
                    if any(item.unique_id == unique_id and item.entry_id != entry.entry_id for item in self._async_current_entries()):
                        return self.async_abort(reason="already_configured")
                    return self.async_update_reload_and_abort(entry, data_updates=user_input, unique_id=unique_id, title=user_input[CONF_NAME])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=user_input[CONF_NAME], data={**user_input, CONF_CONNECTION: LOCAL})
        defaults = user_input
        if defaults is None and self.source == config_entries.SOURCE_RECONFIGURE:
            defaults = dict(self._get_reconfigure_entry().data)
        return self.async_show_form(step_id=LOCAL, data_schema=_local_schema(defaults), errors=errors)

    async def async_step_cloud(self, user_input=None):
        errors = {}
        if user_input is not None:
            user_input = dict(user_input)
            user_input[CONF_USERNAME] = user_input[CONF_USERNAME].strip()
            try:
                account = CloudAccount(
                    async_get_clientsession(self.hass),
                    user_input[CONF_USERNAME],
                    user_input[CONF_PASSWORD]
                )
                self._devices = await account.devices()
                if not self._devices:
                    errors["base"] = "no_devices"
                elif self.source in (config_entries.SOURCE_REAUTH, config_entries.SOURCE_RECONFIGURE):
                    entry = self._get_reauth_entry() if self.source == config_entries.SOURCE_REAUTH else self._get_reconfigure_entry()
                    device = next((item for item in self._devices if item.serial == entry.data[CONF_SERIAL]), None)
                    if device is None:
                        errors["base"] = "device_not_in_account"
                    else:
                        await self._async_validate_device(device)
                        return self.async_update_reload_and_abort(entry, data_updates=user_input)
            except PT32Error as err:
                errors["base"] = _error_key(err)
            else:
                if not errors:
                    self._credentials = dict(user_input)
                    return await self.async_step_device()
        return self.async_show_form(step_id=CLOUD, data_schema=_cloud_schema(), errors=errors)

    async def async_step_device(self, user_input=None):
        errors = {}
        if user_input is not None:
            device = next((item for item in self._devices if str(item.serial) == user_input[CONF_SERIAL]), None)
            if device is None:
                return self.async_abort(reason="device_not_in_account")
            await self.async_set_unique_id(f"cloud_{device.serial}")
            self._abort_if_unique_id_configured()
            try:
                await self._async_validate_device(device)
            except PT32Error as err:
                errors["base"] = _error_key(err)
            else:
                title = f"{device.name} Cloud"
                return self.async_create_entry(title=title, data={**self._credentials, CONF_CONNECTION: CLOUD, CONF_SERIAL: device.serial, CONF_NAME: title})
        devices = {str(item.serial): f"{item.name} ({item.serial:06d})" for item in self._devices}
        return self.async_show_form(step_id="device", data_schema=vol.Schema({vol.Required(CONF_SERIAL): vol.In(devices)}), errors=errors)

    async def _async_validate_device(self, device):
        context = await self.hass.async_add_executor_job(ssl.create_default_context)
        try:
            return await PT32Client(CloudTransport(device.serial, device.mqtt_password, context)).read()
        except PT32Error as err:
            _LOGGER.warning("PT32 cloud status validation failed: %s", err)
            raise

    async def async_step_reauth(self, entry_data):
        return await self.async_step_cloud()

    async def async_step_reconfigure(self, user_input=None):
        entry = self._get_reconfigure_entry()
        if entry.data[CONF_CONNECTION] == LOCAL:
            return await self.async_step_local(user_input)
        return await self.async_step_cloud(user_input)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return PT32OptionsFlow()


class PT32OptionsFlow(config_entries.OptionsFlow):
    """Adjust polling, on-demand communication and optional MANU-only operation."""

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        cloud = self.config_entry.data[CONF_CONNECTION] == CLOUD
        default = DEFAULT_CLOUD_INTERVAL if cloud else DEFAULT_LOCAL_INTERVAL
        current = self.config_entry.options.get(CONF_POLL_INTERVAL, default)
        schema = vol.Schema({
            vol.Required(CONF_POLL_INTERVAL, default=current): vol.All(vol.Coerce(int), vol.Range(min=30 if cloud else 10, max=3600)),
            vol.Required(CONF_ON_DEMAND, default=self.config_entry.options.get(CONF_ON_DEMAND, False)): bool,
            vol.Required(CONF_HEAT_ONLY, default=self.config_entry.options.get(CONF_HEAT_ONLY, False)): bool,
        })
        return self.async_show_form(step_id="init", data_schema=schema)
