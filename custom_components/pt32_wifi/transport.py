"""Asynchronous local TCP and cloud MQTT transports, without a local broker."""

from contextlib import asynccontextmanager
import asyncio
import logging
import secrets
import ssl
import struct

import aiohttp

from .protocol import CannotConnect, Frame, InvalidAuth, MAX_PAYLOAD, READ_STATUS, UnsupportedResponse, decode_frames, encode_frame

TIMEOUT = 12
_LOGGER = logging.getLogger(__name__)
MQTT_WS_URL = "wss://mqtt.elbock.cz:8081/wss"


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
                if frame.command & 0x7FFF == command & 0x7FFF and (command != READ_STATUS or len(frame.payload) == 8):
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
        client_id = "HA_" + secrets.token_hex(9)
        body = _mqtt_string("MQTT") + bytes((4, 0xC2)) + struct.pack(">H", 60)
        body += _mqtt_string(client_id) + _mqtt_string(username) + _mqtt_string(password)
        await self.send(0x10, body)
        header, response = await read_mqtt_packet(self.reader)
        if header != 0x20 or len(response) != 2 or response[0] != 0 or response[1] > 5:
            raise UnsupportedResponse("Invalid MQTT CONNACK")
        _LOGGER.debug("PT32 MQTT CONNACK return code: %s", response[1])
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
            await self.send(0x30, _mqtt_string(self.topic_in) + encode_frame(command, payload))
            while True:
                header, data = await read_mqtt_packet(self.reader)
                if header >> 4 != 3:
                    if header >> 4 == 14:
                        raise CannotConnect("The cloud closed the MQTT session")
                    continue
                received = await self._receive_publish(header, data)
                if received is None:
                    continue
                for frame in decode_frames(received):
                    if frame.command & 0x7FFF == command & 0x7FFF and (command != READ_STATUS or len(frame.payload) == 8):
                        return frame


class WsStream:
    """Present a WebSocket as the reader/writer pair that MqttSession expects."""

    def __init__(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        self.ws = ws
        self.buffer = bytearray()
        self.out = bytearray()

    def write(self, data: bytes) -> None:
        self.out.extend(data)

    async def drain(self) -> None:
        if self.out:
            data = bytes(self.out)
            self.out.clear()
            await self.ws.send_bytes(data)

    async def readexactly(self, count: int) -> bytes:
        while len(self.buffer) < count:
            message = await self.ws.receive()
            if message.type != aiohttp.WSMsgType.BINARY:
                raise asyncio.IncompleteReadError(bytes(self.buffer), count)
            self.buffer.extend(message.data)
        data = bytes(self.buffer[:count])
        del self.buffer[:count]
        return data


class CloudTransport:
    """Use the manufacturer's MQTT broker over secure WebSocket and per-device credentials."""

    def __init__(self, serial: int, password: str, ssl_context: ssl.SSLContext, http: aiohttp.ClientSession) -> None:
        self.serial = serial
        self.password = password
        self.ssl_context = ssl_context
        self.http = http

    @asynccontextmanager
    async def session(self):
        ws = None
        try:
            async with asyncio.timeout(TIMEOUT):
                ws = await self.http.ws_connect(MQTT_WS_URL, ssl=self.ssl_context, protocols=("mqtt",))
                _LOGGER.debug("PT32 WebSocket connected to %s", MQTT_WS_URL)
                stream = WsStream(ws)
                session = MqttSession(stream, stream, f"PTWIFI/I/{self.serial:06d}", f"PTWIFI/O/{self.serial:06d}")
                await session.connect(f"PTWIFI_{self.serial:06d}", self.password)
            yield session
        except (OSError, TimeoutError, aiohttp.ClientError, asyncio.IncompleteReadError, UnicodeError) as err:
            _LOGGER.debug("PT32 cloud MQTT failed: %r", err)
            raise CannotConnect("Cloud MQTT connection failed or timed out") from err
        finally:
            if ws is not None and not ws.closed:
                try:
                    async with asyncio.timeout(2):
                        await ws.send_bytes(b"\xe0\x00")
                except (OSError, TimeoutError, aiohttp.ClientError):
                    pass
                await ws.close()
