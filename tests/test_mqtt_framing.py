"""Exercise framing negotiation and malformed MQTT payloads with scripted packets."""

import asyncio
import base64
import struct
import unittest
from unittest.mock import AsyncMock, patch

from test_protocol_and_clients import STATUS, protocol, transport


class FramingTests(unittest.TestCase):
    def test_identified_golden_header_and_payload(self):
        raw = protocol.encode_frame(0x8002, b"abc", message_id=0x1234)
        self.assertEqual(raw.hex(), "800212340003616263")
        self.assertEqual(protocol.decode_frames(raw, identified=True), [protocol.Frame(0x8002, b"abc", 0x1234)])
        self.assertEqual(protocol.encode_frame(0x8002), bytes.fromhex("80020000"))

    def test_identified_concatenation_and_strict_bounds(self):
        first = protocol.encode_frame(0x8002, STATUS, message_id=1234)
        second = protocol.encode_frame(2, b"", message_id=1235)
        frames = protocol.decode_frames(first + second, identified=True)
        self.assertEqual([frame.message_id for frame in frames], [1234, 1235])
        for raw in [first[:-1], first + b"\x00", bytes.fromhex("80021234ffff")]:
            with self.subTest(raw=raw), self.assertRaises(protocol.UnsupportedResponse):
                protocol.decode_frames(raw, identified=True)
        with self.assertRaises(protocol.UnsupportedResponse):
            protocol.decode_frames(first)

    def test_invalid_identification_is_rejected_before_encoding(self):
        for value in [-1, 65536, True, 2.5, "1234"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                protocol.encode_frame(2, message_id=value)


class PacketWriter:
    def __init__(self, callback):
        self.callback = callback
        self.requests = []

    def write(self, data):
        header = data[0]
        position = 1
        while data[position] & 0x80:
            position += 1
        body = data[position + 1:]
        if header == 0x30:
            topic_length = int.from_bytes(body[:2], "big")
            frame = body[2 + topic_length:]
            self.requests.append(frame)
            self.callback(frame)

    async def drain(self):
        await asyncio.sleep(0)

    def close(self):
        pass

    async def wait_closed(self):
        pass


class MqttFramingTests(unittest.IsolatedAsyncioTestCase):
    def make_session(self, callback, frame_format=None):
        self.reader = asyncio.StreamReader()
        self.writer = PacketWriter(callback)
        self.session = transport.MqttSession(self.reader, self.writer, "private-input", "private-output", frame_format)
        return self.session

    def publish(self, raw, header=0x30, topic="private-output"):
        body = transport._mqtt_string(topic) + raw
        self.reader.feed_data(transport.mqtt_packet(header, body))

    async def test_unrelated_malformed_payload_no_longer_aborts_valid_legacy_read(self):
        def respond(raw):
            self.publish(b"online")
            self.publish(protocol.encode_frame(0x8001, b"other"))
            self.publish(protocol.encode_frame(0x8002, STATUS))
        session = self.make_session(respond)
        self.assertEqual((await session.exchange(protocol.READ_STATUS)).payload, STATUS)
        self.assertEqual(session.frame_format, "legacy")
        self.assertEqual(session.diagnostics["invalid_frames"], 1)
        self.assertEqual(len(self.writer.requests), 1)

    async def test_six_byte_notice_causes_a_read_probe_and_requires_matching_id(self):
        def respond(raw):
            if len(raw) == 4:
                self.publish(protocol.encode_frame(0x8002, STATUS, message_id=1234))
                return
            frame = protocol.decode_frames(raw, identified=True)[0]
            wrong = bytearray(STATUS)
            wrong[5] = 60
            self.publish(protocol.encode_frame(0x8002, wrong, message_id=(frame.message_id + 1) % 64000))
            self.publish(protocol.encode_frame(0x8002, STATUS, message_id=frame.message_id))
        session = self.make_session(respond)
        frame = await session.exchange(protocol.READ_STATUS)
        self.assertEqual(frame.payload, STATUS)
        self.assertEqual(session.frame_format, "identified")
        self.assertEqual(len(self.writer.requests), 2)
        self.assertEqual(session.diagnostics["unmatched_frames"], 1)
        self.assertEqual(frame.message_id, protocol.decode_frames(self.writer.requests[1], identified=True)[0].message_id)

    async def test_silent_legacy_request_probes_identified_status_once(self):
        def respond(raw):
            if len(raw) == 6:
                frame = protocol.decode_frames(raw, identified=True)[0]
                self.publish(protocol.encode_frame(0x8002, STATUS, message_id=frame.message_id))
        session = self.make_session(respond)
        with patch.object(transport, "TIMEOUT", 0.02):
            self.assertEqual((await session.exchange(protocol.READ_STATUS)).payload, STATUS)
        self.assertEqual(session.diagnostics["attempts"], ["legacy", "identified"])

    async def test_learned_identified_format_preserves_controls_and_does_not_repeat_writes(self):
        def respond(raw):
            frame = protocol.decode_frames(raw, identified=True)[0]
            self.publish(protocol.encode_frame(frame.command, STATUS, message_id=frame.message_id))
        session = self.make_session(respond, "identified")
        command = b"\x02\x11\x2c"
        await session.exchange(2, command)
        await session.exchange(protocol.READ_STATUS)
        frames = [protocol.decode_frames(raw, identified=True)[0] for raw in self.writer.requests]
        self.assertEqual([(frame.command, frame.payload) for frame in frames], [(2, command), (0x8002, b"")])
        self.assertNotEqual(frames[0].message_id, frames[1].message_id)

    async def test_write_timeout_never_probes_another_format_or_repeats_a_write(self):
        session = self.make_session(lambda raw: None)
        with patch.object(transport, "TIMEOUT", 0.02), self.assertRaises(TimeoutError):
            await session.exchange(2, b"\x02\x11\x2c")
        self.assertEqual(len(self.writer.requests), 1)

    async def test_invalid_sensor_data_is_skipped_before_valid_status(self):
        def respond(raw):
            invalid = bytearray(STATUS)
            invalid[2] = 0xFF
            self.publish(protocol.encode_frame(0x8002, invalid))
            self.publish(protocol.encode_frame(0x8002, STATUS))
        session = self.make_session(respond)
        self.assertEqual((await session.exchange(protocol.READ_STATUS)).payload, STATUS)
        self.assertEqual(session.diagnostics["invalid_frames"], 1)

    async def test_retained_and_other_topic_messages_are_counted_but_not_accepted(self):
        def respond(raw):
            self.publish(protocol.encode_frame(0x8002, STATUS), header=0x31)
            self.publish(protocol.encode_frame(0x8002, STATUS), topic="unrelated-private-topic")
            self.publish(protocol.encode_frame(0x8002, STATUS))
        session = self.make_session(respond)
        self.assertEqual((await session.exchange(protocol.READ_STATUS)).payload, STATUS)
        self.assertEqual(session.diagnostics["retained"], 1)
        self.assertEqual(session.diagnostics["other_topics"], 1)
        self.assertNotIn("private", str(session.diagnostics))

    async def test_only_malformed_messages_produce_bounded_actionable_error(self):
        session = self.make_session(lambda raw: self.publish(b"online"))
        with patch.object(transport, "TIMEOUT", 0.02), self.assertRaises(protocol.UnsupportedResponse) as caught:
            await session.exchange(protocol.READ_STATUS)
        message = str(caught.exception)
        self.assertIn("MQTT connected", message)
        self.assertIn("invalid_frames=2", message)
        self.assertNotIn("private", message)
        self.assertEqual(len(self.writer.requests), 2)

    async def test_known_identified_format_is_not_downgraded_by_a_legacy_message(self):
        session = self.make_session(lambda raw: self.publish(protocol.encode_frame(0x8002, STATUS)), "identified")
        with patch.object(transport, "TIMEOUT", 0.02), self.assertRaises(protocol.UnsupportedResponse):
            await session.exchange(protocol.READ_STATUS)
        self.assertEqual(len(self.writer.requests), 1)
        self.assertEqual(session.frame_format, "identified")

    async def test_cloud_transport_caches_framing_across_connections_and_keeps_safe_summary(self):
        connections = []

        async def open_connection(*args, **kwargs):
            reader = asyncio.StreamReader()
            reader.feed_data(bytes.fromhex("200200009003000100"))

            def respond(raw):
                raw = base64.b64decode(raw, validate=True)
                topic = transport._mqtt_string("PTWIFI/O/123456")
                message_id = 1234 if len(raw) == 4 else protocol.decode_frames(raw, identified=True)[0].message_id
                response = protocol.encode_frame(0x8002, STATUS, message_id=message_id)
                reader.feed_data(transport.mqtt_packet(0x30, topic + base64.b64encode(response)))

            writer = PacketWriter(respond)
            connections.append(writer)
            return reader, writer

        cloud = transport.CloudTransport(123456, "private-mqtt-secret", object())
        with patch.object(transport.asyncio, "open_connection", new=AsyncMock(side_effect=open_connection)):
            for _ in range(2):
                async with cloud.session() as session:
                    self.assertEqual((await session.exchange(protocol.READ_STATUS)).payload, STATUS)
        self.assertEqual([len(writer.requests) for writer in connections], [2, 1])
        self.assertEqual(cloud.frame_format, "identified")
        self.assertEqual(cloud.last_exchange["result"], "confirmed")
        self.assertNotIn("123456", str(cloud.last_exchange))
        self.assertNotIn("private-mqtt-secret", str(cloud.last_exchange))


if __name__ == "__main__":
    unittest.main()
