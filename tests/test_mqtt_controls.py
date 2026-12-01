"""Exercise independent controls over MQTT using a loopback broker and device."""

import asyncio
import base64
from contextlib import asynccontextmanager
import importlib
from pathlib import Path
import sys
import types
import unittest

PACKAGE = Path(__file__).resolve().parents[1] / "custom_components/pt32_wifi"
namespace = types.ModuleType("pt32_mqtt_controls_test")
namespace.__path__ = [str(PACKAGE)]
sys.modules[namespace.__name__] = namespace
protocol = importlib.import_module(namespace.__name__ + ".protocol")
transport = importlib.import_module(namespace.__name__ + ".transport")
client = importlib.import_module(namespace.__name__ + ".client")
STATUS = bytes((21, 18, 0x37, 2, 1, 44, 0x40, 0))


class MqttControlTests(unittest.IsolatedAsyncioTestCase):
    PAYLOAD_ENCODING = "raw"
    FLAGGED_REPLIES = False

    async def asyncSetUp(self):
        self.state = bytearray(STATUS)
        self.requests = []
        self.accept_write = True
        self.handlers = set()
        self.failures = []
        self.server = await asyncio.start_server(self.broker, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        self.client = client.PT32Client(types.SimpleNamespace(session=self.session))

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()
        if self.handlers:
            await asyncio.wait_for(asyncio.gather(*self.handlers), 2)
        self.assertEqual(self.failures, [])

    @asynccontextmanager
    async def session(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        try:
            session = transport.MqttSession(reader, writer, "PTWIFI/I/123456", "PTWIFI/O/123456", payload_encoding=self.PAYLOAD_ENCODING)
            await session.connect("PTWIFI_123456", "synthetic-device-secret")
            yield session
        finally:
            writer.write(b"\xe0\x00")
            await writer.drain()
            await transport._close_writer(writer)

    async def broker(self, reader, writer):
        task = asyncio.current_task()
        self.handlers.add(task)
        try:
            header, _ = await transport.read_mqtt_packet(reader)
            self.assertEqual(header, 0x10)
            writer.write(b"\x20\x02\x00\x00")
            await writer.drain()
            header, body = await transport.read_mqtt_packet(reader)
            self.assertEqual(header, 0x82)
            self.assertEqual(body, b"\x00\x01" + transport._mqtt_string("PTWIFI/O/123456") + b"\x00")
            writer.write(b"\x90\x03\x00\x01\x00")
            await writer.drain()
            while True:
                header, body = await transport.read_mqtt_packet(reader)
                if header == 0xE0:
                    break
                self.assertEqual(header, 0x30)
                topic_size = int.from_bytes(body[:2], "big")
                self.assertEqual(body[2:2 + topic_size].decode(), "PTWIFI/I/123456")
                wire = body[2 + topic_size:]
                if self.PAYLOAD_ENCODING == "base64":
                    wire = base64.b64decode(wire, validate=True)
                frames = protocol.decode_frames(wire)
                self.assertEqual(len(frames), 1)
                frame = frames[0]
                self.requests.append((frame.command, frame.payload))
                if frame.command == 2 and self.accept_write:
                    self.state[3] = frame.payload[0]
                    self.state[4] = (self.state[4] & ~1) | (frame.payload[1] & 1)
                    self.state[7] = (self.state[7] & ~0x40) | ((frame.payload[1] & 0x10) << 2)
                    self.state[5] = frame.payload[2]
                wire = protocol.encode_frame(frame.command, bytes(self.state))
                if self.FLAGGED_REPLIES:
                    wire = wire[:2] + bytes((wire[2] | 0x40, wire[3])) + wire[4:]
                if self.PAYLOAD_ENCODING == "base64":
                    wire = base64.b64encode(wire)
                response = transport._mqtt_string("PTWIFI/O/123456") + wire
                writer.write(transport.mqtt_packet(0x30, response))
                await writer.drain()
        except asyncio.IncompleteReadError:
            pass
        except Exception as error:
            self.failures.append(repr(error))
        finally:
            await transport._close_writer(writer)
            self.handlers.discard(task)

    async def test_mode_and_temperature_are_independent_over_mqtt(self):
        manual = await self.client.set_automatic(False)
        self.assertFalse(manual.automatic)
        self.assertEqual(manual.target_temperature, 22)
        warm = await self.client.set_temperature(24)
        self.assertFalse(warm.automatic)
        automatic = await self.client.set_automatic(True)
        self.assertTrue(automatic.automatic)
        self.assertEqual(automatic.target_temperature, 24)
        self.assertEqual([payload for command, payload in self.requests if command == 2], [b"\x02\x00\x2c", b"\x02\x00\x30", b"\x02\x01\x30"])

    async def test_rejected_mqtt_mode_command_is_not_retried(self):
        self.accept_write = False
        with self.assertRaises(protocol.WriteUnconfirmed):
            await self.client.set_automatic(False)
        self.assertEqual(sum(command == 2 for command, _ in self.requests), 1)


class Base64MqttControlTests(MqttControlTests):
    """Use actual MQTT packets with the PT32 cloud's Base64 transport layer."""

    PAYLOAD_ENCODING = "base64"


class FlaggedBase64MqttControlTests(Base64MqttControlTests):
    """Exercise read/write/read with the header flag seen in the captured status."""

    FLAGGED_REPLIES = True
