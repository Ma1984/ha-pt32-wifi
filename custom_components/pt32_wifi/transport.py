"""Asynchronous local TCP and cloud MQTT transports, without a local broker."""

from contextlib import asynccontextmanager
import asyncio
import base64
import binascii
import logging
import secrets
import ssl
import struct

from .protocol import (
    CannotConnect,
    Frame,
    InvalidAuth,
    MAX_PAYLOAD,
    READ_STATUS,
    UnsupportedResponse,
    decode_frames,
    encode_frame,
)

_LOGGER = logging.getLogger(__name__)

TIMEOUT = 12
MQTT_HOST = "mqtt.elbock.cz"
MQTT_PORT = 8883
DIAGNOSTIC_PREVIEW_BYTES = 256


def _mqtt_string(value: str) -> bytes:
    encoded = value.encode("utf-8")
    if len(encoded) > 65535 or "\x00" in value:
        raise ValueError("Invalid MQTT string")
    return struct.pack(">H", len(encoded)) + encoded


def mqtt_packet(header: int, payload: bytes) -> bytes:
    """Encode MQTT's variable-length packet size."""
    length = len(payload)
    if length > 1048576:
        raise ValueError("MQTT packet exceeds the integration's limit")
    output = bytearray((header,))
    while True:
        digit = length % 128
        length //= 128
        output.append(digit | (0x80 if length else 0))
        if not length:
            return bytes(output) + payload


async def read_mqtt_packet(reader: asyncio.StreamReader) -> tuple[int, bytes]:
    header = (await reader.readexactly(1))[0]
    length = 0
    for index in range(4):
        digit = (await reader.readexactly(1))[0]
        length += (digit & 0x7F) << (index * 7)
        if length > 1048576:
            raise UnsupportedResponse("MQTT packet exceeds the integration's limit")
        if not digit & 0x80:
            return header, await reader.readexactly(length)
    raise UnsupportedResponse("Invalid MQTT remaining length")


def _frame_diagnostic(data: bytes) -> str:
    """Describe possible PT32 frames for diagnostics without changing parsing."""
    try:
        frames = decode_frames(data)
    except UnsupportedResponse as err:
        return f"invalid ({err})"

    if not frames:
        return "no frames"
    return ", ".join(
        f"command=0x{frame.command:04X}/payload={len(frame.payload)}"
        for frame in frames
    )


def _log_mqtt_payload_diagnostics(header: int, received: bytes) -> None:
    """Log bounded raw/text/Base64 views; never use decoded data for transport."""
    preview = received[:DIAGNOSTIC_PREVIEW_BYTES]
    truncated = len(received) > len(preview)
    qos = (header >> 1) & 0x03
    retained = bool(header & 0x01)

    _LOGGER.debug(
        "PT32 MQTT PUBLISH: header=0x%02X qos=%d retain=%s payload_length=%d "
        "raw_hex%s=%s raw_text%s=%r raw_frames=%s",
        header,
        qos,
        retained,
        len(received),
        "_preview" if truncated else "",
        preview.hex(" "),
        "_preview" if truncated else "",
        preview.decode("utf-8", errors="backslashreplace"),
        _frame_diagnostic(received),
    )

    try:
        decoded = base64.b64decode(received, validate=True)
    except (binascii.Error, ValueError):
        _LOGGER.debug("PT32 MQTT Base64 diagnostic: payload is not strict Base64")
        return

    decoded_preview = decoded[:DIAGNOSTIC_PREVIEW_BYTES]
    decoded_truncated = len(decoded) > len(decoded_preview)
    _LOGGER.debug(
        "PT32 MQTT Base64 diagnostic: valid=True decoded_length=%d "
        "decoded_hex%s=%s decoded_text%s=%r decoded_frames=%s",
        len(decoded),
        "_preview" if decoded_truncated else "",
        decoded_preview.hex(" "),
        "_preview" if decoded_truncated else "",
        decoded_preview.decode("utf-8", errors="backslashreplace"),
        _frame_diagnostic(decoded),
    )


async def _close_writer(writer: asyncio.StreamWriter) -> None:
    writer.close()
    try:
        async with asyncio.timeout(2):
            await writer.wait_closed()
    except (OSError, TimeoutError):
        pass


class LocalSession:
    """One serialized exchange stream to a thermostat."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader = reader
        self.writer = writer

    async def exchange(self, command: int, payload: bytes = b"") -> Frame:
        async with asyncio.timeout(TIMEOUT):
            self.writer.write(encode_frame(command, payload))
            await self.writer.drain()
            while True:
                header = await self.reader.readexactly(4)
                response_command, length = struct.unpack(">HH", header)
                if length > MAX_PAYLOAD:
                    raise UnsupportedResponse("Local PT32 payload is too large")
                frame = Frame(response_command, await self.reader.readexactly(length))
                if frame.command & 0x7FFF == command & 0x7FFF and (
                    command != READ_STATUS or len(frame.payload) == 8
                ):
                    return frame


class LocalTransport:
    """Connect only to the explicitly configured local address."""

    def __init__(self, host: str, port: int = 4000) -> None:
        self.host = host
        self.port = port

    @asynccontextmanager
    async def session(self):
        writer = None
        try:
            async with asyncio.timeout(TIMEOUT):
                reader, writer = await asyncio.open_connection(self.host, self.port)
            yield LocalSession(reader, writer)
        except (OSError, TimeoutError, asyncio.IncompleteReadError, UnicodeError) as err:
            raise CannotConnect("Local thermostat connection failed or timed out") from err
        finally:
            if writer is not None:
                await _close_writer(writer)


class MqttSession:
    """A short-lived MQTT 3.1.1 session with confirmed subscription."""

    def __init__(self, reader, writer, topic_in: str, topic_out: str) -> None:
        self.reader = reader
        self.writer = writer
        self.topic_in = topic_in
        self.topic_out = topic_out

    async def send(self, header: int, body: bytes) -> None:
        async with asyncio.timeout(TIMEOUT):
            self.writer.write(mqtt_packet(header, body))
            await self.writer.drain()

    async def connect(self, username: str, password: str) -> None:
        async with asyncio.timeout(TIMEOUT):
            await self._connect(username, password)

    async def _connect(self, username: str, password: str) -> None:
        client_id = "HA_PT32_" + secrets.token_hex(8)
        body = _mqtt_string("MQTT") + bytes((4, 0xC2)) + struct.pack(">H", 30)
        body += _mqtt_string(client_id) + _mqtt_string(username) + _mqtt_string(password)
        await self.send(0x10, body)
        header, response = await read_mqtt_packet(self.reader)
        if header != 0x20 or len(response) != 2 or response[0] != 0 or response[1] > 5:
            raise UnsupportedResponse("Invalid MQTT CONNACK")
        if response[1] in (4, 5):
            raise InvalidAuth("The cloud rejected the thermostat MQTT credentials")
        if response[1] != 0:
            raise CannotConnect("The MQTT broker refused the connection")

        await self.send(0x82, b"\x00\x01" + _mqtt_string(self.topic_out) + b"\x00")
        while True:
            header, response = await read_mqtt_packet(self.reader)
            if header == 0x90:
                if len(response) != 3 or response[:2] != b"\x00\x01" or response[2] != 0:
                    raise CannotConnect("The cloud refused the thermostat subscription")
                return
            if header >> 4 == 3:
                # Messages received before SUBACK predate our status request.
                await self._receive_publish(header, response)
            else:
                raise UnsupportedResponse("Unexpected MQTT packet before SUBACK")

    async def _receive_publish(self, header: int, data: bytes) -> bytes | None:
        if len(data) < 2:
            raise UnsupportedResponse("Incomplete MQTT topic")
        topic_length = int.from_bytes(data[:2], "big")
        position = 2 + topic_length
        if not topic_length or position > len(data):
            raise UnsupportedResponse("Incomplete MQTT topic")
        topic = data[2:position].decode("utf-8")
        qos = (header >> 1) & 3
        if qos > 1:
            raise UnsupportedResponse("Unexpected MQTT publish quality of service")
        if qos == 1:
            if position + 2 > len(data) or data[position:position + 2] == b"\x00\x00":
                raise UnsupportedResponse("Missing MQTT packet identifier")
            await self.send(0x40, data[position:position + 2])
            position += 2
        if topic != self.topic_out or header & 1:
            return None
        return data[position:]

    async def exchange(self, command: int, payload: bytes = b"") -> Frame:
        async with asyncio.timeout(TIMEOUT):
            request = _mqtt_string(self.topic_in) + encode_frame(command, payload)
            _LOGGER.debug(
                "PT32 MQTT request: command=0x%04X topic=%s data=%s",
                command,
                self.topic_in,
                request.hex(" "),
            )
            await self.send(0x30, request)

            while True:
                header, data = await read_mqtt_packet(self.reader)
                if header >> 4 != 3:
                    if header >> 4 == 14:
                        raise CannotConnect("The cloud closed the MQTT session")
                    continue

                received = await self._receive_publish(header, data)
                if received is None:
                    continue

                _log_mqtt_payload_diagnostics(header, received)

                # IMPORTANT: Keep parsing the original bytes. Base64 output above
                # is diagnostic only until its use is established from evidence.
                for frame in decode_frames(received):
                    if frame.command & 0x7FFF == command & 0x7FFF and (
                        command != READ_STATUS or len(frame.payload) == 8
                    ):
                        return frame


class CloudTransport:
    """Use the manufacturer's TLS broker and per-device credentials."""

    def __init__(self, serial: int, password: str, ssl_context: ssl.SSLContext) -> None:
        self.serial = serial
        self.password = password
        self.ssl_context = ssl_context

    @asynccontextmanager
    async def session(self):
        writer = None
        try:
            async with asyncio.timeout(TIMEOUT):
                reader, writer = await asyncio.open_connection(
                    MQTT_HOST,
                    MQTT_PORT,
                    ssl=self.ssl_context,
                    server_hostname=MQTT_HOST,
                )
                session = MqttSession(
                    reader,
                    writer,
                    f"PTWIFI/I/{self.serial:06d}",
                    f"PTWIFI/O/{self.serial:06d}",
                )
                await session.connect(f"PTWIFI_{self.serial:06d}", self.password)
            yield session
        except (OSError, TimeoutError, asyncio.IncompleteReadError, UnicodeError) as err:
            raise CannotConnect("Cloud MQTT connection failed or timed out") from err
        finally:
            if writer is not None:
                try:
                    async with asyncio.timeout(2):
                        writer.write(b"\xe0\x00")
                        await writer.drain()
                except (OSError, TimeoutError):
                    pass
                await _close_writer(writer)
