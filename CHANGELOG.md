# Changelog

## 0.3.1 — 2026-12-01

- Build on the uploaded public-repository snapshot, retaining its HTTP and bounded raw/Base64 MQTT diagnostics.
- Skip malformed and unrelated MQTT payloads while awaiting a valid response, instead of aborting at the first decoder error.
- Add six-byte identified framing alongside four-byte legacy framing. Negotiate using status reads only and correlate identified replies by request ID.
- Reuse a confirmed framing choice across the cloud transport's connections. Keep local TCP framing unchanged.
- Never probe another framing or automatically repeat a temperature/mode write after a timeout.
- Report MQTT message counts, unmatched types and payload lengths in connection errors and diagnostics; log setup failures without credentials or raw payloads.
- Stop logging HTTP error-response bodies, which may contain private server diagnostics.
- Add framing, recovery, timeout, correlation, format-cache and error-log redaction regression tests.
- Restore repository validation workflow files and add instructions for uploading the full source tree through GitHub's website.
- Six-byte framing is a compatibility implementation informed by the supplied EOB WiFi project; its acceptance by this PT32 firmware still needs a device test.

## 0.2.0 — 2026-11-30

- Add independent AUTO/MANU selection through the climate entity: AUTO maps to HA `auto`, MANU to HA `heat`.
- Mode commands retain the program and current target byte, with the explicit temperature-change flag cleared.
- Temperature changes preserve the freshly read device mode; a combined request for a different mode and target is rejected before any write.
- Verify the resulting mode, program and MANU setpoint after a change, without automatic retries.
- Allow AUTO to report the target selected by its schedule, without sending a separate temperature command.
- Add TCP/MQTT tests for independent controls, concurrent operations, fresh state, rejected/lost acknowledgements and HA mode mapping.
- Retain 10–30 °C explicit setpoint limits. OFF/summer activation and live hardware/cloud verification remain outside this release.

## 0.1.2 — 2026-11-30

- Prepare a standalone public repository for installation as a HACS custom integration.
- Add HACS metadata, public documentation and issue links, a maintainer and an MIT license.
- Include original integration icons and English/Czech installation and publishing instructions.
- Add GitHub workflows for tests, HACS validation and Hassfest, with dependency-update configuration.
- Add offline repository validation and a reproducible manual-install archive builder.
- Retain the 0.1.1 protocol implementation and 10–30 °C write limits; hardware and live cloud compatibility remain unverified.
- Set this HACS package's minimum Home Assistant version to 2026.3.0 for bundled integration images.

## 0.1.1 — 2026-11-30

- Restrict target-temperature writes to 10–30 °C in 0.5 °C increments before opening a connection.
- Bound outgoing operations, MQTT handshakes and disconnects with timeouts.
- Distinguish eight-byte status data from short write acknowledgements.
- Clear old API tokens before login and verify MQTT reads during reauthentication.
- Update local connection identity when changing its address and reject duplicates.
- Improve malformed-data handling, sensor-error readings, temperature roundoff and HA temperature-property compatibility.

## 0.1.0 — 2026-11-30

- Initial experimental local TCP and cloud API/MQTT implementation.
- Add a climate entity, temperature sensor, UI configuration, polling and diagnostics.
