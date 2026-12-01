"""Keep ordinary controls separate from the native geofencing activation flag."""

from contextlib import asynccontextmanager
import types
import unittest
from unittest.mock import AsyncMock

import test_ha_adapters as adapters
import test_mqtt_controls as mqtt_tests
from test_protocol_and_clients import STATUS, client, protocol


class GeofencingProtocolTests(unittest.TestCase):
    def test_native_status_uses_bit_six_for_active_geofencing(self):
        for bit in range(8):
            raw = bytearray(STATUS)
            raw[7] = 1 << bit
            with self.subTest(bit=bit):
                self.assertEqual(protocol.decode_status(raw).geofencing_active, bit == 6)
        # The earlier captured bit 5 does not mean geofencing is active.
        self.assertFalse(protocol.decode_status(bytes.fromhex("1300000300260020")).geofencing_active)

    def test_native_ordinary_control_vectors_never_activate_geofencing(self):
        for automatic, planned, expected in [(False, False, 0), (True, False, 1), (False, True, 8), (True, True, 9)]:
            raw = bytearray(STATUS)
            raw[3], raw[4], raw[7] = 3, int(automatic), int(planned)
            state = protocol.decode_status(raw)
            with self.subTest(automatic=automatic, planned=planned):
                self.assertEqual(protocol.temperature_payload(state, 21), bytes((3, expected, 42)))
                self.assertEqual(protocol.mode_payload(state, automatic), bytes((3, expected, 44)))
                self.assertEqual(protocol.mode_payload(state, not automatic), bytes((3, expected ^ 1, 44)))

    def test_active_geofencing_blocks_both_controls_before_payload_creation(self):
        raw = bytearray(STATUS)
        raw[7] |= 0x40
        state = protocol.decode_status(raw)
        for operation, argument in [(protocol.temperature_payload, 21), (protocol.mode_payload, False)]:
            with self.subTest(operation=operation.__name__), self.assertRaisesRegex(protocol.PT32Error, "Geolocation setback is active"):
                operation(state, argument)


class GeofencingMqttTests(unittest.IsolatedAsyncioTestCase):
    PAYLOAD_ENCODING = "base64"
    FLAGGED_REPLIES = True
    asyncSetUp = mqtt_tests.MqttControlTests.asyncSetUp
    asyncTearDown = mqtt_tests.MqttControlTests.asyncTearDown
    broker = mqtt_tests.MqttControlTests.broker
    session = mqtt_tests.MqttControlTests.session

    async def test_manual_setpoint_is_confirmed_without_enabling_geofencing(self):
        self.state[:] = bytes.fromhex("1300000300260020")
        after = await self.client.set_temperature(21)
        self.assertEqual(after.target_temperature, 21)
        self.assertFalse(after.automatic)
        self.assertFalse(after.geofencing_active)
        self.assertEqual(self.state[7] & 0x40, 0)
        self.assertEqual(self.requests, [(0x8002, b""), (2, bytes.fromhex("03002a")), (0x8002, b"")])

    async def test_existing_geolocation_setback_is_read_but_never_overridden(self):
        self.state[7] |= 0x40
        before = bytes(self.state)
        for operation, argument in [(self.client.set_temperature, 21), (self.client.set_automatic, False)]:
            with self.subTest(operation=operation.__name__), self.assertRaisesRegex(mqtt_tests.protocol.PT32Error, "Geolocation setback is active"):
                await operation(argument)
        self.assertEqual(bytes(self.state), before)
        self.assertEqual(self.requests, [(0x8002, b""), (0x8002, b"")])


class GeofencingReadbackTests(unittest.IsolatedAsyncioTestCase):
    async def check_unexpected_geofencing(self, change_mode):
        after = bytearray(STATUS)
        after[7] |= 0x40
        if change_mode:
            after[4] &= ~1
        else:
            after[5] = 42
        exchange = AsyncMock(side_effect=[protocol.Frame(0x8002, STATUS), protocol.Frame(2, b""), protocol.Frame(0x8002, bytes(after))])

        @asynccontextmanager
        async def session():
            yield types.SimpleNamespace(exchange=exchange)

        instance = client.PT32Client(types.SimpleNamespace(session=session))
        with self.assertRaises(protocol.WriteUnconfirmed):
            if change_mode:
                await instance.set_automatic(False)
            else:
                await instance.set_temperature(21)
        writes = [call for call in exchange.await_args_list if call.args[0] == 2]
        self.assertEqual(len(writes), 1)
        self.assertEqual(writes[0].args[1][1] & 0x10, 0)

    async def test_temperature_match_with_unexpected_geofencing_is_unconfirmed(self):
        await self.check_unexpected_geofencing(change_mode=False)

    async def test_mode_match_with_unexpected_geofencing_is_unconfirmed(self):
        await self.check_unexpected_geofencing(change_mode=True)


class GeofencingEntityTests(unittest.TestCase):
    def test_geofencing_is_exposed_as_an_attribute_of_the_existing_entity(self):
        raw = bytearray(STATUS)
        raw[7] |= 0x40
        entry = types.SimpleNamespace(entry_id="synthetic", data={"connection": "cloud"}, title="PT32")
        coordinator = types.SimpleNamespace(entry=entry, data=adapters.protocol.decode_status(raw))
        entity = adapters.climate.PT32Climate(coordinator)
        self.assertTrue(entity.extra_state_attributes["geofencing_active"])
