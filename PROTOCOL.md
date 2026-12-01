# PT32 WiFi implementation notes

## Evidence and limits

Input: the user-supplied EOB PT-WIFI AppxBundle, identity version 1.1.165.0, application package `Pt32WifiMqtt.UWP_1.1.165.0_x86.appx`.
The executable DLL uses .NET Native and has no CLR IL metadata. Native reflection metadata and selected x86 routines were inspected without executing the application.

The protocol below is reconstructed from those routines. Complete operation has **not** been verified against a physical thermostat, the live manufacturer account API, or a running Home Assistant instance.
Two short received MQTT payloads were supplied for 0.3.2; the 0.3.3 log also contains a complete eight-byte status in a flagged frame.
The exact three received messages are regression fixtures. Test devices, HTTP responses and simulated control outcomes remain synthetic.
Passing tests establishes consistency of this implementation, not compatibility with every device or current server deployment.

The original app, its executable code, unrelated embedded credentials, and extracted resources are not redistributed in this package.

## Local transport

- TCP address comes from the integration's configuration.
- Default port: **4000** (`0xFA0` in native routines `0x029F2480` and `0x02AE6060`).
- Frame: two command bytes, a two-byte length/header field, then payload. The received `0x4000` flag is separate from the payload length; see below.
- Native frame composition: `0x028128E0`, `0x028129F0`, `0x02812A60`.
- Read status: `80 02 00 00`.
- Status response type has an eight-byte payload, represented by native type `0x00448D7C` and saver `0x02964C80`.
- Status write: command `00 02`, with a three-byte payload produced by native routine `0x02AC5570`.

Local messages with optional identification, chained messages, service authentication, and firmware maintenance remain outside this implementation.
The integration uses the unchained message format present in the app. A firmware that requires another format will need an adjustment after obtaining its response.

## Captured header flag and status in 0.3.3

The new device log supplies the exact Base64 message `gAJACBMAAAMAJgAg`:

```
80 02 40 08 13 00 00 03 00 26 00 20
```

The first two bytes are the expected `0x8002` response type. `40 08` is not a request ID or a 16,392-byte payload length.
The eight following bytes fit the PT32 status layout. Native routine `0x021DC050` reads `data[offset + 3]` at `0x021DC0B4–0x021DC0C6`,
adds four for the frame size, and advances to the next frame using that length at `0x021DC120–0x021DC126`. It does not add header byte 2 to this short-frame length.
Native routine `0x021DBEB0` removes the four-byte header before status dispatch. This independently supports the observed boundary without guessing an offset.

The implementation separates the observed `0x4000` bit from the length and stores it in `Frame.header_flags`.
Its device-side meaning is **not established**; the flag does not change the decoded operating mode and is not copied into outgoing controls.
Only this observed bit is removed. Remaining length bits, the 4096-byte bound, complete payload consumption and truncated-header checks remain enforced.
The implementation does not silently ignore all high bits just because the native short-frame routine ignores header byte 2.
Local TCP and MQTT use the same helper so a flagged TCP reply cannot trigger an oversized allocation or wait for 16,392 bytes.

Under the recovered status layout, payload `13 00 00 03 00 26 00 20` means 19 °C measured, 19 °C target, MANU, program 3, output off, OFF mode false and summer false.
Payload byte 7 also has bit 5 set; this bit is preserved in the raw payload and is not assigned an undocumented meaning.
The exact MQTT response now completes the first legacy-format read in regression tests, without a format probe. The user must still compare these values with the physical display.
Live temperature/mode writes have not been verified by this capture, which is a read response only.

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
| 7, bit 6 | Geofencing setback active (`IsGeofenceTempActivated`) |

The three-byte setpoint payload is `[selected_program, flags, target_times_two]`.
Flags preserve AUTO (bit 0) and a planned holiday (bit 3). Bit 4 activates geofencing and stays clear for ordinary temperature/AUTO/MANU commands.
The earlier temperature-change interpretation of bit 4 was wrong; see the native evidence below. Geolocation user-state bits 5/7 also stay clear.
The implementation requires a valid current status before constructing a write and refuses writes in OFF/summer mode or an active geolocation setback.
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
Legacy mode still has no request correlation. Other command families and chained/multi-read replies are not inferred from arbitrary incoming data.
Version 0.3.2 establishes the Base64 transport separately from this experimental framing variant, using received samples and the native PT32 app.
The 0.3.3 captured status proves that the four-byte header is sufficient for that received PT32 reply; it does not support switching this device to the TS11 format.
The MQTT TLS endpoint remains port 8883, since the user's report establishes that their broker connection reaches the payload-processing stage.

At the time of 0.3.1, the reported decoder error was the only live-failure evidence; its framing fixtures were synthetic. The later samples are documented below for 0.3.2.

## Independent AUTO/MANU control in 0.2.0

The native serializer `0x02AC5570` assembles the AUTO flag in bit 0 from the same status field updated by `0x02965B70` (`IsAutoModeSelected`).
It sets or clears bit 4 according to the message object's boolean at offset `0x08`. Version 0.3.5 identifies this as geofencing activation, correcting the earlier interpretation.
The message factory `0x029E82E0` passes that boolean through; existing callers include a false argument at `0x029F54B9`.
Ordinary temperature/mode commands both keep this bit clear; copying the other fields preserves their independent behavior.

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

## Geofencing correction in 0.3.5

Native reflection type `SendThermStatusMessageOpt`, type record at file offset `0x00E552C6`, has field handle `0x281C11` named `_shouldActivateGeofencing`.
Its constructor parameter record `0x2811CC` names the boolean `shouldActivateGeofencing`.
The optional serializer `0x02AC5490` copies this boolean to the ordinary message at offset `0x08` and calls the ordinary payload serializer `0x02AC5570`.
That serializer sets `0x10` at `0x02AC55F1–0x02AC55FA` when the boolean is true. Ordinary calls such as `0x029F70A3–0x029F70A5` pass false.
The geolocation enter/leave path at `0x029EE270` chooses the boolean according to the location transition and logs location-specific enter/leave outcomes.

The status saver reads payload byte 7, bit 6 at `0x02965021–0x02965047` and calls `0x02965900`, which updates `IsGeofenceTempActivated`.
The captured byte 7 value `0x20` is a different bit and is not interpreted as geofencing.

Versions through 0.3.4 mistakenly sent `0x10` with every temperature write and simulated devices repeated this mistaken assumption.
Version 0.3.5 removes the bit, corrects the device simulators and adds independent expected control vectors for AUTO/MANU with and without a planned holiday.
For example, the captured MANU/program-3 status followed by a request for 21 °C now produces raw frame `00 02 00 03 03 00 2A`.
The previous command would have used flags `10`, requesting geofencing activation as well as supplying the target byte.
Existing geolocation setback blocks controls before the write; it remains readable and is exposed as `geofencing_active`.
Readback with unexpected active geofencing is unconfirmed even if target and operating mode match. No automatic corrective write or location cancellation is performed.

The manufacturer's manual describes geolocation selecting a setback temperature and returning to the previous AUTO/MANU behavior when Home is restored:
https://www.elektrobock.cz/pt32-wifi-v14-02-navod/f1115, pages 14–15.
This explains a plausible mechanism for the reported globe/control behavior. No capture of the exact icon transition was supplied;
disabling the integration sends no command that explicitly clears geofencing, so the precise timing of the icon disappearing is not established.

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

- Since 0.3.2, encode outgoing frames as standard Base64 ASCII and strictly decode incoming Base64 before parsing. The raw local TCP path is separate.
- Native type `0x004E971C` is the reflected `PhPtProtocolMessageDataGetterService`; its sealed relative slots resolve to `0x02AE2DF0` and `0x02AE2EA0`.
  The former calls the raw frame serializer, then the Base64/string-to-bytes path for cloud connection type 2 and PT32 device type 0 (among other listed types).
  The raw request serializer writes two type bytes, two big-endian length bytes and the payload. Status read therefore becomes the ASCII bytes `gAIAAA==`.
  Received flagged replies require the separate header handling documented above.
- This establishes the outgoing Base64 layer in the supplied PT32 app, independently of the related TS11 project's raw MQTT implementation.
- Manufacturer broker: `mqtt.elbock.cz`, TLS port **8883**, found in `0x029A8060`.
- Device username: `PTWIFI_<serial padded to at least six decimal digits>`; formatter `0x029A9130`.
- Device password comes from the authenticated device record.
- The implementation currently uses the record's nonempty `MqttPass` field. The app also reflects a `MqttPassword` getter; complete credential derivation remains unverified.
- The observed base-model field at offset `0x58` is copied by `0x029F2200` and returned directly by `0x02992F10` / thunk `0x02E33B2C`.
  This alone does not establish every derived-model getter, server response, or legacy-device fallback.
- Publish Base64-encoded binary frames to `PTWIFI/I/<serial padded to at least six decimal digits>`.
- Subscribe to `PTWIFI/O/<serial padded to at least six decimal digits>`.
- Topic formatter: `0x021DCAC0`; direction selection: native send `0x021DC720` and subscription setup `0x029A8060`.
- The integration generates a separate random MQTT client ID; it does not reuse the official app's session ID.

The small MQTT transport implements only the subset it needs: MQTT 3.1.1 CONNECT, checked CONNACK, SUBSCRIBE with checked SUBACK, outgoing QoS 0 PUBLISH,
incoming QoS 0/1 PUBLISH with PUBACK when required, and DISCONNECT. Retained replies are ignored. Sessions are short-lived, TLS certificates are verified,
and no permanent background task or external MQTT dependency is required.

Version 0.1.1 bounds outgoing drain operations, connection handshakes and disconnects as well as response reads.
HTTP responses are bounded to 2 MiB. Login starts without a previous Bearer token, and cloud reauthentication verifies an actual MQTT status read before committing new credentials.

## Home Assistant validation

Version 0.3.6 adds a heating-demand binary sensor that exposes the existing `ThermostatState.heating` flag, decoded from status payload byte 6, bit 6.
The entity shares the existing coordinator, status polls and availability, and introduces no protocol messages. It reports relay demand, not a burner/flame measurement.
The climate mode mapping remains Heat/MANU and Auto/AUTO, with the same stable climate and temperature-sensor identities.

Version 0.3.4 fixes a separate integration-lifecycle bug: the setup flow constructed `CloudTransport` with three arguments, but entry startup passed a fourth, obsolete HTTP-session argument.
The resulting `TypeError` occurred after the entry was saved and before the coordinator's first refresh or entity creation. Both paths now use the same three-argument constructor.
The user's traceback confirms this failure; it is independent of MQTT decoding. Five new setup tests cover the actual constructor and entity platform setup with simulated I/O and HA interfaces.

The integration uses config entries, UI configuration, reconfiguration, reauthentication, a data-update coordinator, a climate entity, a temperature sensor, and redacted diagnostics.
Python compilation, protocol/client tests and adapter unit tests with API doubles can run without Home Assistant.
The climate entity uses current `native_*` temperature properties, retaining aliases only when the installed HA base class lacks the new API.
Loading into Home Assistant and end-to-end operation remain user-side validation steps.

Reference documentation consulted:

- https://developers.home-assistant.io/docs/core/entity/climate/
- https://developers.home-assistant.io/docs/config_entries_config_flow_handler/
- https://developers.home-assistant.io/docs/integration_fetching_data/
- https://www.elektrobock.cz/pt32-wifi-v14-02-navod/f1115

## Captured replies supplied for 0.3.2

The user supplied these two MQTT PUBLISH payloads, both QoS 0 and not retained:

| Wire ASCII | Strict Base64 decoding |
| --- | --- |
| `N91AAgAg` | `37 dd 40 02 00 20` |
| `N+lAAn//` | `37 e9 40 02 7f ff` |

These are actual received transport samples, not synthetic status fixtures. The 0.3.3 flag correction makes each a complete four-byte-header frame:
types `0x37DD` and `0x37E9`, header flag `0x4000`, length 2, payloads `00 20` and `7F FF`.
Their command/data semantics are unknown. The earlier suggestion that `40 02` could be an embedded error type was unproven and does not fit the newly established boundary.
Neither has the expected status type or eight data bytes, so neither can satisfy a temperature read or confirm a control write.
Regression tests retain strict single-layer decoding and count these as unrelated messages rather than invalid framing.
The subsequent complete captured status is documented in the 0.3.3 section above; simulated control outcomes are still synthetic.
