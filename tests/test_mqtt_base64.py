"""Regress the user's captured Base64 messages and transport encoding."""

import base64
import unittest
from unittest.mock import patch

import test_mqtt_framing as framing_tests
from test_protocol_and_clients import STATUS, protocol, transport


class CloudCodecTests(unittest.TestCase):
    def test_exact_captured_messages_decode_without_inventing_a_temperature(self):
        captures = [(b"N91AAgAg", "37dd40020020"), (b"N+lAAn//", "37e940027fff")]
        for wire, expected_hex in captures:
            with self.subTest(wire=wire):
                decoded = transport.decode_mqtt_payload(wire, "base64")
                self.assertEqual(decoded.hex(), expected_hex)
                self.assertEqual(transport.encode_mqtt_payload(decoded, "base64"), wire)
                self.assertEqual(len(decoded), 6)
                with self.assertRaises(protocol.UnsupportedResponse):
                    protocol.decode_status(decoded)
                frame, = protocol.decode_frames(decoded)
                self.assertEqual(frame.command, int(expected_hex[:4], 16))
                self.assertEqual(frame.header_flags, 0x4000)
                self.assertEqual(frame.payload, decoded[4:])

    def test_base64_cloud_request_has_the_native_apps_legacy_frame(self):
        self.assertEqual(transport.encode_mqtt_payload(protocol.encode_frame(0x8002), "base64"), b"gAIAAA==")
        payload = protocol.encode_frame(2, bytes.fromhex("02112c"))
        self.assertEqual(transport.encode_mqtt_payload(payload, "base64"), b"AAIAAwIRLA==")

    def test_encoding_is_one_layer_and_strict(self):
        for wire in [b"not-base64!", b"N91AAgA", b"\xff\xfe"]:
            with self.subTest(wire=wire), self.assertRaises(protocol.UnsupportedResponse):
                transport.decode_mqtt_payload(wire, "base64")
        nested = base64.b64encode(b"N91AAgAg")
        self.assertEqual(transport.decode_mqtt_payload(nested, "base64"), b"N91AAgAg")
        with self.assertRaises(ValueError):
            transport.decode_mqtt_payload(b"", "guess")

    def test_raw_codec_does_not_change_binary_or_ascii_data(self):
        for wire in [b"N91AAgAg", protocol.encode_frame(0x8002, STATUS), b""]:
            self.assertEqual(transport.decode_mqtt_payload(wire, "raw"), wire)
            self.assertEqual(transport.encode_mqtt_payload(wire, "raw"), wire)


class Base64ExchangeTests(unittest.IsolatedAsyncioTestCase):
    # Reuse packet helpers without inheriting and rerunning the framing suite.
    make_session = framing_tests.MqttFramingTests.make_session
    publish = framing_tests.MqttFramingTests.publish

    async def test_captured_messages_before_a_real_status_are_not_accepted_as_status(self):
        def respond(wire):
            self.assertEqual(wire, b"gAIAAA==")
            self.publish(b"N91AAgAg")
            self.publish(b"N+lAAn//")
            self.publish(base64.b64encode(protocol.encode_frame(0x8002, STATUS)))
        session = self.make_session(respond)
        session.payload_encoding = "base64"
        result = await session.exchange(protocol.READ_STATUS)
        self.assertEqual(result.payload, STATUS)
        self.assertEqual(session.diagnostics.get("invalid_frames", 0), 0)
        self.assertEqual(session.diagnostics["unmatched_frames"], 2)
        self.assertEqual(session.diagnostics["last_wire_payload_length"], 16)
        self.assertEqual(session.diagnostics["last_payload_length"], 12)
        self.assertEqual(session.diagnostics["last_command"], "0x8002")
        self.assertEqual(len(self.writer.requests), 1)

    async def test_invalid_base64_does_not_abort_a_later_valid_read(self):
        def respond(wire):
            self.publish(b"invalid-base64!")
            self.publish(base64.b64encode(protocol.encode_frame(0x8002, STATUS)))
        session = self.make_session(respond)
        session.payload_encoding = "base64"
        self.assertEqual((await session.exchange(protocol.READ_STATUS)).payload, STATUS)
        self.assertEqual(session.diagnostics["invalid_encoding"], 1)

    async def test_only_the_captured_short_messages_never_report_success(self):
        session = self.make_session(lambda raw: self.publish(b"N91AAgAg"))
        session.payload_encoding = "base64"
        with patch.object(transport, "TIMEOUT", 0.02), self.assertRaises(protocol.UnsupportedResponse) as caught:
            await session.exchange(protocol.READ_STATUS)
        self.assertIn("encoding=base64", str(caught.exception))
        self.assertIn("last_command=0x37DD", str(caught.exception))
        self.assertEqual(session.diagnostics["result"], "no_matching_response")


if __name__ == "__main__":
    unittest.main()
