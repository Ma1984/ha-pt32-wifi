# Validation

## Version 0.4.1

Date: 2026-12-24. Only the version number, workflow and documentation changed; the 0.4.0 results below still apply.

## Version 0.4.0

Date: 2026-12-24.

- 122 unit tests passed on Python 3.13.
- The integration was loaded in the Home Assistant 2026.10.4 test harness with a simulated local thermostat. The options form, periodic polling, on-demand mode, a temperature write and `homeassistant.update_entity` were exercised.
  In on-demand mode no connection was opened as time advanced, and every opened session was closed.
- Not verified on a physical thermostat, including whether less frequent cloud communication makes the thermostat accept local control (issue 1).

## Version 0.3.6

Date: 2026-12-01.
Python: 3.12.14.
Input AppxBundle SHA-256: `2cee8c18c193beef7cfd61c655217288b96f31738640ca4436634821b3632b70`.

- 113 unique tests passed using Python unittest, including three heating-demand tests, eight dedicated geofencing tests, five entry-setup tests and eight captured-status/boundary tests.
- Local tests exchange real TCP bytes with a simulated thermostat, including fragmented responses, serialized reads, setpoint confirmation, and refused writes.
- MQTT tests exchange real MQTT 3.1.1 packets with a simulated broker, including subscription confirmation, ignored retained data, and QoS 1 acknowledgement.
- HTTP tests verify application request fields, Bearer authorization, device-secret retrieval, and authentication failures against a local simulated service.
- Regression cases include 10–30 °C write limits, rejection before connection, independent reported temperatures, stalled outgoing writes, status/write-echo separation,
  expired-token removal, malformed API fields, response-size bounds, sensor-error status bytes, floating-point setpoint confirmation,
  QoS acknowledgements before SUBACK and invalid clean-session CONNACK flags.
- HA adapter tests use small interface doubles to exercise credential replacement, address identity, duplicate handling, climate service validation, old/new temperature properties,
  and coordinator authentication recovery. They do not boot HA or verify its complete API, schema validators, entity registration or frontend behavior.
- AUTO/MANU tests exercise distinct payload flags, exact preservation of the target byte and program, planned holidays, idempotent selection, inactive-state guards,
  rejected/lost acknowledgements, fresh state under concurrent controls, AUTO schedule changes, and unexpected mode/temperature changes during readback.
- New MQTT control tests exchange CONNECT/SUBSCRIBE/PUBLISH packets with a loopback simulated broker across full read/write/read operations for both controls.
- HA adapter tests confirm AUTO/HEAT mapping, independent temperature and mode methods, rejection of combined changes, stale UI state handling and failed-mode refresh.
- Python compilation and JSON parsing passed.
- Archive contents were checked for CRC errors and unwanted compiled files.
- Framing regression tests cover exact six-byte headers, truncation, concatenation, malformed/unrelated packets followed by valid status, retained data,
  wrong request IDs, sensor validation, read-only fallback, no write retries, format caching across connections, and credential-free failure summaries.
- A local HTTP regression test verifies that a 500-response body containing fake credentials is not written to warning logs.
- Base64 tests include the exact two supplied incoming payloads, the outgoing native-app status-query bytes, strict single-layer decoding, invalid text, wire/decoded lengths,
  and the rejection of short captured messages as temperature status. A simulated TCP MQTT broker also exercises full temperature/AUTO/MANU operations using Base64 wire data.
- The exact received status `gAJACBMAAAMAJgAg` is tested at the Base64, header, status and MQTT exchange levels. The first legacy read succeeds without a format fallback.
- Header tests separate the observed `0x4000` flag, retain length bounds and truncation checks, and reject unsupported high bits. A real loopback TCP stream delivers the capture in fragments.
- The earlier short captures now parse as complete, unrelated flagged frames; they still cannot become a status or a successful write acknowledgement.
- A simulated MQTT broker returns flagged Base64 replies throughout read/write/read controls, including refused writes and independent temperature/AUTO/MANU selection.
- Entry-setup tests execute the integration's actual `__init__.py`, real cloud/local transport constructors, client and coordinator update, followed by all three entity platform setup functions.
  HTTP account discovery, socket I/O and HA interfaces are simulated; the real Home Assistant coordinator lifecycle is not booted.
- The cloud setup regression feeds the captured flagged MQTT status, verifies the two temperature readings, relay-off state, unchanged prior identities and saved entry lifecycle registration.
  Additional cases cover local setup, rejected authentication, retryable account failure and missing-device handling before platform forwarding.
- A separate sensitivity check temporarily restored the obsolete argument in an in-memory copy of the setup function; the new cloud setup test then reproduced the exact reported `TypeError`.
- Geofencing tests cover the native status bit, exact normal control vectors for both operating modes and holiday flags, refusal during active setback,
  a complete flagged Base64 MQTT setpoint exchange, no control writes while setback is active, unexpected geofencing during readback, and the entity attribute.
- Simulated devices no longer treat payload bit 4 as an explicit temperature-change request. They model it as geofencing activation and take the target from its own payload byte.
  Earlier test results did not establish the old flag interpretation and have been corrected accordingly.
- Heating-demand checks vary relay state independently of AUTO/MANU and target temperature, update the existing coordinator data without additional communication,
  and verify that a failed poll makes the sensor unavailable without inventing a relay-off state. Coordinator availability is tested with a small HA interface double.

The update series starts from the uploaded public-repository snapshot labeled 0.3.0. That snapshot differs from the previously prepared package:
it contains added HTTP/MQTT diagnostic logging and the climate/temperature platforms. This update preserves that scope and restores missing repository workflow files.
The experimental six-byte framing layout was checked against the supplied EOB WiFi source archive. That project filters other device types; this layout is not proven for PT32.
The user supplied a complete flagged eight-byte status in the new log. Before 0.3.3, the integration rejected it by interpreting `0x4008` as an oversized length.
The native short-frame splitter at `0x021DC050` independently establishes the four-byte header and the length byte for these replies; full flag semantics remain unknown.
After restoring Wi-Fi, the user reported successful cloud configuration followed by a startup failure. The supplied traceback identifies the extra `CloudTransport` constructor argument in `__init__.py`.
Version 0.3.4 removes that argument. The user subsequently confirmed entity loading and cloud temperature readings.
The next user report describes a globe icon and disabled temperature controls in the original app during use of HA, followed by the requested temperature becoming visible.
Native metadata and serializer analysis identify the integration's erroneous geofencing activation bit. This is corrected in 0.3.5; its live behavior needs user verification.

No physical thermostat, live manufacturer account, live manufacturer MQTT broker, or running Home Assistant installation was available in the development environment.
No live credentials were supplied or used. Three exact received Base64 messages are fixtures, including one complete status. Other statuses and control outcomes are reconstructed examples.
Decoding that status yields 19 °C measured and target, MANU, program 3, geofencing inactive and output off. The exact icon transition was not captured.
The integration's periodic status reads and unload path send no geolocation-cancellation write, so the timing of the globe disappearing is not attributed to an invented disconnect command.
This release must be tested on the user's firmware and Home Assistant version before compatibility can be established.

## HACS packaging

The package adds public repository metadata, an MIT license, original local brand assets, workflows and publishing instructions.
Offline repository and archive checks can run without GitHub. Remote HACS Action and Hassfest results are not available until the repository is published and those jobs execute.
No GitHub repository, release or HACS default-catalog submission was created while preparing this package.

Local publication checks passed for the manifest/HACS metadata, public repository URLs, maintainer, version consistency, MIT license,
brand image dimensions, YAML syntax, translation key parity and the absence of private conversation/workspace references in distributable content.
The manual-install archive was built and checked for valid CRCs, correct paths and included runtime/brand files.
The configured Python 3.13 and 3.14 CI runs were not executed locally; the completed local unit tests used Python 3.12.14.
