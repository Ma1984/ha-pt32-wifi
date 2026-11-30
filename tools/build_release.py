"""Build a manual-install ZIP; HACS itself installs from repository sources."""

import argparse
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
INTEGRATION = ROOT / "custom_components/pt32_wifi"
RUNTIME_SUFFIXES = {".py", ".json", ".png"}


def build(output: Path) -> int:
    """Include only the integration directory, excluding bytecode and captures."""
    manifest = json.loads((INTEGRATION / "manifest.json").read_text(encoding="utf-8"))
    paths = sorted(path for path in INTEGRATION.rglob("*") if path.is_file() and "__pycache__" not in path.parts and path.suffix in RUNTIME_SUFFIXES)
    for path in paths:
        if path.is_symlink():
            raise ValueError("Runtime files must not be symbolic links")
    output = output.resolve()
    if output.is_relative_to(INTEGRATION.resolve()):
        raise ValueError("The output must be outside the integration directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, Path(INTEGRATION.name) / path.relative_to(INTEGRATION))
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None or len(archive.namelist()) != len(paths):
            raise ValueError("Install archive verification failed")
        if json.loads(archive.read("pt32_wifi/manifest.json"))["version"] != manifest["version"]:
            raise ValueError("Install archive version mismatch")
    print(f"Built {output.name}: version {manifest['version']}, {len(paths)} files, {output.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist/pt32_wifi.zip")
    arguments = parser.parse_args()
    raise SystemExit(build(arguments.output))
