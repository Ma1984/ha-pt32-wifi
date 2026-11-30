# Contributing

The most useful next contribution is a reproducible test with a physical PT32 WiFi: record its firmware, connection type,
displayed temperature, reported temperature and the result of a small target-temperature change.
Do not report synthetic fixtures as hardware validation.

Use English for code, comments and commit messages. Keep Python lines at or below 220 characters.
Keep the integration inside `custom_components/pt32_wifi` and avoid dependencies on repository-level tools at runtime.
Preserve the program and operating mode in setpoint writes, and preserve the current target byte with the temperature-change flag cleared in AUTO/MANU writes.
Keep the 10–30 °C bounds for explicit setpoints, serialize mode/temperature operations, and do not automatically repeat uncertain writes.

Run the commands in the development section of [README.md](README.md). The HA adapter tests use interface doubles;
behavioral changes also need testing in a real Home Assistant installation.
Keep [VALIDATION.md](VALIDATION.md) accurate about which checks and environments were actually used.

The icons are original project assets. To regenerate them, install Pillow in a development environment and run `python tools/create_brand_assets.py`.
Pillow is not an integration or test dependency; users install the generated PNG files with the integration.

For a release, update `manifest.json`, `const.py` and `CHANGELOG.md` consistently, and follow [PUBLISHING_CZ.md](PUBLISHING_CZ.md).
