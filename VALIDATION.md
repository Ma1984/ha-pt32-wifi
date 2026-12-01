# Validation — HACS repository version 0.3.2

Date: 2026-12-01.
Python: 3.12.14.
Input AppxBundle SHA-256: `2cee8c18c193beef7cfd61c655217288b96f31738640ca4436634821b3632b70`.

- 87 unique tests passed using Python unittest: 48 protocol/client/MQTT-control tests, 13 framing/negotiation tests, 7 Base64 tests and 19 HA adapter unit tests.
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

Version 0.3.2 starts from the uploaded public-repository snapshot labeled 0.3.0. That snapshot differs from the previously prepared package:
it contains added HTTP/MQTT diagnostic logging and the climate/temperature platforms. This update preserves that scope and restores missing repository workflow files.
The experimental six-byte framing layout was checked against the supplied EOB WiFi source archive. That project filters other device types; no successful PT32 status capture was available.
The user reported a live `Incomplete or oversized PT32 payload` failure; two short Base64 MQTT payloads were subsequently supplied, but no successful temperature response was available.

No physical thermostat, live manufacturer account, live manufacturer MQTT broker, or running Home Assistant installation was available in the development environment.
No live credentials were supplied or used. Two received Base64 messages were supplied in the user's log; successful temperature-status fixtures remain reconstructed examples.
This release must be tested on the user's firmware and Home Assistant version before compatibility can be established.

## HACS packaging

The package adds public repository metadata, an MIT license, original local brand assets, workflows and publishing instructions.
Offline repository and archive checks can run without GitHub. Remote HACS Action and Hassfest results are not available until the repository is published and those jobs execute.
No GitHub repository, release or HACS default-catalog submission was created while preparing this package.

Local publication checks passed for the manifest/HACS metadata, public repository URLs, maintainer, version consistency, MIT license,
brand image dimensions, YAML syntax, translation key parity and the absence of private conversation/workspace references in distributable content.
The manual-install archive was built and checked for valid CRCs, correct paths and included runtime/brand files.
The configured Python 3.13 and 3.14 CI runs were not executed locally; the completed local unit tests used Python 3.12.14.
