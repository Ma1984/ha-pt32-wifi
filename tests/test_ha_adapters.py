"""Unit-test HA adapters with small API doubles, not a running HA installation."""

import asyncio
from enum import IntFlag, StrEnum
import importlib
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

PACKAGE = Path(__file__).resolve().parents[1] / "custom_components/pt32_wifi"


class HomeAssistantError(Exception):
    pass


class ConfigEntryAuthFailed(HomeAssistantError):
    pass


class ConfigEntryNotReady(HomeAssistantError):
    pass


class UpdateFailed(HomeAssistantError):
    pass


class HVACMode(StrEnum):
    HEAT = "heat"
    AUTO = "auto"
    OFF = "off"


class HVACAction(StrEnum):
    HEATING = "heating"
    IDLE = "idle"
    OFF = "off"


class ClimateFeature(IntFlag):
    TARGET_TEMPERATURE = 1


class FlowBase:
    def __init_subclass__(cls, **kwargs):
        pass

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_abort(self, **kwargs):
        return {"type": "abort", **kwargs}

    async def async_set_unique_id(self, unique_id):
        self.unique_id = unique_id

    def _get_reconfigure_entry(self):
        return self.entry

    def _get_reauth_entry(self):
        return self.entry

    def _async_current_entries(self):
        return self.entries

    def async_update_reload_and_abort(self, entry, **kwargs):
        self.updated = (entry, kwargs)
        return {"type": "abort", "reason": "updated"}


class CoordinatorEntity:
    def __init__(self, coordinator):
        self.coordinator = coordinator

    @property
    def available(self):
        return self.coordinator.last_update_success


class DataUpdateCoordinator:
    def __init__(self, hass, logger, **kwargs):
        self.config_entry = kwargs["config_entry"]
        self.update_interval = kwargs["update_interval"]


def module(name, **attributes):
    result = types.ModuleType(name)
    result.__dict__.update(attributes)
    return result


def load_adapters(name, modern=True):
    """Substitute only HA interfaces; load the actual integration's logic."""
    spec = importlib.util.spec_from_file_location(name, PACKAGE / "__init__.py", submodule_search_locations=[str(PACKAGE)])
    namespace = importlib.util.module_from_spec(spec)
    sys.modules[name] = namespace
    climate_base = type("ClimateEntity", (), {"native_temperature_unit": property(lambda self: None)} if modern else {})
    constants = {key: key.removeprefix("CONF_").lower() for key in ("CONF_HOST", "CONF_NAME", "CONF_PASSWORD", "CONF_PORT", "CONF_USERNAME")}
    constants.update(ATTR_TEMPERATURE="temperature", PRECISION_TENTHS=0.1, UnitOfTemperature=types.SimpleNamespace(CELSIUS="°C"),
                     Platform=types.SimpleNamespace(CLIMATE="climate", SENSOR="sensor", BINARY_SENSOR="binary_sensor"))
    vol = module("voluptuous", Schema=lambda schema: schema, Required=lambda key, **kwargs: key, In=lambda values: values, All=lambda *args: args, Coerce=lambda x: x, Range=lambda **kwargs: kwargs)
    selector = types.SimpleNamespace(TextSelector=lambda config: str, TextSelectorConfig=lambda **kwargs: kwargs, TextSelectorType=types.SimpleNamespace(PASSWORD="password"))
    entries = module("homeassistant.config_entries", ConfigEntry=types.SimpleNamespace, ConfigFlow=FlowBase, OptionsFlow=FlowBase,
                     SOURCE_RECONFIGURE="reconfigure", SOURCE_REAUTH="reauth")
    modules = {
        "voluptuous": vol,
        "homeassistant": module("homeassistant", config_entries=entries),
        "homeassistant.config_entries": entries,
        "homeassistant.components": module("homeassistant.components"),
        "homeassistant.components.climate": module("homeassistant.components.climate", ClimateEntity=climate_base, ClimateEntityFeature=ClimateFeature,
                                                   HVACMode=HVACMode, HVACAction=HVACAction, ATTR_HVAC_MODE="hvac_mode"),
        "homeassistant.components.sensor": module("homeassistant.components.sensor", SensorEntity=type("SensorEntity", (), {}),
                                                  SensorDeviceClass=types.SimpleNamespace(TEMPERATURE="temperature"), SensorStateClass=types.SimpleNamespace(MEASUREMENT="measurement")),
        "homeassistant.components.binary_sensor": module("homeassistant.components.binary_sensor", BinarySensorEntity=type("BinarySensorEntity", (), {})),
        "homeassistant.const": module("homeassistant.const", **constants),
        "homeassistant.core": module("homeassistant.core", HomeAssistant=object, callback=lambda fn: fn),
        "homeassistant.exceptions": module("homeassistant.exceptions", HomeAssistantError=HomeAssistantError,
                                            ConfigEntryAuthFailed=ConfigEntryAuthFailed, ConfigEntryNotReady=ConfigEntryNotReady),
        "homeassistant.helpers": module("homeassistant.helpers", selector=selector),
        "homeassistant.helpers.aiohttp_client": module("homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: None),
        "homeassistant.helpers.device_registry": module("homeassistant.helpers.device_registry", DeviceInfo=dict),
        "homeassistant.helpers.update_coordinator": module("homeassistant.helpers.update_coordinator", CoordinatorEntity=CoordinatorEntity, DataUpdateCoordinator=DataUpdateCoordinator, UpdateFailed=UpdateFailed),
    }
    with patch.dict(sys.modules, modules):
        climate = importlib.import_module(name + ".climate")
        flow = importlib.import_module(name + ".config_flow")
        coordinator = importlib.import_module(name + ".coordinator")
        protocol = importlib.import_module(name + ".protocol")
        importlib.import_module(name + ".sensor")
        importlib.import_module(name + ".binary_sensor")
        spec.loader.exec_module(namespace)
    return climate, flow, coordinator, protocol


climate, flow, coordinator_module, protocol = load_adapters("pt32_ha_adapter_test")
old_climate, _, _, old_protocol = load_adapters("pt32_ha_legacy_test", modern=False)
STATUS = bytes((21, 18, 0x37, 2, 1, 44, 0x40, 0))


class ClimateAdapterTests(unittest.IsolatedAsyncioTestCase):
    def make_entity(self):
        entry = types.SimpleNamespace(entry_id="entry", data={"connection": "cloud"}, options={}, title="PT32")
        client = types.SimpleNamespace(set_temperature=AsyncMock(), set_automatic=AsyncMock())
        coordinator = types.SimpleNamespace(entry=entry, data=protocol.decode_status(STATUS), client=client, async_request_refresh=AsyncMock(), async_set_updated_data=Mock())
        return climate.PT32Climate(coordinator), coordinator

    async def test_limits_are_advertised_and_rejected_before_any_client_call(self):
        entity, coordinator = self.make_entity()
        self.assertEqual((entity._attr_min_temp, entity._attr_max_temp), (10, 30))
        for temperature in [9.5, 30.5, float("nan"), True, None]:
            with self.subTest(value=temperature), self.assertRaises(HomeAssistantError):
                await entity.async_set_temperature(temperature=temperature)
        coordinator.client.set_temperature.assert_not_awaited()
        coordinator.client.set_automatic.assert_not_awaited()
        coordinator.async_request_refresh.assert_not_awaited()

    async def test_confirmed_temperature_updates_shared_state(self):
        entity, coordinator = self.make_entity()
        updated = bytearray(STATUS)
        updated[5] = 45
        state = protocol.decode_status(updated)
        coordinator.client.set_temperature.return_value = state
        await entity.async_set_temperature(temperature=22.5, hvac_mode=HVACMode.AUTO)
        coordinator.client.set_temperature.assert_awaited_once_with(22.5)
        coordinator.client.set_automatic.assert_not_awaited()
        coordinator.async_set_updated_data.assert_called_once_with(state)

    async def test_unsupported_mode_does_not_silently_change_temperature(self):
        entity, coordinator = self.make_entity()
        with self.assertRaises(HomeAssistantError):
            await entity.async_set_temperature(temperature=22.5, hvac_mode=HVACMode.OFF)
        coordinator.client.set_temperature.assert_not_awaited()

    async def test_unconfirmed_write_refreshes_without_claiming_success(self):
        entity, coordinator = self.make_entity()
        coordinator.client.set_temperature.side_effect = protocol.WriteUnconfirmed("Unconfirmed")
        with self.assertRaises(HomeAssistantError):
            await entity.async_set_temperature(temperature=22.5)
        coordinator.async_request_refresh.assert_awaited_once()
        coordinator.async_set_updated_data.assert_not_called()

    async def test_modern_and_legacy_temperature_bindings(self):
        entity, coordinator = self.make_entity()
        self.assertEqual(entity.native_current_temperature, 21.7)
        self.assertEqual(entity.native_target_temperature, 22)
        self.assertEqual(entity._attr_native_temperature_unit, "°C")
        self.assertNotIn("current_temperature", climate.PT32Climate.__dict__)
        coordinator.data = old_protocol.decode_status(STATUS)
        old = old_climate.PT32Climate(coordinator)
        self.assertEqual(old.current_temperature, 21.7)
        self.assertEqual(old.target_temperature, 22)
        self.assertEqual(old._attr_temperature_unit, "°C")

    async def test_mode_selection_is_exposed_as_auto_and_heat(self):
        entity, coordinator = self.make_entity()
        self.assertEqual(entity.hvac_modes, [HVACMode.AUTO, HVACMode.HEAT])
        raw = bytearray(STATUS)
        raw[4] &= ~1
        coordinator.data = protocol.decode_status(raw)
        self.assertEqual(entity.hvac_mode, HVACMode.HEAT)
        self.assertEqual(entity.hvac_modes, [HVACMode.AUTO, HVACMode.HEAT])

    async def test_selecting_manual_never_calls_the_setpoint_method(self):
        entity, coordinator = self.make_entity()
        raw = bytearray(STATUS)
        raw[4] &= ~1
        manual = protocol.decode_status(raw)
        coordinator.client.set_automatic.return_value = manual
        await entity.async_set_hvac_mode(HVACMode.HEAT)
        coordinator.client.set_automatic.assert_awaited_once_with(False)
        coordinator.client.set_temperature.assert_not_awaited()
        coordinator.async_set_updated_data.assert_called_once_with(manual)

    async def test_selecting_auto_reports_the_program_target_without_overriding_it(self):
        entity, coordinator = self.make_entity()
        raw = bytearray(STATUS)
        raw[4] &= ~1
        coordinator.data = protocol.decode_status(raw)
        raw[4], raw[5] = 1, 36
        automatic = protocol.decode_status(raw)
        coordinator.client.set_automatic.return_value = automatic
        await entity.async_set_hvac_mode(HVACMode.AUTO)
        coordinator.client.set_automatic.assert_awaited_once_with(True)
        coordinator.client.set_temperature.assert_not_awaited()
        coordinator.async_set_updated_data.assert_called_once_with(automatic)

    async def test_temperature_with_a_different_mode_requires_separate_actions(self):
        entity, coordinator = self.make_entity()
        with self.assertRaises(HomeAssistantError):
            await entity.async_set_temperature(temperature=22.5, hvac_mode=HVACMode.HEAT)
        coordinator.client.set_automatic.assert_not_awaited()
        coordinator.client.set_temperature.assert_not_awaited()

    async def test_temperature_does_not_reapply_a_stale_ha_mode(self):
        entity, coordinator = self.make_entity()
        raw = bytearray(STATUS)
        raw[4], raw[5] = 0, 45
        actual = protocol.decode_status(raw)
        coordinator.client.set_temperature.return_value = actual
        await entity.async_set_temperature(temperature=22.5, hvac_mode=HVACMode.AUTO)
        coordinator.client.set_temperature.assert_awaited_once_with(22.5)
        coordinator.client.set_automatic.assert_not_awaited()
        coordinator.async_set_updated_data.assert_called_once_with(actual)

    async def test_unconfirmed_mode_write_refreshes_and_never_claims_success(self):
        entity, coordinator = self.make_entity()
        coordinator.client.set_automatic.side_effect = protocol.WriteUnconfirmed("Mode unconfirmed")
        with self.assertRaises(HomeAssistantError):
            await entity.async_set_hvac_mode(HVACMode.HEAT)
        coordinator.client.set_automatic.assert_awaited_once_with(False)
        coordinator.async_request_refresh.assert_awaited_once()
        coordinator.async_set_updated_data.assert_not_called()
        coordinator.client.set_temperature.assert_not_awaited()

    async def test_off_and_unsupported_modes_are_not_written(self):
        entity, coordinator = self.make_entity()
        for mode in [HVACMode.OFF, "cool", "manual"]:
            with self.subTest(mode=mode), self.assertRaises(HomeAssistantError):
                await entity.async_set_hvac_mode(mode)
        coordinator.client.set_automatic.assert_not_awaited()

    async def test_off_and_summer_states_do_not_offer_unsupported_activation(self):
        entity, coordinator = self.make_entity()
        for index, bit in [(6, 4), (7, 2)]:
            raw = bytearray(STATUS)
            raw[index] |= bit
            coordinator.data = protocol.decode_status(raw)
            self.assertEqual(entity.hvac_mode, HVACMode.OFF)
            self.assertEqual(entity.hvac_modes, [HVACMode.OFF])


class ConfigFlowAdapterTests(unittest.IsolatedAsyncioTestCase):
    def make_flow(self, source="reconfigure", cloud=False):
        instance = flow.PT32WifiConfigFlow()
        data = {"connection": "cloud", "serial": 123456} if cloud else {"connection": "local", "host": "192.168.1.10", "port": 4000, "name": "PT32"}
        instance.entry = types.SimpleNamespace(entry_id="original", data=data, unique_id="cloud_123456" if cloud else "local_192.168.1.10_4000")
        instance.entries = [instance.entry]
        instance.source = source
        instance.updated = None
        instance.hass = object()
        return instance

    async def test_reconfiguration_updates_address_identity_and_title_together(self):
        instance = self.make_flow()
        user_input = {"host": " 192.168.1.11 ", "port": 4000, "name": "PT32 Local"}
        with patch.object(flow.PT32Client, "read", AsyncMock()):
            await instance.async_step_local(user_input)
        entry, changes = instance.updated
        self.assertEqual(entry.entry_id, "original")
        self.assertEqual(changes["unique_id"], "local_192.168.1.11_4000")
        self.assertEqual(changes["data_updates"]["host"], "192.168.1.11")
        self.assertEqual(changes["title"], "PT32 Local")
        self.assertEqual(user_input["host"], " 192.168.1.11 ")

    async def test_reconfiguration_rejects_another_existing_local_entry(self):
        instance = self.make_flow()
        instance.entries.append(types.SimpleNamespace(entry_id="other", unique_id="local_192.168.1.11_4000"))
        with patch.object(flow.PT32Client, "read", AsyncMock()):
            result = await instance.async_step_local({"host": "192.168.1.11", "port": 4000, "name": "PT32"})
        self.assertEqual(result["reason"], "already_configured")
        self.assertIsNone(instance.updated)

    async def test_reauth_must_validate_mqtt_before_saving_credentials(self):
        instance = self.make_flow(source="reauth", cloud=True)
        device = types.SimpleNamespace(serial=123456)
        instance._async_validate_device = AsyncMock(side_effect=protocol.InvalidAuth("MQTT rejected credentials"))
        with patch.object(flow.CloudAccount, "devices", AsyncMock(return_value=[device])):
            result = await instance.async_step_cloud({"username": "user", "password": "secret"})
        self.assertEqual(result["errors"], {"base": "invalid_auth"})
        instance._async_validate_device.assert_awaited_once_with(device)
        self.assertIsNone(instance.updated)

    async def test_valid_reauth_updates_the_existing_entry(self):
        instance = self.make_flow(source="reauth", cloud=True)
        device = types.SimpleNamespace(serial=123456)
        instance._async_validate_device = AsyncMock()
        with patch.object(flow.CloudAccount, "devices", AsyncMock(return_value=[device])):
            await instance.async_step_cloud({"username": " user ", "password": "secret"})
        self.assertEqual(instance.updated[0].entry_id, "original")
        self.assertEqual(instance.updated[1]["data_updates"]["username"], "user")
        instance._async_validate_device.assert_awaited_once_with(device)

    async def test_reauth_cannot_switch_to_an_account_without_the_device(self):
        instance = self.make_flow(source="reauth", cloud=True)
        instance._async_validate_device = AsyncMock()
        with patch.object(flow.CloudAccount, "devices", AsyncMock(return_value=[types.SimpleNamespace(serial=654321)])):
            result = await instance.async_step_cloud({"username": "user", "password": "secret"})
        self.assertEqual(result["errors"], {"base": "device_not_in_account"})
        instance._async_validate_device.assert_not_awaited()
        self.assertIsNone(instance.updated)


class CoordinatorAdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_cloud_reauthentication_refreshes_device_secret_and_binds_lifecycle(self):
        entry = types.SimpleNamespace(data={"connection": "cloud", "serial": 123456}, options={})
        state = protocol.decode_status(STATUS)
        client = types.SimpleNamespace(transport=types.SimpleNamespace(password="old"), read=AsyncMock(side_effect=[protocol.InvalidAuth("expired"), state]))
        account = types.SimpleNamespace(devices=AsyncMock(return_value=[types.SimpleNamespace(serial=123456, mqtt_password="new")]))
        coordinator = coordinator_module.PT32Coordinator(object(), entry, client, account)
        self.assertIs(coordinator.config_entry, entry)
        self.assertEqual(coordinator.update_interval.total_seconds(), 60)
        self.assertIs(await coordinator._async_update_data(), state)
        self.assertEqual(client.transport.password, "new")
        self.assertEqual(client.read.await_count, 2)

    async def test_on_demand_disables_periodic_polling_and_overrides_a_saved_interval(self):
        for connection in ("cloud", "local"):
            for options, seconds in [({"poll_interval": 120}, 120), ({"on_demand": False, "poll_interval": 120}, 120), ({"on_demand": True, "poll_interval": 120}, None)]:
                with self.subTest(connection=connection, options=options):
                    entry = types.SimpleNamespace(data={"connection": connection}, options=options)
                    state = protocol.decode_status(STATUS)
                    client = types.SimpleNamespace(read=AsyncMock(return_value=state))
                    coordinator = coordinator_module.PT32Coordinator(object(), entry, client)
                    interval = coordinator.update_interval
                    self.assertEqual(None if interval is None else interval.total_seconds(), seconds)
                    # An explicit refresh still reads the device.
                    self.assertIs(await coordinator._async_update_data(), state)
                    client.read.assert_awaited_once()


class HeatOnlyAdapterTests(unittest.IsolatedAsyncioTestCase):
    make_entity = ClimateAdapterTests.make_entity

    def make_manual_state(self):
        raw = bytearray(STATUS)
        raw[4] &= ~1
        return protocol.decode_status(raw)

    async def test_heat_only_exposes_heat_and_translates_a_cached_auto_request(self):
        entity, coordinator = self.make_entity()
        coordinator.entry.options["heat_only"] = True
        # Report actual state until the device confirms the requested change.
        self.assertEqual(entity.hvac_mode, HVACMode.AUTO)
        self.assertEqual(entity.hvac_modes, [HVACMode.HEAT])
        manual = self.make_manual_state()
        coordinator.client.set_automatic.return_value = manual
        await entity.async_set_hvac_mode(HVACMode.AUTO)
        coordinator.client.set_automatic.assert_awaited_once_with(False)
        coordinator.client.set_temperature.assert_not_awaited()
        coordinator.async_set_updated_data.assert_called_once_with(manual)

    async def test_heat_only_temperature_selects_manual_before_setting_target(self):
        entity, coordinator = self.make_entity()
        coordinator.entry.options["heat_only"] = True
        calls = Mock()
        calls.attach_mock(coordinator.client.set_automatic, "mode")
        calls.attach_mock(coordinator.client.set_temperature, "temperature")
        manual = self.make_manual_state()
        coordinator.client.set_temperature.return_value = manual
        await entity.async_set_temperature(temperature=22.5, hvac_mode=HVACMode.AUTO)
        self.assertEqual([(call[0], call.args) for call in calls.mock_calls], [("mode", (False,)), ("temperature", (22.5,))])
        coordinator.async_set_updated_data.assert_called_once_with(manual)

    async def test_heat_only_invalid_target_never_changes_mode(self):
        entity, coordinator = self.make_entity()
        coordinator.entry.options["heat_only"] = True
        with self.assertRaises(HomeAssistantError):
            await entity.async_set_temperature(temperature=9)
        coordinator.client.set_automatic.assert_not_awaited()
        coordinator.client.set_temperature.assert_not_awaited()

    async def test_heat_only_failed_mode_change_stops_temperature_write(self):
        entity, coordinator = self.make_entity()
        coordinator.entry.options["heat_only"] = True
        coordinator.client.set_automatic.side_effect = protocol.WriteUnconfirmed("Mode not confirmed")
        with self.assertRaises(HomeAssistantError):
            await entity.async_set_temperature(temperature=22)
        coordinator.client.set_temperature.assert_not_awaited()
        coordinator.async_request_refresh.assert_awaited_once()
        coordinator.async_set_updated_data.assert_not_called()

    async def test_options_default_to_disabled_and_preserve_saved_choice(self):
        for saved in ({}, {"heat_only": True, "poll_interval": 120}, {"on_demand": True, "poll_interval": 60}):
            instance = flow.PT32OptionsFlow()
            instance.config_entry = types.SimpleNamespace(data={"connection": "cloud"}, options=saved)
            with patch.object(flow.vol, "Required", wraps=flow.vol.Required) as required:
                result = await instance.async_step_init()
            self.assertIs(result["data_schema"]["heat_only"], bool)
            self.assertIn(unittest.mock.call("heat_only", default=saved.get("heat_only", False)), required.call_args_list)
            self.assertIs(result["data_schema"]["on_demand"], bool)
            self.assertIn(unittest.mock.call("on_demand", default=saved.get("on_demand", False)), required.call_args_list)
            instance.async_create_entry = Mock(return_value={"type": "create_entry"})
            options = {"poll_interval": 120, "on_demand": True, "heat_only": True}
            await instance.async_step_init(options)
            instance.async_create_entry.assert_called_once_with(title="", data=options)

    async def test_coordinator_enforces_manual_after_read_authentication_recovery(self):
        entry = types.SimpleNamespace(data={"connection": "cloud", "serial": 123456}, options={"heat_only": True})
        automatic = protocol.decode_status(STATUS)
        manual = self.make_manual_state()
        client = types.SimpleNamespace(transport=types.SimpleNamespace(password="old"),
                                       read=AsyncMock(side_effect=[protocol.InvalidAuth("expired"), automatic]), set_automatic=AsyncMock(return_value=manual))
        account = types.SimpleNamespace(devices=AsyncMock(return_value=[types.SimpleNamespace(serial=123456, mqtt_password="new")]))
        coordinator = coordinator_module.PT32Coordinator(object(), entry, client, account)
        self.assertIs(await coordinator._async_update_data(), manual)
        client.set_automatic.assert_awaited_once_with(False)
        self.assertEqual(client.read.await_count, 2)

    async def test_coordinator_does_not_override_inactive_states_or_write_when_option_is_off(self):
        for enabled, index, mask in [(True, 6, 4), (True, 7, 2), (True, 7, 0x40), (False, 7, 0)]:
            raw = bytearray(STATUS)
            raw[index] |= mask
            state = protocol.decode_status(raw)
            entry = types.SimpleNamespace(data={"connection": "cloud"}, options={"heat_only": enabled})
            client = types.SimpleNamespace(read=AsyncMock(return_value=state), set_automatic=AsyncMock())
            coordinator = coordinator_module.PT32Coordinator(object(), entry, client)
            self.assertIs(await coordinator._async_update_data(), state)
            client.set_automatic.assert_not_awaited()

    async def test_coordinator_does_not_claim_manual_if_enforcement_fails(self):
        entry = types.SimpleNamespace(data={"connection": "cloud"}, options={"heat_only": True})
        client = types.SimpleNamespace(read=AsyncMock(return_value=protocol.decode_status(STATUS)),
                                       set_automatic=AsyncMock(side_effect=protocol.WriteUnconfirmed("Unconfirmed")))
        coordinator = coordinator_module.PT32Coordinator(object(), entry, client)
        with self.assertRaises(UpdateFailed):
            await coordinator._async_update_data()
        client.set_automatic.assert_awaited_once_with(False)


if __name__ == "__main__":
    unittest.main()
