"""Exercise actual wire exchanges with local fake devices and HTTP services.

The fixtures are reconstructed examples, not captures from a physical PT32.
Run with: python -m unittest discover -s tests -v
"""

import asyncio
from contextlib import asynccontextmanager
import importlib
from pathlib import Path
import struct
import sys
import types
import unittest
from unittest.mock import patch

import aiohttp
from aiohttp import web

PACKAGE = Path(__file__).resolve().parents[1] / "custom_components/pt32_wifi"
namespace = types.ModuleType("pt32_under_test")
namespace.__path__ = [str(PACKAGE)]
sys.modules[namespace.__name__] = namespace
protocol = importlib.import_module("pt32_under_test.protocol")
transport = importlib.import_module("pt32_under_test.transport")
client = importlib.import_module("pt32_under_test.client")

# 21.7 C, external 18.3 C, program 2, AUTO, 22 C target, relay on.
STATUS = bytes((21, 18, 0x37, 2, 1, 44, 0x40, 0))


class ProtocolTests(unittest.TestCase):
    def test_wire_format_and_truncated_input(self):
        self.assertEqual(protocol.encode_frame(0x8002), b"\x80\x02\x00\x00")
        self.assertEqual(protocol.encode_frame(2, b"\x02\x01\x2e"), bytes.fromhex("0002000302012e"))
        frames = protocol.decode_frames(protocol.encode_frame(0x8002, STATUS) + protocol.encode_frame(0x8001, b"test"))
        self.assertEqual([frame.command for frame in frames], [0x8002, 0x8001])
        for invalid in [b"\x80", bytes.fromhex("80020008") + STATUS[:7], bytes.fromhex("8002ffff")]:
            with self.subTest(data=invalid), self.assertRaises(protocol.UnsupportedResponse):
                protocol.decode_frames(invalid)

    def test_status_temperature_modes_and_measurement_error(self):
        state = protocol.decode_status(STATUS)
        self.assertEqual(state.current_temperature, 21.7)
        self.assertEqual(state.target_temperature, 22)
        self.assertTrue(state.automatic)
        self.assertTrue(state.heating)
        self.assertEqual(state.program, 2)
        negative = bytearray(STATUS)
        negative[0] = 4
        negative[4] |= 0x80
        self.assertEqual(protocol.decode_status(negative).current_temperature, -4.7)
        negative[6] |= 0x80
        self.assertIsNone(protocol.decode_status(negative).current_temperature)

    def test_setpoint_preserves_program_mode_and_holiday_plan(self):
        raw = bytearray(STATUS)
        raw[3] = 7
        raw[7] |= 1
        payload = protocol.temperature_payload(protocol.decode_status(raw), 23.5)
        self.assertEqual(payload, bytes((7, 0x09, 47)))
        self.assertEqual(payload[1] & 0xB0, 0)
        raw[4] &= ~1
        self.assertEqual(protocol.temperature_payload(protocol.decode_status(raw), 23)[1], 0x08)

    def test_mode_payload_retains_target_program_and_holiday_without_temperature_flag(self):
        raw = bytearray(STATUS)
        raw[3], raw[5], raw[7] = 7, 78, 1
        state = protocol.decode_status(raw)
        manual = protocol.mode_payload(state, False)
        automatic = protocol.mode_payload(state, True)
        self.assertEqual(manual, bytes((7, 0x08, 78)))
        self.assertEqual(automatic, bytes((7, 0x09, 78)))
        self.assertEqual(manual[1] ^ automatic[1], 1)
        self.assertEqual(manual[1] & 0xB0, 0)
        self.assertEqual(automatic[1] & 0xB0, 0)

    def test_mode_payload_rejects_invalid_mode_inactive_heating_or_unknown_target(self):
        state = protocol.decode_status(STATUS)
        for invalid in [1, 0, "auto", "manual", None]:
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                protocol.mode_payload(state, invalid)
        for index, bit in [(6, 4), (7, 2)]:
            raw = bytearray(STATUS)
            raw[index] |= bit
            with self.assertRaises(protocol.PT32Error):
                protocol.mode_payload(protocol.decode_status(raw), False)
        raw = bytearray(STATUS)
        raw[5] = 0
        with self.assertRaises(protocol.UnsupportedResponse):
            protocol.mode_payload(protocol.decode_status(raw), False)

    def test_invalid_setpoint_and_inactive_heating_never_make_a_payload(self):
        state = protocol.decode_status(STATUS)
        for invalid in [3, 9.5, 30.5, 39, 22.25, float("nan"), float("inf"), True, None, "20"]:
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                protocol.temperature_payload(state, invalid)
        for index, bit in [(6, 4), (7, 2)]:
            raw = bytearray(STATUS)
            raw[index] |= bit
            with self.assertRaises(protocol.PT32Error):
                protocol.temperature_payload(protocol.decode_status(raw), 22)

    def test_write_limits_include_endpoints_and_do_not_clip_reported_temperatures(self):
        state = protocol.decode_status(STATUS)
        self.assertEqual(protocol.temperature_payload(state, 10)[2], 20)
        self.assertEqual(protocol.temperature_payload(state, 30)[2], 60)
        raw = bytearray(STATUS)
        raw[0], raw[2], raw[5] = 6, 0, 6
        state = protocol.decode_status(raw)
        self.assertEqual(state.current_temperature, 6)
        self.assertEqual(state.target_temperature, 3)
        raw[0], raw[5] = 35, 78
        state = protocol.decode_status(raw)
        self.assertEqual(state.current_temperature, 35)
        self.assertEqual(state.target_temperature, 39)

    def test_sensor_error_with_invalid_measurement_still_reports_target(self):
        raw = bytearray(STATUS)
        raw[0], raw[2], raw[6] = 255, 255, 0x80
        state = protocol.decode_status(raw)
        self.assertIsNone(state.current_temperature)
        self.assertEqual(state.target_temperature, 22)

    def test_mqtt_length_boundaries(self):
        self.assertEqual(transport.mqtt_packet(0x30, bytes(128))[:3], b"\x30\x80\x01")
        self.assertEqual(transport.mqtt_packet(0x30, bytes(16384))[:4], b"\x30\x80\x80\x01")


class LocalDeviceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.status = bytearray(STATUS)
        self.requests = []
        self.accept_write = True
        self.echo_before_status = False
        self.auto_target = None
        self.manual_target = None
        self.disconnect_after_write = False
        self.flip_mode_on_temperature = False
        self.connections = 0
        self.server = await asyncio.start_server(self.device, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        self.client = client.PT32Client(transport.LocalTransport("127.0.0.1", self.port))

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()

    async def device(self, reader, writer):
        self.connections += 1
        try:
            while True:
                header = await reader.readexactly(4)
                command, length = struct.unpack(">HH", header)
                payload = await reader.readexactly(length)
                self.requests.append((command, payload))
                if command == 2 and self.accept_write:
                    previous_auto = self.status[4] & 1
                    target_changed = self.status[5] != payload[2]
                    self.status[3] = payload[0]
                    self.status[4] = (self.status[4] & ~1) | (payload[1] & 1)
                    self.status[7] = (self.status[7] & ~1) | ((payload[1] >> 3) & 1)
                    # The target byte sets temperature; bit 4 activates geofencing.
                    self.status[7] = (self.status[7] & ~0x40) | ((payload[1] & 0x10) << 2)
                    self.status[5] = payload[2]
                    if target_changed and self.flip_mode_on_temperature:
                        self.status[4] ^= 1
                    if previous_auto != (payload[1] & 1) and payload[1] & 1 and self.auto_target is not None:
                        self.status[5] = round(self.auto_target * 2)
                    elif previous_auto != (payload[1] & 1) and not payload[1] & 1 and self.manual_target is not None:
                        self.status[5] = round(self.manual_target * 2)
                    if self.disconnect_after_write:
                        return
                if command == 0x8002 and self.echo_before_status:
                    writer.write(protocol.encode_frame(2, b"\x02\x01\x2c"))
                response = protocol.encode_frame(command, bytes(self.status))
                writer.write(response[:2])
                await writer.drain()
                await asyncio.sleep(0)
                writer.write(response[2:5])
                await writer.drain()
                await asyncio.sleep(0)
                writer.write(response[5:])
                await writer.drain()
        except asyncio.IncompleteReadError:
            pass
        finally:
            await transport._close_writer(writer)

    async def test_fragmented_local_status_and_confirmed_setpoint(self):
        state = await self.client.read()
        self.assertEqual(state.current_temperature, 21.7)
        after = await self.client.set_temperature(24.5)
        self.assertEqual(after.target_temperature, 24.5)
        self.assertEqual(self.requests, [(0x8002, b""), (0x8002, b""), (2, b"\x02\x01\x31"), (0x8002, b"")])
        self.assertEqual(self.connections, 2)

    async def test_rejected_write_is_not_reported_as_success_or_retried(self):
        self.accept_write = False
        with self.assertRaises(protocol.WriteUnconfirmed):
            await self.client.set_temperature(24)
        self.assertEqual(sum(command == 2 for command, _ in self.requests), 1)

    async def test_invalid_temperature_never_reaches_device(self):
        for temperature in [22.25, 3, 9.5, 30.5, 39, float("nan"), True]:
            with self.subTest(value=temperature), self.assertRaises(ValueError):
                await self.client.set_temperature(temperature)
        self.assertEqual(self.requests, [])
        self.assertEqual(self.connections, 0)

    async def test_write_echo_is_not_mistaken_for_a_status_response(self):
        self.echo_before_status = True
        state = await self.client.read()
        self.assertEqual(state.current_temperature, 21.7)
        self.assertEqual(state.target_temperature, 22)

    async def test_half_degree_conversion_roundoff_does_not_break_confirmation(self):
        state = await self.client.set_temperature(22.5000000001)
        self.assertEqual(state.target_temperature, 22.5)
        self.assertEqual(sum(command == 2 for command, _ in self.requests), 1)

    async def test_parallel_reads_are_serialized(self):
        result = await asyncio.gather(*(self.client.read() for _ in range(3)))
        self.assertEqual(len(result), 3)
        self.assertEqual(len(self.requests), 3)

    async def test_manual_mode_changes_only_mode_and_preserves_planned_holiday(self):
        self.status[7] = 1
        state = await self.client.set_automatic(False)
        self.assertFalse(state.automatic)
        self.assertEqual(state.target_temperature, 22)
        self.assertEqual(state.program, 2)
        self.assertTrue(state.holiday_planned)
        self.assertEqual(self.requests, [(0x8002, b""), (2, b"\x02\x08\x2c"), (0x8002, b"")])

    async def test_auto_mode_can_report_the_programs_new_target_without_sending_a_setpoint(self):
        self.status[4] &= ~1
        self.auto_target = 18
        state = await self.client.set_automatic(True)
        self.assertTrue(state.automatic)
        self.assertEqual(state.target_temperature, 18)
        self.assertEqual([payload for command, payload in self.requests if command == 2], [b"\x02\x01\x2c"])

    async def test_selecting_the_current_mode_reads_fresh_state_without_a_write(self):
        state = await self.client.set_automatic(True)
        self.assertTrue(state.automatic)
        self.assertEqual(self.requests, [(0x8002, b"")])

    async def test_mode_selection_keeps_an_existing_target_outside_ha_write_limits(self):
        self.status[5] = 78
        state = await self.client.set_automatic(False)
        self.assertEqual(state.target_temperature, 39)
        self.assertEqual([payload for command, payload in self.requests if command == 2], [b"\x02\x00\x4e"])

    async def test_rejected_mode_change_is_unconfirmed_without_retry(self):
        self.accept_write = False
        with self.assertRaises(protocol.WriteUnconfirmed):
            await self.client.set_automatic(False)
        self.assertEqual(sum(command == 2 for command, _ in self.requests), 1)

    async def test_lost_mode_acknowledgement_does_not_repeat_an_applied_command(self):
        self.disconnect_after_write = True
        with self.assertRaises(protocol.WriteUnconfirmed):
            await self.client.set_automatic(False)
        self.assertEqual(self.status[4] & 1, 0)
        self.assertEqual(sum(command == 2 for command, _ in self.requests), 1)

    async def test_manual_change_that_unexpectedly_changes_temperature_is_not_reported_as_preserved(self):
        self.manual_target = 18
        with self.assertRaises(protocol.WriteUnconfirmed):
            await self.client.set_automatic(False)
        self.assertEqual(sum(command == 2 for command, _ in self.requests), 1)

    async def test_temperature_write_that_changes_mode_is_not_reported_as_confirmed(self):
        self.flip_mode_on_temperature = True
        with self.assertRaises(protocol.WriteUnconfirmed):
            await self.client.set_temperature(23)
        self.assertEqual(sum(command == 2 for command, _ in self.requests), 1)

    async def test_invalid_mode_does_not_open_a_connection(self):
        for value in [1, 0, "auto", None]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                await self.client.set_automatic(value)
        self.assertEqual(self.connections, 0)

    async def test_inactive_heating_cannot_be_enabled_by_a_mode_only_command(self):
        for index, bit in [(6, 4), (7, 2)]:
            self.status[:] = STATUS
            self.status[index] |= bit
            with self.subTest(index=index), self.assertRaises(protocol.PT32Error):
                await self.client.set_automatic(False)
        self.assertFalse(any(command == 2 for command, _ in self.requests))

    async def test_concurrent_mode_then_temperature_uses_the_fresh_manual_mode(self):
        await asyncio.gather(self.client.set_automatic(False), self.client.set_temperature(23))
        writes = [payload for command, payload in self.requests if command == 2]
        self.assertEqual(writes, [b"\x02\x00\x2c", b"\x02\x00\x2e"])
        self.assertEqual(self.status[4] & 1, 0)
        self.assertEqual(self.status[5], 46)

    async def test_concurrent_temperature_then_mode_uses_the_fresh_setpoint(self):
        await asyncio.gather(self.client.set_temperature(23), self.client.set_automatic(False))
        writes = [payload for command, payload in self.requests if command == 2]
        self.assertEqual(writes, [b"\x02\x01\x2e", b"\x02\x00\x2e"])
        self.assertEqual(self.status[4] & 1, 0)
        self.assertEqual(self.status[5], 46)


class MqttTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.received = []
        self.completed = asyncio.get_running_loop().create_future()
        self.auth_code = 0
        self.connack_flags = 0
        self.bad_suback = False
        self.echo_before_status = False
        self.early_publish = False
        self.server = await asyncio.start_server(self.broker, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()

    async def broker(self, reader, writer):
        try:
            header, body = await transport.read_mqtt_packet(reader)
            self.received.append((header, body))
            writer.write(transport.mqtt_packet(0x20, bytes((self.connack_flags, self.auth_code))))
            await writer.drain()
            if self.auth_code or self.connack_flags:
                return
            header, body = await transport.read_mqtt_packet(reader)
            self.received.append((header, body))
            if self.early_publish:
                topic = transport._mqtt_string("PTWIFI/O/123456")
                writer.write(transport.mqtt_packet(0x33, topic + b"\x00\x08" + protocol.encode_frame(0x8002, bytes(8))))
                await writer.drain()
                self.received.append(await transport.read_mqtt_packet(reader))
            writer.write(transport.mqtt_packet(0x90, b"\x00\x01" + (b"\x80" if self.bad_suback else b"\x00")))
            await writer.drain()
            if self.bad_suback:
                return
            header, body = await transport.read_mqtt_packet(reader)
            self.received.append((header, body))
            topic = transport._mqtt_string("PTWIFI/O/123456")
            frame = protocol.encode_frame(0x8002, STATUS)
            retained = transport.mqtt_packet(0x31, topic + protocol.encode_frame(0x8002, bytes(8)))
            if self.echo_before_status:
                writer.write(transport.mqtt_packet(0x30, topic + protocol.encode_frame(2, b"\x02\x01\x2c")))
            packet = transport.mqtt_packet(0x32, topic + b"\x00\x07" + frame)
            writer.write(retained + packet[:3])
            await writer.drain()
            await asyncio.sleep(0)
            writer.write(packet[3:])
            await writer.drain()
            self.received.append(await transport.read_mqtt_packet(reader))
        except Exception as err:
            if not self.completed.done():
                self.completed.set_exception(err)
        finally:
            if not self.completed.done():
                self.completed.set_result(True)
            await transport._close_writer(writer)

    async def test_mqtt_handshake_topics_fresh_data_and_qos1_ack(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            session = transport.MqttSession(reader, writer, "PTWIFI/I/123456", "PTWIFI/O/123456")
            await session.connect("PTWIFI_123456", "device-secret")
            frame = await session.exchange(0x8002)
            self.assertEqual(frame.payload, STATUS)
            await asyncio.wait_for(self.completed, 2)
            self.assertIn(b"PTWIFI_123456", self.received[0][1])
            self.assertEqual(self.received[1], (0x82, b"\x00\x01" + transport._mqtt_string("PTWIFI/O/123456") + b"\x00"))
            self.assertEqual(self.received[2], (0x30, transport._mqtt_string("PTWIFI/I/123456") + bytes.fromhex("80020000")))
            self.assertEqual(self.received[3], (0x40, b"\x00\x07"))
        finally:
            await transport._close_writer(writer)

    async def test_bad_device_credentials_are_an_authentication_error(self):
        self.auth_code = 5
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            session = transport.MqttSession(reader, writer, "in", "out")
            with self.assertRaises(protocol.InvalidAuth):
                await session.connect("name", "secret")
        finally:
            await transport._close_writer(writer)

    async def test_refused_subscription_prevents_publishing(self):
        self.bad_suback = True
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            session = transport.MqttSession(reader, writer, "in", "out")
            with self.assertRaises(protocol.CannotConnect):
                await session.connect("name", "secret")
            self.assertEqual(len(self.received), 2)
        finally:
            await transport._close_writer(writer)

    async def test_mqtt_read_skips_a_delayed_three_byte_write_echo(self):
        self.echo_before_status = True
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            session = transport.MqttSession(reader, writer, "PTWIFI/I/123456", "PTWIFI/O/123456")
            await session.connect("PTWIFI_123456", "device-secret")
            frame = await session.exchange(0x8002)
            self.assertEqual(frame.payload, STATUS)
            await asyncio.wait_for(self.completed, 2)
        finally:
            await transport._close_writer(writer)

    async def test_publish_before_suback_is_acknowledged_but_never_used_as_current_state(self):
        self.early_publish = True
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            session = transport.MqttSession(reader, writer, "PTWIFI/I/123456", "PTWIFI/O/123456")
            await session.connect("PTWIFI_123456", "device-secret")
            self.assertEqual((await session.exchange(0x8002)).payload, STATUS)
            await asyncio.wait_for(self.completed, 2)
            self.assertIn((0x40, b"\x00\x08"), self.received)
        finally:
            await transport._close_writer(writer)

    async def test_clean_session_cannot_accept_connack_with_session_present(self):
        self.connack_flags = 1
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            session = transport.MqttSession(reader, writer, "in", "out")
            with self.assertRaises(protocol.UnsupportedResponse):
                await session.connect("name", "secret")
        finally:
            await transport._close_writer(writer)


class TransportTimeoutTests(unittest.IsolatedAsyncioTestCase):
    class StalledWriter:
        def __init__(self):
            self.packets = []

        def write(self, data):
            self.packets.append(data)

        async def drain(self):
            await asyncio.Event().wait()

    async def test_local_send_timeout_covers_backpressure(self):
        writer = self.StalledWriter()
        session = transport.LocalSession(asyncio.StreamReader(), writer)
        with patch.object(transport, "TIMEOUT", 0.02), self.assertRaises(TimeoutError):
            await session.exchange(0x8002)
        self.assertEqual(len(writer.packets), 1)

    async def test_mqtt_send_timeout_covers_backpressure_without_retry(self):
        writer = self.StalledWriter()
        session = transport.MqttSession(asyncio.StreamReader(), writer, "in", "out")
        with patch.object(transport, "TIMEOUT", 0.02), self.assertRaises(TimeoutError):
            await session.exchange(2, b"\x02\x01\x2c")
        self.assertEqual(len(writer.packets), 1)

    async def test_mqtt_handshake_has_its_own_timeout(self):
        class ReadyWriter(self.StalledWriter):
            async def drain(self):
                pass

        writer = ReadyWriter()
        session = transport.MqttSession(asyncio.StreamReader(), writer, "in", "out")
        with patch.object(transport, "TIMEOUT", 0.02), self.assertRaises(TimeoutError):
            await session.connect("user", "secret")
        self.assertEqual(len(writer.packets), 1)


class CloudHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        self.reject = False
        self.bad_schema = False
        self.secret = "thermostat-secret"
        self.device_id = 7
        self.error_body = None
        app = web.Application()
        app.router.add_route("*", "/{path:.*}", self.handle)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        self.site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await self.site.start()
        port = self.site._server.sockets[0].getsockname()[1]
        self.patch = patch.object(client, "API_URL", f"http://127.0.0.1:{port}")
        self.patch.start()
        self.session = aiohttp.ClientSession()

    async def asyncTearDown(self):
        await self.session.close()
        await self.runner.cleanup()
        self.patch.stop()

    async def handle(self, request):
        data = await request.json() if request.can_read_body else None
        self.calls.append((request.method, request.path, data, request.headers.get("Authorization")))
        if self.error_body is not None:
            return web.Response(status=500, text=self.error_body)
        if self.reject:
            return web.Response(status=401)
        if request.path.endswith("/login"):
            return web.json_response({"Id": 42, "AuthToken": "account-token"} if not self.bad_schema else {"unknown": True})
        if request.path == "/api/UsersDevices/42":
            return web.json_response([{"UniqueIdentifier": 123456, "DeviceType": 0, "DeviceId": self.device_id, "Name": "Living room", "MqttPass": self.secret}])
        if request.path == "/api/Device/GetDevice":
            return web.json_response({"MqttPass": "fresh-secret"})
        return web.Response(status=404)

    async def test_exact_app_login_fields_and_bearer_device_discovery(self):
        account = client.CloudAccount(self.session, "user@example.test", " secret ")
        devices = await account.devices()
        self.assertEqual(self.calls[0], ("POST", "/api/Auth/login", {"UserName": "user@example.test", "Password": " secret "}, None))
        self.assertEqual(self.calls[1][3], "Bearer account-token")
        self.assertEqual(devices[0].serial, 123456)
        self.assertNotIn("thermostat-secret", repr(devices[0]))

    async def test_missing_mqtt_secret_uses_app_device_detail_endpoint(self):
        self.secret = ""
        devices = await client.CloudAccount(self.session, "user", "secret").devices()
        self.assertEqual(devices[0].mqtt_password, "fresh-secret")
        self.assertEqual(self.calls[-1][0:2], ("POST", "/api/Device/GetDevice"))

    async def test_authentication_failure_does_not_leak_password(self):
        self.reject = True
        with self.assertRaises(protocol.InvalidAuth) as error:
            await client.CloudAccount(self.session, "user", "sensitive-password").devices()
        self.assertNotIn("sensitive-password", str(error.exception))

    async def test_server_error_body_is_not_written_to_warning_logs(self):
        self.error_body = "debug password=sensitive-password token=private-bearer"
        with self.assertLogs(client._LOGGER, level="WARNING") as logs:
            with self.assertRaises(protocol.CannotConnect):
                await client.CloudAccount(self.session, "user", "secret").devices()
        self.assertIn("HTTP 500", str(logs.output))
        self.assertNotIn("sensitive-password", str(logs.output))
        self.assertNotIn("private-bearer", str(logs.output))

    async def test_unknown_login_schema_does_not_invent_device_data(self):
        self.bad_schema = True
        with self.assertRaises(protocol.UnsupportedResponse):
            await client.CloudAccount(self.session, "user", "secret").devices()

    async def test_relogin_does_not_send_an_expired_bearer_token(self):
        account = client.CloudAccount(self.session, "user", "secret")
        await account.devices()
        account.token = "expired-token"
        await account.devices()
        logins = [call for call in self.calls if call[1].endswith("/login")]
        self.assertEqual([call[3] for call in logins], [None, None])

    async def test_invalid_device_id_is_a_reportable_protocol_error(self):
        self.device_id = None
        with self.assertRaises(protocol.UnsupportedResponse):
            await client.CloudAccount(self.session, "user", "secret").devices()

    async def test_oversized_response_is_bounded(self):
        with patch.object(client, "MAX_HTTP_BYTES", 16), self.assertRaises(protocol.UnsupportedResponse):
            await client.CloudAccount(self.session, "user", "secret").devices()


if __name__ == "__main__":
    unittest.main()
