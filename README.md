# ELEKTROBOCK PT32 WiFi for Home Assistant

![PT32 WiFi integration icon](custom_components/pt32_wifi/brand/icon.png)

[Český návod](README_CZ.md) · [Publishing guide](PUBLISHING_CZ.md) · [Changes](CHANGELOG.md)

[Update this repository through GitHub's website](UPDATE_GITHUB_CZ.md)

**Experimental custom integration, version 0.3.7.** Provides a thermostat entity for a PT32 WiFi through direct local TCP or the ELEKTROBOCK cloud.
This is an independent community project, not an official ELEKTROBOCK integration.

Version 0.3.6 adds a heating-demand binary sensor and keeps the existing Heat/Auto controls. It includes the geofencing, cloud startup and earlier Base64/header fixes.
Upgrade and restart Home Assistant; an already saved entry can be retained. If geolocation setback is still active, select Home in EOB PT-WIFI before using the HA controls.

The user has confirmed cloud entity loading and temperature readings; the corrected 0.3.5 control behavior and local operation still require hardware verification.
Development tests use simulated devices, HTTP services, MQTT brokers and small Home Assistant API doubles.

## Features

- Current room temperature, target temperature and heating activity through a `climate` entity.
- A separate room-temperature sensor for history and automations.
- A heating-demand binary sensor showing the thermostat's reported boiler-relay output.
- Target-temperature writes from **10 to 30 °C in 0.5 °C steps**, including service calls and automations.
- Independent AUTO/MANU selection: HA `auto` runs the device schedule, while HA `heat` represents the device's MANU mode.
- Local IP/port configuration, or cloud account credentials followed by device selection.
- A read after each write to check the resulting setpoint, without automatic write retries.
- Configurable polling, connection reconfiguration, account reauthentication and redacted diagnostics.
- Cloud framing negotiation using read-only requests, support for identified replies, and recovery from unrelated malformed MQTT payloads.

The integration preserves the freshly read operating mode and program when constructing a setpoint write.
It can switch AUTO/MANU separately. It does not switch OFF/summer, edit weekly schedules, pair devices, change network settings or update firmware.
In AUTO, the device's schedule may later overwrite a temporary setpoint. Heating must already be enabled before writing a target or changing AUTO/MANU.
The 10–30 °C restriction applies to integration-originated writes; reported measurements and valid device targets are not clipped.
Adding or reloading the integration does not change the target temperature.

## Heating demand

Each connection now creates three entities: the existing thermostat and temperature sensor, plus a `binary_sensor` named Heating demand.
On means the PT32 reports its heating output as energized; off means it reports the output off. This is not a flame sensor and does not verify that the boiler is burning.
The value comes directly from the same status as the thermostat, rather than a comparison between current and target temperatures.
It shares the polling interval: by default 60 seconds through the cloud and 30 seconds locally. It becomes unavailable if the coordinator cannot refresh the device.
The new entity is added on upgrade/restart; the existing thermostat and temperature sensor keep their identities. The Heat/Auto labels remain unchanged.

## Independent temperature and mode controls

Since 0.3.7, integration options include **Use heating (MANU) mode only**, disabled by default. When enabled, active heating advertises Heat only,
delivered Auto requests select MANU, and temperature changes first select MANU. Polling also restores MANU if normal heating is found in AUTO.
OFF, summer mode and geolocation setback are not overridden. Reload each HomeKit Bridge after changing the option to refresh its supported-mode list.

| HA mode | PT32 mode | Behavior |
| --- | --- | --- |
| `auto` / Automatic | AUTO | The thermostat runs its stored time program. |
| `heat` / Heat | MANU, the hand icon in the original app | The thermostat holds the current fixed target. |

Moving the temperature control sends a setpoint request and preserves the mode read from the thermostat immediately before the write.
Changing AUTO/MANU uses a separate request and retains the current program and target byte. Both ordinary controls leave the geofencing-activation flag clear.
AUTO can immediately select a different temperature from its time program; the integration reports that resulting temperature without forcing the old value back.
When selecting MANU, a changed target in the readback is reported as unconfirmed instead of claiming that the setpoint was preserved.
No uncertain write is automatically repeated. Selecting a mode that is already active reads fresh state without sending another mode command.

## Geolocation setback

Versions through 0.3.4 set payload bit 4 during temperature changes. Native metadata establishes that this bit activates geofencing; the previous interpretation was incorrect.
This can store a requested target while activating another temperature regime, consistent with the reported globe icon and disabled temperature control in the original app.
Version 0.3.5 keeps the bit clear. Active setback is available as `geofencing_active` on the existing entities and in diagnostics; it is not a new entity or a control switch.
The integration reads an existing active setback but refuses temperature/AUTO/MANU writes until Home is selected in EOB PT-WIFI. It does not automatically cancel location settings.
See the manufacturer's geolocation explanation on pages 14–15 of https://www.elektrobock.cz/pt32-wifi-v14-02-navod/f1115.

Use separate actions in automations, replacing the example entity ID with your thermostat:

```yaml
action: climate.set_temperature
target:
  entity_id: climate.living_room_pt32
data:
  temperature: 22.5
```

```yaml
action: climate.set_hvac_mode
target:
  entity_id: climate.living_room_pt32
data:
  hvac_mode: auto
```

Select MANU with `hvac_mode: heat` in the second action. A single temperature action requesting a different `hvac_mode` is rejected before any write;
send two separate actions when you intend to change both controls. If the device is OFF or in summer mode, enable heating on the device or in its original app first.

## Requirements

- Home Assistant **2026.3.0 or newer** for this HACS package, including its bundled brand images.
- A PT32 WiFi and network access from Home Assistant to the selected connection.
- For cloud access, an existing ELEKTROBOCK account with the thermostat already associated.

| Connection | Configuration | Communication | Default polling |
| --- | --- | --- | --- |
| Local | Thermostat IP or hostname and TCP port | Direct TCP, default port `4000` | 30 seconds |
| Cloud | ELEKTROBOCK account username and password, then device selection | HTTPS API and the manufacturer's MQTT broker over TLS | 60 seconds |

Your own MQTT broker is not required for either connection. Local TCP and cloud MQTT are different transports.
The original Windows application does not need to be installed.

## Install with HACS

This repository is intended to be added as a **custom repository**. It is not currently claimed to be part of HACS's default catalog.

1. Open HACS and select **Custom repositories** from the three-dot menu.
2. Add `https://github.com/Ma1984/ha-pt32-wifi` with type **Integration**.
3. Download **ELEKTROBOCK PT32 WiFi** and restart Home Assistant.
4. Open **Settings → Devices & services → Add integration** and search for **ELEKTROBOCK PT32 WiFi**.
5. Select local or cloud and complete the configuration.

HACS reads the integration directly from the repository. Do not upload only an installation ZIP into an otherwise empty GitHub repository.

### Manual installation or upgrade

Copy `custom_components/pt32_wifi` from this repository into `<config>/custom_components/pt32_wifi` and restart Home Assistant.
The installation path must contain `<config>/custom_components/pt32_wifi/manifest.json`.
Upgrading from 0.1.x, 0.2.0 or the uploaded 0.3.0 snapshot does not require deleting existing entries; the integration domain and stored configuration format are unchanged.

## Cloud behavior and limitations

Since 0.3.2, outgoing cloud frames are Base64-encoded and incoming payloads are Base64-decoded before parsing.
The legacy status query is sent as `gAIAAA==`, representing `80 02 00 00`. Base64 is an encoding, not an additional encryption algorithm; TLS protects the connection.
The native PT32 app's message getter confirms this outgoing encoding for PT32 cloud communication.

Version 0.3.3 fixes the next confirmed bug: the received header field `40 08` was treated as a length of 16,392, rejecting an eight-byte status.
The observed `0x4000` flag is now preserved separately from the length. The native app sizes these short replies from byte 3, ignoring byte 2.
The exact captured message `gAJACBMAAAMAJgAg` decodes to 19 °C measured, 19 °C target, MANU, program 3 and output off under the recovered layout.
This verifies the decoder against a received device message; agreement with the physical display and live control writes remain unverified.
The earlier short captures are complete flagged frames of unrelated types, with two-byte payloads. They cannot satisfy a status read.
Unsupported or malformed messages are ignored while waiting within a bounded timeout; truncation and payload limits remain enforced.
Cloud reads try legacy framing first and then identified framing if necessary; a complete identified message can trigger the second read sooner.
The identified format is `[type:2, request_id:2, payload_length:2, payload]`; replies must echo the request ID. The current PT32 command types remain unchanged.
The successful format is cached for the lifetime of the cloud transport. With no response, initial negotiation can take up to about 24 seconds plus connection setup.
Control writes use the format selected by the preceding read and are never retried automatically. Local TCP still uses the original four-byte header.
The related EOB project targets other devices, so this compatibility change does not establish PT32 support for their command types or confirm this firmware's format.

The client signs in through `https://data.elektrobock.cz`, obtains the selected device record and connects to `mqtt.elbock.cz:8883` with verified TLS.
It subscribes to `PTWIFI/O/<serial>` and publishes Base64-encoded binary requests to `PTWIFI/I/<serial>`, with the serial padded to at least six digits.
The manufacturer's broker is separate from any MQTT broker configured in Home Assistant.

The current implementation uses the API record's nonempty `MqttPass` as the device MQTT password.
The original application also has an `MqttPassword` property; the complete derived credential path and live acceptance remain unverified.
An API login succeeding does not establish that the MQTT credentials or firmware protocol are supported.
Initial setup and reauthentication must complete a status read before credentials are accepted.

Legacy frames do not identify individual requests. Another active client using the same device can produce an indistinguishable legacy status response.
For initial validation, use one control path at a time and compare readings and resulting setpoints with the thermostat display.

## Troubleshooting

- Confirm that Home Assistant can reach the thermostat's TCP address, or the cloud hosts on ports 443 and 8883.
- A connection or protocol error can indicate an unsupported firmware format or device-credential derivation, rather than an incorrect account password.
- If a write is unconfirmed, it may have been applied. Refresh and check the display before retrying.
- On setup failure, the HA log includes `PT32 cloud status validation failed` with MQTT message counts, the last command type and its byte length.
- `invalid_frames` counts rejected framing or status data; `unmatched_frames` includes wrong request IDs and unrelated response types. Retained replies remain excluded.
- `last_header_flags` records the separately parsed header flag; the captured reply has `0x4000`. Its device-side meaning is not established.
- If supported by the firmware, a configured local service/access password may require an additional protocol step that is not implemented.

Download diagnostics from the integration entry menu and open an [issue](https://github.com/Ma1984/ha-pt32-wifi/issues) with the model,
firmware, Home Assistant version, integration version, connection type and exact error. Diagnostics omit account passwords, API tokens, IP addresses and serial numbers.

## Development and verification

Tests require Python 3.12 or newer and the test dependencies below. They do not start Home Assistant or connect to a physical PT32.

```shell
python -m pip install -r requirements-test.txt
python tools/validate_repository.py
python -m unittest discover -s tests -v
python tools/build_release.py --output dist/pt32_wifi.zip
```

GitHub Actions are configured for unit tests, HACS validation and Hassfest. The remote HACS/Hassfest jobs must pass in the published repository;
their configuration is not a claim that they have already run successfully. See [VALIDATION.md](VALIDATION.md) for the exact verification scope.

Read [PROTOCOL.md](PROTOCOL.md) for reconstructed protocol details and limitations, and [CONTRIBUTING.md](CONTRIBUTING.md) before contributing.

## License

Project code, documentation and original icon assets are available under the [MIT License](LICENSE).
ELEKTROBOCK and product names identify compatible equipment; the project does not distribute the manufacturer's application, firmware, logos or credentials.
