"""Regress the exact PT32 status supplied in the 2026-12-01 device log."""

import asyncio
import unittest
from unittest.mock import AsyncMock
from types import SimpleNamespace

import test_mqtt_framing as framing_tests
from test_protocol_and_clients import protocol, transport


CAPTURED_WIRE = b"gAJACBMAAAMAJgAg"
CAPTURED_FRAME = bytes.fromhex("800240081300000300260020")
CAPTURED_PAYLOAD = bytes.fromhex("1300000300260020")


class CapturedStatusTests(unittest.TestCase):
    def test_exact_capture_decodes_header_and_status(self):
        raw = transport.decode_mqtt_payload(CAPTURED_WIRE, "base64")
        self.assertEqual(raw, CAPTURED_FRAME)
        frame, = protocol.decode_frames(raw)
        self.assertEqual(frame.command, 0x8002)
        self.assertEqual(frame.header_flags, 0x4000)
        self.assertIsNone(frame.message_id)
        self.assertEqual(frame.payload, CAPTURED_PAYLOAD)
        state = protocol.decode_status(frame.payload)
        self.assertEqual(state.current_temperature, 19.0)
        self.assertEqual(state.target_temperature, 19.0)
        self.assertEqual(state.program, 3)
        self.assertFalse(state.automatic)
        self.assertFalse(state.heating)
        self.assertFalse(state.off)
        self.assertFalse(state.summer)

    def test_flag_is_separate_from_length_for_concatenated_frames(self):
        frames = protocol.decode_frames(bytes.fromhex("37dd40020020") + CAPTURED_FRAME + bytes.fromhex("00024000"))
        self.assertEqual([(frame.command, frame.payload) for frame in frames], [(0x37DD, b"\x00\x20"), (0x8002, CAPTURED_PAYLOAD), (2, b"")])
        self.assertTrue(all(frame.header_flags == 0x4000 for frame in frames))

    def test_flag_does_not_weaken_bounds_or_allow_unknown_high_bits(self):
        invalid = [CAPTURED_FRAME[:-1], CAPTURED_FRAME + b"\x00", bytes.fromhex("8002c008") + CAPTURED_PAYLOAD,
                   bytes.fromhex("80026008") + CAPTURED_PAYLOAD, bytes.fromhex("80025001") + bytes(4097)]
        for raw in invalid:
            with self.subTest(header=raw[:4].hex()), self.assertRaises(protocol.UnsupportedResponse):
                protocol.decode_frames(raw)
        self.assertEqual(protocol.decode_payload_length(0x4100), 256)
        self.assertEqual(protocol.decode_payload_length(0x5000), 4096)

    def test_captured_header_flag_is_not_copied_into_control_flags(self):
        state = protocol.decode_status(protocol.decode_frames(CAPTURED_FRAME)[0].payload)
        self.assertEqual(protocol.temperature_payload(state, 20.5), bytes.fromhex("030029"))
        self.assertEqual(protocol.mode_payload(state, True), bytes.fromhex("030126"))
        self.assertEqual(protocol.encode_frame(protocol.READ_STATUS), bytes.fromhex("80020000"))
        self.assertEqual(protocol.encode_frame(protocol.WRITE_STATUS, protocol.temperature_payload(state, 20.5)), bytes.fromhex("00020003030029"))


class CapturedExchangeTests(unittest.IsolatedAsyncioTestCase):
    make_session = framing_tests.MqttFramingTests.make_session
    publish = framing_tests.MqttFramingTests.publish

    async def test_exact_cloud_capture_completes_first_read_without_fallback(self):
        def respond(wire):
            self.assertEqual(wire, b"gAIAAA==")
            self.publish(CAPTURED_WIRE)
        session = self.make_session(respond)
        session.payload_encoding = "base64"
        frame = await session.exchange(protocol.READ_STATUS)
        self.assertEqual(frame.payload, CAPTURED_PAYLOAD)
        self.assertEqual(frame.header_flags, 0x4000)
        self.assertEqual(self.writer.requests, [b"gAIAAA=="])
        self.assertEqual(session.diagnostics["attempts"], ["legacy"])
        self.assertEqual(session.diagnostics["last_header_flags"], "0x4000")
        self.assertEqual(session.diagnostics.get("invalid_frames", 0), 0)
        self.assertEqual(session.diagnostics["result"], "confirmed")

    async def test_malformed_flagged_frame_cannot_end_a_read(self):
        def respond(wire):
            self.publish(transport.encode_mqtt_payload(CAPTURED_FRAME[:-1], "base64"))
            self.publish(CAPTURED_WIRE)
        session = self.make_session(respond)
        session.payload_encoding = "base64"
        self.assertEqual((await session.exchange(protocol.READ_STATUS)).payload, CAPTURED_PAYLOAD)
        self.assertEqual(session.diagnostics["invalid_frames"], 1)
        self.assertEqual(len(self.writer.requests), 1)

    async def test_local_tcp_reads_fragmented_flagged_capture(self):
        requests = []
        failures = []
        finished = asyncio.Event()

        async def thermostat(reader, writer):
            try:
                requests.append(await reader.readexactly(4))
                for fragment in (CAPTURED_FRAME[:3], CAPTURED_FRAME[3:7], CAPTURED_FRAME[7:]):
                    writer.write(fragment)
                    await writer.drain()
                    await asyncio.sleep(0)
            except Exception as error:
                failures.append(repr(error))
            finally:
                await transport._close_writer(writer)
                finished.set()

        async with await asyncio.start_server(thermostat, "127.0.0.1", 0) as server:
            local = transport.LocalTransport("127.0.0.1", server.sockets[0].getsockname()[1])
            async with local.session() as session:
                frame = await session.exchange(protocol.READ_STATUS)
            await asyncio.wait_for(finished.wait(), 2)
        self.assertEqual(requests, [bytes.fromhex("80020000")])
        self.assertEqual(failures, [])
        self.assertEqual(frame.payload, CAPTURED_PAYLOAD)
        self.assertEqual(frame.header_flags, 0x4000)

    async def test_local_rejects_unknown_header_bits_before_waiting_for_payload(self):
        reader = asyncio.StreamReader()
        reader.feed_data(bytes.fromhex("8002c008"))
        writer = SimpleNamespace(write=lambda data: None, drain=AsyncMock())
        with self.assertRaises(protocol.UnsupportedResponse):
            await transport.LocalSession(reader, writer).exchange(protocol.READ_STATUS)
