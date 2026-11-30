# Validation — HACS repository version 0.2.0

Date: 2026-11-30.
Python: 3.12.14.
Input AppxBundle SHA-256: `2cee8c18c193beef7cfd61c655217288b96f31738640ca4436634821b3632b70`.

- 64 tests passed using Python unittest: 45 protocol/client/MQTT-control tests and 19 HA adapter unit tests.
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

No physical thermostat, live manufacturer account, live manufacturer MQTT broker, or running Home Assistant installation was available.
No live credentials were supplied or used. Protocol fixtures are reconstructed examples, not recorded device traffic.
This release must be tested on the user's firmware and Home Assistant version before compatibility can be established.

## HACS packaging

The package adds public repository metadata, an MIT license, original local brand assets, workflows and publishing instructions.
Offline repository and archive checks can run without GitHub. Remote HACS Action and Hassfest results are not available until the repository is published and those jobs execute.
No GitHub repository, release or HACS default-catalog submission was created while preparing this package.

Local publication checks passed for the manifest/HACS metadata, public repository URLs, maintainer, version consistency, MIT license,
brand image dimensions, YAML syntax, translation key parity and the absence of private conversation/workspace references in distributable content.
The manual-install archive was built and checked for valid CRCs, correct paths and included runtime/brand files.
The configured Python 3.13 and 3.14 CI runs were not executed locally; the completed local unit tests used Python 3.12.14.
