# PT32 WiFi implementation notes

## Evidence and limits

Input: the user-supplied EOB PT-WIFI AppxBundle, identity version 1.1.165.0, application package `Pt32WifiMqtt.UWP_1.1.165.0_x86.appx`.
The executable DLL uses .NET Native and has no CLR IL metadata. Native reflection metadata and selected x86 routines were inspected without executing the application.

The protocol below is reconstructed from those routines. It has **not** been verified against a physical thermostat, a packet capture, the live manufacturer account API, or a running Home Assistant instance.
All test devices, HTTP responses, and MQTT responses are synthetic. Passing tests establishes consistency of this implementation, not compatibility with every device or current server deployment.

The original app, its executable code, unrelated embedded credentials, and extracted resources are not redistributed in this package.

## Local transport

- TCP address comes from the integration's configuration.
- Default port: **4000** (`0xFA0` in native routines `0x029F2480` and `0x02AE6060`).
- Frame: two command bytes, two big-endian payload-length bytes, then payload.
- Native frame composition: `0x028128E0`, `0x028129F0`, `0x02812A60`.
- Read status: `80 02 00 00`.
- Status response type has an eight-byte payload, represented by native type `0x00448D7C` and saver `0x02964C80`.
- Status write: command `00 02`, with a three-byte payload produced by native routine `0x02AC5570`.

Local messages with optional identification, chained messages, service authentication, and firmware maintenance remain outside this implementation.
The integration uses the unchained message format present in the app. A firmware that requires another format will need an adjustment after obtaining its response.

## Status payload

Byte offsets refer to the eight-byte payload, after the four-byte frame header.

| Offset | Relevant interpretation |
| --- | --- |
| 0 | Integer part of current temperature |
| 1 | External sensor integer part; not exposed in this version |
| 2, low nibble | Current temperature tenths |
| 2, high nibble | External sensor tenths; not exposed in this version |
| 3 | Selected program |
| 4, bit 0 | Automatic mode |
| 4, bit 1 | Holiday selected |
| 4, bit 7 | Current temperature is negative |
| 5 | Desired temperature multiplied by 2; zero is an inactive/unset value |
| 6, bit 2 | Off selected |
| 6, bit 6 | Heating output on |
| 6, bit 7 | Current temperature measurement error |
| 7, bit 0 | Holiday planned |
| 7, bit 1 | Summer mode |

The three-byte setpoint payload is `[selected_program, flags, target_times_two]`.
Flags preserve AUTO (bit 0) and a planned holiday (bit 3); bit 4 requests a temperature change.
Geolocation update flags remain clear. The implementation requires a valid current status before constructing a write and refuses writes in OFF/summer mode.
It reads the status again after a write and reports an unconfirmed operation if the requested target is not observed. No automatic write retry is performed.

Version 0.1.1 restricts integration-originated setpoints to **10–30 °C in 0.5 °C steps**, including the HA service and direct client API.
Validation occurs before opening a connection. This is a user-requested control policy, not the hardware's measurement range or a firmware setting.
Reported temperatures are not clipped: valid device targets throughout its documented 3–39 °C range remain visible.
When the sensor-error flag is set, invalid measurement bytes do not discard the otherwise valid status.

Read exchanges require eight payload bytes, so an empty or three-byte write acknowledgement cannot be decoded as thermostat status.
Legacy framing does not correlate requests using message IDs. An otherwise valid non-retained status emitted by another client can still be indistinguishable from a requested response.

## Cloud framing compatibility in 0.3.1

The supplied source archive of `jakubhegr18-design/eob-wifi-hass` builds MQTT payloads as two type bytes, a two-byte request ID, a two-byte length, and data.
It uses `MqttPass` directly and MQTT over secure WebSockets on port 8081, path `/wss`. It does not apply additional payload encryption.
Its device filter selects TS11, U2 and PT14, not PT32. This is evidence for an EOB framing variant, not proof of PT32 firmware acceptance.
No code from that project is redistributed here; the compatibility implementation follows the observed layout.

Cloud status reads start with the existing legacy format. On timeout, or after a complete identified frame that cannot be parsed as legacy, one identified status read is attempted.
Identified reads retain the PT32 `0x8002` request type and eight-byte status interpretation. Identified replies must match the request ID, response type and valid status data.
Request IDs increase within a session, modulo 64000. A successful format is retained across connections of the same transport instance.
Unknown, empty, mismatched and malformed messages cannot confirm a write. No temperature or mode write is repeated or used as a format probe.
Incoming malformed payloads no longer immediately abort an operation; unsupported responses still fail at the bounded deadline with diagnostic counts and last observed type/length.
Legacy mode still has no request correlation. Other command families, chained/multi-read replies and Base64 payload transport are not inferred from arbitrary incoming data.
The MQTT TLS endpoint remains port 8883, since the user's report establishes that their broker connection reaches the payload-processing stage.

The user's reported decoder error is evidence of a live failure. No raw device message was supplied, so all new packet fixtures remain synthetic.

## Independent AUTO/MANU control in 0.2.0

The native serializer `0x02AC5570` assembles the AUTO flag in bit 0 from the same status field updated by `0x02965B70` (`IsAutoModeSelected`).
It sets or clears the explicit temperature-change bit 4 independently, according to the message object's boolean at offset `0x08`.
The message factory `0x029E82E0` passes that boolean through; existing callers include a false argument at `0x029F54B9`.
This establishes separate mode/setpoint flags in the reconstructed message, not live device acceptance.

The new mode-only payload is `[current_program, requested_auto | (holiday_planned << 3), unchanged_target_byte]` with bit 4 clear.
The program, planned-holiday flag and current target byte are copied from a fresh status; geolocation-update bits remain clear.
It deliberately preserves the status target byte instead of sending a zero placeholder. This is an implementation choice for retaining the current setpoint;
the app's serializer can also choose a cached manual/program temperature depending on its UI state. Device-side semantics require hardware verification.

The client refuses mode-only writes when OFF/summer is active or no valid target is available. A request for the current active mode only reads fresh status.
Otherwise it writes once and reads again to verify AUTO/MANU, the selected program and active heating mode.
MANU additionally requires the previous target to remain unchanged; a mismatch is unconfirmed and never triggers an automatic corrective temperature write.
AUTO may select its schedule's current target, so the readback target is reported even when it differs from the preceding mode.
The client uses the same lock for mode, temperature and polling operations. A setpoint write also checks that the returned mode/program were preserved.

HA maps `HVACMode.AUTO` to device AUTO and `HVACMode.HEAT` to device MANU. OFF remains a reported-only state in this release.
The HA temperature action never invokes the mode setter; a request combining a different mode with a target is rejected and must be sent as separate actions.

## Cloud account API

- Base URL found in the app: `https://data.elektrobock.cz`.
- `POST /api/Auth/login`, JSON fields `UserName` and `Password`.
- Reflected request model: `AuthenticationRequest`; response: `AuthenticationResponse`, including `Id`, `Login`, and `AuthToken`.
- Subsequent requests use `Authorization: Bearer <AuthToken>`.
- `GET /api/UsersDevices/{Id}` returns device records described by `DeviceModelBase`.
- Relevant device fields: `UniqueIdentifier`, `DeviceType`, `DeviceId`, `Name`, and `MqttPass`.
- `POST /api/Device/GetDevice`, with the known device model, obtains details if the list omits its MQTT password.
- The API client's internal result type is `WebRequestResult<T>`; direct JSON data and a corresponding `Data` envelope are accepted.

Native endpoint references: login `0x02AAB980`, device list `0x02AAA620`, authorization `0x02AAA930`.
No credentials were supplied and no live account login was attempted during development.

## Cloud MQTT

- Manufacturer broker: `mqtt.elbock.cz`, TLS port **8883**, found in `0x029A8060`.
- Device username: `PTWIFI_<serial padded to at least six decimal digits>`; formatter `0x029A9130`.
- Device password comes from the authenticated device record.
- The implementation currently uses the record's nonempty `MqttPass` field. The app also reflects a `MqttPassword` getter; complete credential derivation remains unverified.
- The observed base-model field at offset `0x58` is copied by `0x029F2200` and returned directly by `0x02992F10` / thunk `0x02E33B2C`.
  This alone does not establish every derived-model getter, server response, or legacy-device fallback.
- Publish binary frames to `PTWIFI/I/<serial padded to at least six decimal digits>`.
- Subscribe to `PTWIFI/O/<serial padded to at least six decimal digits>`.
- Topic formatter: `0x021DCAC0`; direction selection: native send `0x021DC720` and subscription setup `0x029A8060`.
- The integration generates a separate random MQTT client ID; it does not reuse the official app's session ID.

The small MQTT transport implements only the subset it needs: MQTT 3.1.1 CONNECT, checked CONNACK, SUBSCRIBE with checked SUBACK, outgoing QoS 0 PUBLISH,
incoming QoS 0/1 PUBLISH with PUBACK when required, and DISCONNECT. Retained replies are ignored. Sessions are short-lived, TLS certificates are verified,
and no permanent background task or external MQTT dependency is required.

Version 0.1.1 bounds outgoing drain operations, connection handshakes and disconnects as well as response reads.
HTTP responses are bounded to 2 MiB. Login starts without a previous Bearer token, and cloud reauthentication verifies an actual MQTT status read before committing new credentials.

## Home Assistant validation

The integration uses config entries, UI configuration, reconfiguration, reauthentication, a data-update coordinator, a climate entity, a temperature sensor, and redacted diagnostics.
Python compilation, protocol/client tests and adapter unit tests with API doubles can run without Home Assistant.
The climate entity uses current `native_*` temperature properties, retaining aliases only when the installed HA base class lacks the new API.
Loading into Home Assistant and end-to-end operation remain user-side validation steps.

Reference documentation consulted:

- https://developers.home-assistant.io/docs/core/entity/climate/
- https://developers.home-assistant.io/docs/config_entries_config_flow_handler/
- https://developers.home-assistant.io/docs/integration_fetching_data/
- https://www.elektrobock.cz/pt32-wifi-v14-02-navod/f1115
