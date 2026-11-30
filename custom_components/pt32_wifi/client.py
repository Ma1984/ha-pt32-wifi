"""Account discovery and the shared local/cloud thermostat client."""

import asyncio
from dataclasses import dataclass, field
import json
import logging
from typing import Any

import aiohttp

from .protocol import (
    CannotConnect, InvalidAuth, PT32Error, READ_STATUS, ThermostatState, UnsupportedResponse, WRITE_STATUS, WriteUnconfirmed,
    decode_status, mode_payload, temperature_payload, validate_temperature,
)

API_URL = "https://data.elektrobock.cz"
MAX_HTTP_BYTES = 2 * 1024 * 1024
_LOGGER = logging.getLogger(__name__)


def get_value(data: dict, key: str, default=None):
    """Accept ASP.NET's PascalCase and camelCase JSON naming policies."""
    return next((value for name, value in data.items() if name.casefold() == key.casefold()), default)


@dataclass(frozen=True)
class CloudDevice:
    serial: int
    name: str
    device_id: int
    device_type: int
    mqtt_password: str = field(repr=False)
    raw: dict[str, Any] = field(repr=False)


class CloudAccount:
    """Use only endpoints and request fields present in the supplied app."""

    def __init__(self, session: aiohttp.ClientSession, username: str, password: str) -> None:
        self.session = session
        self.username = username
        self.password = password
        self.token: str | None = None

    async def _request(self, method: str, path: str, body=None):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            async with self.session.request(method, API_URL + path, json=body, headers=headers, timeout=aiohttp.ClientTimeout(total=15), allow_redirects=False) as response:
                _LOGGER.debug("PT32 cloud %s %s -> HTTP %s", method, path, response.status)
                if response.status in (401, 403):
                    raise InvalidAuth("The cloud rejected the account credentials or permissions")
                if response.status != 200:
                    # The body of an error response carries no token or password.
                    _LOGGER.warning("PT32 cloud %s %s failed: HTTP %s, body: %s", method, path, response.status, (await response.text())[:300])
                    raise CannotConnect(f"The cloud returned HTTP {response.status}")
                raw = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    raw.extend(chunk)
                    if len(raw) > MAX_HTTP_BYTES:
                        raise UnsupportedResponse("Cloud response exceeds the integration's size limit")
                result = json.loads(raw)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CannotConnect("Cloud HTTP request failed or returned invalid JSON") from err
        if isinstance(result, dict) and get_value(result, "IsError") is True:
            raise PT32Error("The manufacturer's API returned an error")
        if isinstance(result, dict) and get_value(result, "Data") is not None:
            return get_value(result, "Data")
        return result

    async def devices(self) -> list[CloudDevice]:
        # A rejected or expired token must not be attached to the login request.
        self.token = None
        auth = await self._request("POST", "/api/Auth/login", {"UserName": self.username, "Password": self.password})
        if not isinstance(auth, dict):
            raise UnsupportedResponse("Unexpected cloud login response")
        token = get_value(auth, "AuthToken")
        user_id = get_value(auth, "Id")
        if not isinstance(token, str) or not token or isinstance(user_id, bool) or not isinstance(user_id, int):
            raise UnsupportedResponse("Cloud login did not return the expected authentication token and user ID")
        self.token = token
        items = await self._request("GET", f"/api/UsersDevices/{user_id}")
        if not isinstance(items, list):
            raise UnsupportedResponse("Cloud device list is not an array")
        _LOGGER.debug("PT32 cloud returned %d device item(s)", len(items))
        devices = []
        for item in items:
            if not isinstance(item, dict):
                raise UnsupportedResponse("Invalid item in cloud device list")
            device_type = get_value(item, "DeviceType")
            _LOGGER.debug("PT32 cloud item: type=%r serial=%r has_mqtt_pass=%s keys=%s", device_type, get_value(item, "UniqueIdentifier"),
                          bool(get_value(item, "MqttPass")), sorted(item))
            # These types use other product topic prefixes in the supplied app.
            if not isinstance(device_type, int) or isinstance(device_type, bool) or device_type < 0 or device_type in (3, 4, 7, 8, 13, 16, 19):
                continue
            serial = get_value(item, "UniqueIdentifier")
            if not isinstance(serial, int) or isinstance(serial, bool) or serial <= 0:
                continue
            if not get_value(item, "MqttPass"):
                detail = await self._request("POST", "/api/Device/GetDevice", item)
                if isinstance(detail, dict):
                    item = {**item, **detail}
            secret = get_value(item, "MqttPass")
            if not isinstance(secret, str) or not secret or len(secret.encode("utf-8", errors="replace")) > 65535 or "\x00" in secret:
                raise UnsupportedResponse("Cloud device details do not contain MqttPass")
            device_id = get_value(item, "DeviceId", 0)
            if not isinstance(device_id, int) or isinstance(device_id, bool):
                raise UnsupportedResponse("Cloud device details contain an invalid device ID")
            devices.append(CloudDevice(serial, str(get_value(item, "Name") or "PT32 WiFi"), device_id, device_type, secret, item))
        return devices


class PT32Client:
    """Serialize reads and confirm a changed setpoint with a fresh read."""

    def __init__(self, transport) -> None:
        self.transport = transport
        self.lock = asyncio.Lock()

    async def read(self) -> ThermostatState:
        async with self.lock:
            async with self.transport.session() as session:
                frame = await session.exchange(READ_STATUS)
                return decode_status(frame.payload)

    async def set_temperature(self, temperature: float) -> ThermostatState:
        validate_temperature(temperature)
        temperature = round(temperature * 2) / 2
        async with self.lock:
            async with self.transport.session() as session:
                before = decode_status((await session.exchange(READ_STATUS)).payload)
                payload = temperature_payload(before, temperature)
                try:
                    await session.exchange(WRITE_STATUS, payload)
                    after = decode_status((await session.exchange(READ_STATUS)).payload)
                    if after.target_temperature != temperature or after.automatic != before.automatic or after.program != before.program or after.off or after.summer:
                        raise WriteUnconfirmed("The thermostat has not confirmed the requested temperature with the previous mode and program")
                    return after
                except (PT32Error, OSError, TimeoutError, asyncio.IncompleteReadError) as err:
                    raise WriteUnconfirmed("The command may have been applied but could not be confirmed; refresh the thermostat state before retrying") from err

    async def set_automatic(self, automatic: bool) -> ThermostatState:
        """Switch AUTO/MANU without requesting a new target temperature."""
        if not isinstance(automatic, bool):
            raise ValueError("Automatic mode must be a boolean")
        async with self.lock:
            async with self.transport.session() as session:
                before = decode_status((await session.exchange(READ_STATUS)).payload)
                payload = mode_payload(before, automatic)
                if before.automatic == automatic:
                    return before
                try:
                    await session.exchange(WRITE_STATUS, payload)
                    after = decode_status((await session.exchange(READ_STATUS)).payload)
                    if after.automatic != automatic or after.program != before.program or after.off or after.summer:
                        raise WriteUnconfirmed("The thermostat has not confirmed the requested AUTO/MANU mode")
                    if not automatic and after.target_temperature != before.target_temperature:
                        raise WriteUnconfirmed("MANU was selected but the thermostat did not preserve its previous target")
                    return after
                except (PT32Error, OSError, TimeoutError, asyncio.IncompleteReadError) as err:
                    raise WriteUnconfirmed("The mode command may have been applied but could not be confirmed; refresh the thermostat state before retrying") from err
