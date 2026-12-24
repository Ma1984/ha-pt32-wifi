# Changelog

## 0.4.1 — 2026-12-24

- Run the HACS check without ignored items, as the default HACS catalog requires. The integration's behavior is unchanged from 0.4.0.
- Document how to submit the repository to the default HACS catalog.

## 0.4.0 — 2026-12-24

- Add an optional on-demand mode, disabled by default, under integration options. Home Assistant then connects only at startup, for a temperature or mode change, or when `homeassistant.update_entity` is called, and disconnects afterwards.
- Keep the last values read between on-demand connections; the polling interval is ignored while the option is enabled.
- Document that the integration already closes local and cloud sessions after every operation, and that it cannot close the thermostat's own cloud connection.
- Restore the missing GitHub Actions workflow (unit tests, Hassfest, HACS), `CODEOWNERS` and `.gitignore`.
- Merge the Czech and English guides into one README and one publishing guide. The integration is distributed as a HACS custom repository.

## 0.3.7 — 2026-12-10

- Add an optional Heat-only setting, disabled by default, under integration options.
- When enabled, advertise only Heat for active heating, normalize delivered Auto requests to MANU and select MANU before temperature changes.
- Restore MANU on refresh if normal heating is found in AUTO; preserve reported OFF, summer and geolocation-setback states.
- Keep the existing transport, binary protocol and entity identities. Reload HomeKit bridges after changing the option so they refresh the supported modes.
- Add regression coverage for option persistence, control ordering, failed mode confirmation, authentication recovery and inactive-state guards.

## 0.3.6 — 2026-12-01

- Add a heating-demand binary sensor, named "Požadavek na topení" in Czech and "Heating demand" in English.
- Report the existing PT32 heating-output bit, independently of target temperature or AUTO/MANU mode. It is a relay demand, not proof of actual boiler combustion.
- Share the existing coordinator and polling interval; no additional connection, poll or control command is introduced.
- Inherit coordinator availability so a communication failure becomes unavailable instead of being shown as output off.
- Keep Heat/Auto names, climate behavior and existing entity identities unchanged, as requested.
- Extend cloud/local setup tests to all three entities and add relay-bit, shared-update and communication-failure sensor checks.

## 0.3.5 — 2026-12-01

- Fix unintended geolocation setback activation during ordinary temperature writes. Earlier versions incorrectly treated payload flag `0x10` as a temperature-change flag.
- Native reflection names the corresponding constructor parameter `shouldActivateGeofencing` and field `_shouldActivateGeofencing`; keep this bit clear for temperature and AUTO/MANU controls.
- Decode active geofencing from status byte 7, bit 6, and expose `geofencing_active` in existing entity attributes and diagnostics.
- Refuse control writes during an existing geolocation setback; use Home in EOB PT-WIFI first. Unexpected geofencing during readback cannot confirm a write.
- Correct simulated thermostats and golden control vectors that previously repeated the mistaken flag interpretation; add dedicated geofencing, no-write and readback tests.
- Preserve temperature/program/mode independence by copying the fields that should stay unchanged, with the same 10–30 °C limits and no automatic write retries.

## 0.3.4 — 2026-12-01

- Fix cloud entry startup after successful configuration: `async_setup_entry` passed an obsolete fourth argument to `CloudTransport`, causing a `TypeError` before the first coordinator refresh.
- Use the same three-argument constructor as the successful configuration flow. Account HTTP requests continue to use Home Assistant's shared client session.
- Add setup-path regression tests using the real transport constructor, client, coordinator update and climate/sensor platform setup, with simulated I/O and HA interfaces.
- Test cloud setup with the captured flagged status, local setup, authentication failure, retryable account failure and a missing device; failed setups never forward entity platforms.
- Preserve the 0.3.3 protocol fix, saved entry data, independent temperature/AUTO/MANU controls and 10–30 °C write limits.

## 0.3.3 — 2026-12-01

- Fix rejection of the actual captured status `gAJACBMAAAMAJgAg`: header field `40 08` contains the observed `0x4000` flag and an eight-byte length, not 16,392 payload bytes.
- Cross-check the short-response boundary in native routine `0x021DC050`, which sizes frames from byte 3 and does not add header byte 2 to the length.
- Preserve the observed flag separately; reject oversized/truncated data and unsupported high bits. Use the same length handling for MQTT and local TCP replies.
- Regress the exact captured status through the cloud read path without format fallback: measured 19 °C, target 19 °C, MANU, program 3, output off under the recovered status layout.
- Correct the interpretation of the earlier short captures: complete flagged frames with unrelated types and two-byte payloads, not malformed temperature statuses.
- Add captured-byte, fragmented local TCP and flagged Base64 MQTT control tests. Physical display agreement and live writes still require device verification.
- Keep outgoing requests, independent temperature/AUTO/MANU commands, 10–30 °C write limits and the no-write-retry policy unchanged.

## 0.3.2 — 2026-12-01

- Encode outgoing PT32 cloud frames as Base64 text and decode incoming cloud payloads before frame parsing. Version 0.3.1 only displayed Base64 diagnostically.
- Confirm the outgoing Base64 path in the supplied PT32 application's native message getter, rather than infer it from the related TS11 project.
- Keep local TCP binary and preserve independent temperature/AUTO/MANU controls, write confirmation and 10–30 °C limits.
- Regress the exact supplied payloads `N91AAgAg` and `N+lAAn//`; these decode to short non-status messages and must never become temperature readings.
- Add loopback MQTT control tests with actual Base64 wire payloads, strict single-layer decoding and separate wire/decoded payload lengths in diagnostics.
- Retain bounded malformed-message handling and the experimental identified-framing probe from 0.3.1; the captured six-byte messages do not prove that framing variant.
- No successful device status payload was supplied; complete firmware compatibility remains unverified.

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
- Mode commands retain the program and current target byte, with bit 4 cleared; its original temperature-change interpretation was corrected in 0.3.5.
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
