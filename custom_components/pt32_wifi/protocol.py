"""PT32 WiFi messages recovered from EOB PT-WIFI 1.1.165.0."""

from dataclasses import dataclass
import math
import struct

READ_STATUS = 0x8002
WRITE_STATUS = 0x0002
MAX_PAYLOAD = 4096
HEADER_FLAG_0X4000 = 0x4000
MIN_TEMPERATURE = 10.0
MAX_TEMPERATURE = 30.0


class PT32Error(Exception):
    """Base communication error, safe to display without credentials."""


class CannotConnect(PT32Error):
    """The device or service did not answer correctly."""


class InvalidAuth(PT32Error):
    """The account or device credentials were rejected."""


class UnsupportedResponse(PT32Error):
    """The supplied app's protocol does not describe this response."""


class WriteUnconfirmed(PT32Error):
    """A command was sent but its resulting state could not be confirmed."""


@dataclass(frozen=True)
class Frame:
    command: int
    payload: bytes
    message_id: int | None = None
    header_flags: int = 0


def decode_payload_length(value: int) -> int:
    """Separate the observed header flag without accepting unknown high bits.

    Native routine 0x021DC050 uses byte 3 to size short replies, ignoring byte 2.
    The captured status has 0x4008 here, followed by exactly eight status bytes.
    The meaning of 0x4000 is unknown; it is not a payload length or mode bit.
    """
    length = value & ~HEADER_FLAG_0X4000
    if length > MAX_PAYLOAD:
        raise UnsupportedResponse("Oversized PT32 payload or unsupported header flags")
    return length


def encode_frame(command: int, payload: bytes = b"", *, message_id: int | None = None) -> bytes:
    """Encode a legacy frame or an identified frame; local calls stay legacy."""
    if not 0 <= command <= 0xFFFF or len(payload) > MAX_PAYLOAD:
        raise ValueError("Invalid command or payload length")
    if message_id is not None:
        if isinstance(message_id, bool) or not isinstance(message_id, int) or not 0 <= message_id <= 65535:
            raise ValueError("Invalid message ID")
        return struct.pack(">HHH", command, message_id, len(payload)) + payload
    return struct.pack(">HH", command, len(payload)) + payload


def decode_frames(data: bytes, *, identified: bool = False) -> list[Frame]:
    """Decode complete frames; reject truncation instead of guessing offsets."""
    frames = []
    position = 0
    header_size = 6 if identified else 4
    while position < len(data):
        if len(data) - position < header_size:
            raise UnsupportedResponse("Incomplete PT32 header")
        if identified:
            command, message_id, length_field = struct.unpack_from(">HHH", data, position)
        else:
            command, length_field = struct.unpack_from(">HH", data, position)
            message_id = None
        length = decode_payload_length(length_field)
        if position + header_size + length > len(data):
            raise UnsupportedResponse("Incomplete or oversized PT32 payload")
        frames.append(Frame(command, data[position + header_size:position + header_size + length], message_id, length_field & HEADER_FLAG_0X4000))
        position += header_size + length
    return frames


@dataclass(frozen=True)
class ThermostatState:
    current_temperature: float | None
    target_temperature: float | None
    program: int
    automatic: bool
    off: bool
    summer: bool
    heating: bool
    holiday: bool
    holiday_planned: bool
    raw_payload: bytes
    geofencing_active: bool = False


def decode_status(payload: bytes) -> ThermostatState:
    """Decode the eight-byte response to command 0x8002."""
    if len(payload) != 8:
        raise UnsupportedResponse(f"Expected 8 status bytes, received {len(payload)}")
    measured_error = bool(payload[6] & 0x80)
    fraction = payload[2] & 0x0F
    if (not measured_error and fraction > 9) or payload[3] > 9:
        raise UnsupportedResponse("Invalid PT32 temperature fraction or program")
    temperature = payload[0] + fraction / 10
    if payload[4] & 0x80:
        temperature = -temperature
    if not measured_error and not -50 <= temperature <= 125:
        raise UnsupportedResponse("Measured temperature is outside the PT32 range")
    target = payload[5] / 2 if payload[5] else None
    if target is not None and not 3 <= target <= 39:
        raise UnsupportedResponse("Invalid desired temperature")
    return ThermostatState(
        current_temperature=None if measured_error else round(temperature, 1),
        target_temperature=target,
        program=payload[3],
        automatic=bool(payload[4] & 0x01),
        off=bool(payload[6] & 0x04),
        summer=bool(payload[7] & 0x02),
        heating=bool(payload[6] & 0x40),
        holiday=bool(payload[4] & 0x02),
        holiday_planned=bool(payload[7] & 0x01),
        raw_payload=bytes(payload),
        geofencing_active=bool(payload[7] & 0x40),
    )


def validate_temperature(temperature: float) -> None:
    """Apply the integration's write limits without restricting measured values."""
    if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not math.isfinite(temperature):
        raise ValueError("Temperature must be a finite number")
    if not MIN_TEMPERATURE <= temperature <= MAX_TEMPERATURE:
        raise ValueError(f"Temperature must be between {MIN_TEMPERATURE:g} and {MAX_TEMPERATURE:g} degrees Celsius")
    if not math.isclose(temperature * 2, round(temperature * 2), abs_tol=1e-6):
        raise ValueError("Temperature must use 0.5 degree increments")


def temperature_payload(state: ThermostatState, temperature: float) -> bytes:
    """Change the setpoint while preserving the program and operating mode."""
    validate_temperature(temperature)
    if state.off or state.summer:
        raise PT32Error("Enable heating on the thermostat before changing its setpoint")
    if state.geofencing_active:
        raise PT32Error("Geolocation setback is active; select Home in EOB PT-WIFI before changing the setpoint")
    # Native _shouldActivateGeofencing controls bit 4. Ordinary controls keep
    # it clear and copy the mode/program so only the requested target changes.
    flags = int(state.automatic) | (int(state.holiday_planned) << 3)
    return bytes((state.program, flags, round(temperature * 2)))


def mode_payload(state: ThermostatState, automatic: bool) -> bytes:
    """Change AUTO/MANU while retaining the program and existing target byte."""
    if not isinstance(automatic, bool):
        raise ValueError("Automatic mode must be a boolean")
    if state.off or state.summer:
        raise PT32Error("Enable heating on the thermostat before changing AUTO/MANU")
    if state.geofencing_active:
        raise PT32Error("Geolocation setback is active; select Home in EOB PT-WIFI before changing AUTO/MANU")
    if state.target_temperature is None or len(state.raw_payload) != 8:
        raise UnsupportedResponse("A valid current target is required before changing AUTO/MANU")
    # Change only AUTO, keep geofencing activation clear, and copy the target
    # byte rather than send a zero placeholder or another setpoint.
    flags = int(automatic) | (int(state.holiday_planned) << 3)
    return bytes((state.program, flags, state.raw_payload[5]))
