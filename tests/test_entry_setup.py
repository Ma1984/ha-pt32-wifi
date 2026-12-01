"""Exercise actual entry setup, transport creation and entity platform forwarding."""

import asyncio
import sys
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

import test_ha_adapters as adapters
import test_mqtt_framing as framing_tests


integration = sys.modules[adapters.climate.__package__]
transport = integration.transport
sensor = integration.sensor
binary_sensor = integration.binary_sensor
protocol = adapters.protocol
CAPTURED_PAYLOAD = bytes.fromhex("1300000300260020")


class EntrySetupTests(unittest.IsolatedAsyncioTestCase):
    def make_entry(self, cloud=True):
        data = {"connection": "cloud", "serial": 123456, "username": "synthetic-user", "password": "synthetic-password"}
        if not cloud:
            data = {"connection": "local", "host": "127.0.0.1", "port": 4000}
        entry = types.SimpleNamespace(data=data, options={}, entry_id="synthetic-entry", title="PT32", add_update_listener=Mock(return_value=Mock()), async_on_unload=Mock())
        self.entities = []

        async def forward(entry, platforms):
            implementations = {"climate": adapters.climate, "sensor": sensor, "binary_sensor": binary_sensor}
            for name in platforms:
                platform = implementations[name]
                await platform.async_setup_entry(self.hass, entry, self.entities.extend)

        self.hass = types.SimpleNamespace(async_add_executor_job=AsyncMock(return_value=object()),
                                          config_entries=types.SimpleNamespace(async_forward_entry_setups=AsyncMock(side_effect=forward)))
        return entry

    async def refresh(self, coordinator):
        coordinator.data = await coordinator._async_update_data()
        coordinator.last_update_success = True

    async def test_cloud_setup_uses_real_transport_then_reads_and_creates_all_entities(self):
        entry = self.make_entry()
        reader = asyncio.StreamReader()
        reader.feed_data(bytes.fromhex("200200009003000100"))

        def respond(wire):
            self.assertEqual(wire, b"gAIAAA==")
            reader.feed_data(transport.mqtt_packet(0x30, transport._mqtt_string("PTWIFI/O/123456") + b"gAJACBMAAAMAJgAg"))

        writer = framing_tests.PacketWriter(respond)
        device = types.SimpleNamespace(serial=123456, mqtt_password="synthetic-mqtt-password")
        session = object()

        async def first_refresh(coordinator):
            await self.refresh(coordinator)

        with patch.object(integration, "async_get_clientsession", return_value=session), \
             patch.object(integration.CloudAccount, "devices", AsyncMock(return_value=[device])), \
             patch.object(integration.PT32Coordinator, "async_config_entry_first_refresh", first_refresh, create=True), \
             patch.object(transport.asyncio, "open_connection", AsyncMock(return_value=(reader, writer))):
            self.assertTrue(await integration.async_setup_entry(self.hass, entry))

        coordinator = entry.runtime_data
        self.assertIsInstance(coordinator.client.transport, transport.CloudTransport)
        self.assertEqual(coordinator.client.transport.serial, 123456)
        self.assertEqual(coordinator.client.transport.password, device.mqtt_password)
        self.assertIs(coordinator.account.session, session)
        self.assertEqual(coordinator.data.raw_payload, CAPTURED_PAYLOAD)
        self.assertEqual(writer.requests, [b"gAIAAA=="])
        self.hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(entry, ["climate", "sensor", "binary_sensor"])
        entry.add_update_listener.assert_called_once_with(integration._async_reload)
        entry.async_on_unload.assert_called_once_with(entry.add_update_listener.return_value)
        climate_entity, temperature_entity, demand_entity = self.entities
        self.assertIsInstance(climate_entity, adapters.climate.PT32Climate)
        self.assertIsInstance(temperature_entity, sensor.PT32Temperature)
        self.assertIs(climate_entity.coordinator, temperature_entity.coordinator)
        self.assertEqual(climate_entity.native_current_temperature, 19.0)
        self.assertEqual(climate_entity.native_target_temperature, 19.0)
        self.assertEqual(climate_entity.hvac_mode, adapters.HVACMode.HEAT)
        self.assertEqual(temperature_entity.native_value, 19.0)
        self.assertIsInstance(demand_entity, binary_sensor.PT32HeatingDemand)
        self.assertIs(demand_entity.coordinator, coordinator)
        self.assertFalse(demand_entity.is_on)
        self.assertEqual(climate_entity._attr_unique_id, "synthetic-entry_thermostat")
        self.assertEqual(temperature_entity._attr_unique_id, "synthetic-entry_temperature")

    async def test_local_setup_uses_real_local_transport_and_creates_entities(self):
        entry = self.make_entry(cloud=False)
        reader = asyncio.StreamReader()
        reader.feed_data(bytes.fromhex("800240081300000300260020"))
        writes = []
        writer = types.SimpleNamespace(write=writes.append, drain=AsyncMock(), close=Mock(), wait_closed=AsyncMock())

        async def first_refresh(coordinator):
            await self.refresh(coordinator)

        with patch.object(integration.PT32Coordinator, "async_config_entry_first_refresh", first_refresh, create=True), \
             patch.object(transport.asyncio, "open_connection", AsyncMock(return_value=(reader, writer))):
            self.assertTrue(await integration.async_setup_entry(self.hass, entry))
        self.assertIsInstance(entry.runtime_data.client.transport, transport.LocalTransport)
        self.assertIsNone(entry.runtime_data.account)
        self.assertEqual(writes, [bytes.fromhex("80020000")])
        self.assertEqual(len(self.entities), 3)

    async def test_account_authentication_failure_requests_reauth_without_forwarding_platforms(self):
        entry = self.make_entry()
        with patch.object(integration.CloudAccount, "devices", AsyncMock(side_effect=protocol.InvalidAuth("Rejected credentials"))):
            with self.assertRaises(adapters.ConfigEntryAuthFailed):
                await integration.async_setup_entry(self.hass, entry)
        self.hass.config_entries.async_forward_entry_setups.assert_not_awaited()
        self.assertFalse(hasattr(entry, "runtime_data"))

    async def test_account_connection_failure_is_retryable_and_does_not_create_entities(self):
        entry = self.make_entry()
        with patch.object(integration.CloudAccount, "devices", AsyncMock(side_effect=protocol.CannotConnect("Offline"))):
            with self.assertRaises(adapters.ConfigEntryNotReady):
                await integration.async_setup_entry(self.hass, entry)
        self.hass.config_entries.async_forward_entry_setups.assert_not_awaited()
        self.assertFalse(hasattr(entry, "runtime_data"))

    async def test_missing_device_is_retryable_and_does_not_create_entities(self):
        entry = self.make_entry()
        with patch.object(integration.CloudAccount, "devices", AsyncMock(return_value=[])):
            with self.assertRaises(adapters.ConfigEntryNotReady):
                await integration.async_setup_entry(self.hass, entry)
        self.hass.config_entries.async_forward_entry_setups.assert_not_awaited()
        self.assertFalse(hasattr(entry, "runtime_data"))
