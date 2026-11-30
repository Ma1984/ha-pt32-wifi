"""Check local publication metadata without claiming remote HACS validation."""

import ast
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "Ma1984/ha-pt32-wifi"
COMPONENT = ROOT / "custom_components/pt32_wifi"
IGNORED_PARTS = {".git", ".venv", "venv", "__pycache__", "dist", "build", ".pytest_cache", ".ruff_cache"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def assignments(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {target.id: ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
            for target in node.targets if isinstance(target, ast.Name)}


def png_size(path):
    header = path.read_bytes()[:24]
    require(len(header) == 24 and header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR", f"Invalid PNG: {path.name}")
    return struct.unpack(">II", header[16:24])


def validate():
    folders = sorted(path.name for path in (ROOT / "custom_components").iterdir() if path.is_dir() and path.name != "__pycache__")
    require(folders == ["pt32_wifi"], "HACS requires exactly one integration directory")
    manifest = read_json(COMPONENT / "manifest.json")
    hacs = read_json(ROOT / "hacs.json")
    for key in ("domain", "name", "documentation", "issue_tracker", "codeowners", "version"):
        require(bool(manifest.get(key)), f"Missing manifest field: {key}")
    require(manifest["domain"] == "pt32_wifi", "The integration domain must remain stable")
    require(manifest["config_flow"] is True, "The integration must offer UI configuration")
    require(manifest["codeowners"] == ["@Ma1984"], "Unexpected GitHub maintainer")
    require(manifest["documentation"] == f"https://github.com/{REPOSITORY}", "Documentation must point to this public repository")
    require(manifest["issue_tracker"] == f"https://github.com/{REPOSITORY}/issues", "Issue tracker must point to this public repository")
    require(list(manifest) == ["domain", "name", *sorted(key for key in manifest if key not in ("domain", "name"))], "Sort manifest fields after domain and name")
    require(re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"]) is not None, "Expected a three-part release version")
    constants = assignments(COMPONENT / "const.py")
    require(constants["VERSION"] == manifest["version"], "Manifest and diagnostics versions differ")
    require(f"## {manifest['version']} " in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), "The current version needs a changelog entry")
    require(hacs.get("name") == manifest["name"], "HACS and integration display names differ")
    require(hacs.get("homeassistant") == "2026.3.0", "This HACS package targets HA 2026.3.0 or newer")
    require(not hacs.get("content_in_root") and not hacs.get("zip_release"), "This repository installs from custom_components, without a release ZIP dependency")
    require(png_size(COMPONENT / "brand/icon.png") == (256, 256), "The standard icon must be 256x256")
    require(png_size(COMPONENT / "brand/icon@2x.png") == (512, 512), "The high-resolution icon must be 512x512")
    for name in ("README.md", "README_CZ.md", "PUBLISHING_CZ.md", "CONTRIBUTING.md", "CHANGELOG.md", ".github/workflows/validate.yml", ".github/CODEOWNERS"):
        require((ROOT / name).is_file(), f"Missing publication file: {name}")
    require("MIT License" in (ROOT / "LICENSE").read_text(encoding="utf-8"), "An MIT license must be included")
    require((ROOT / ".github/CODEOWNERS").read_text(encoding="utf-8").strip() == "* @Ma1984", "CODEOWNERS and manifest disagree")
    private_markers = ("chatgpt.com", "sandbox:", "libfile_", "account_id=", "oai-library://", "/workspace/scratch/")
    text_extensions = {".py", ".json", ".md", ".yml", ".yaml", ".txt"}
    for path in ROOT.rglob("*"):
        relative = path.relative_to(ROOT)
        if not path.is_file() or any(part in IGNORED_PARTS for part in relative.parts) or path.resolve() == Path(__file__).resolve():
            continue
        if path.suffix in text_extensions:
            text = path.read_text(encoding="utf-8")
            require(not any(marker in text for marker in private_markers), f"Private workspace or conversation reference: {relative}")
        if path.suffix == ".py":
            ast.parse(text, filename=str(relative))
            require(all(len(line) <= 220 for line in text.splitlines()), f"Python line exceeds 220 characters: {relative}")
        if path.suffix == ".json":
            read_json(path)
    print(f"Local repository checks passed for {REPOSITORY} {manifest['version']}.")
    print("GitHub HACS Action, Hassfest and hardware/cloud compatibility still need their own verification.")


if __name__ == "__main__":
    try:
        validate()
    except (OSError, ValueError, KeyError, SyntaxError) as error:
        print(f"Repository validation failed: {error}", file=sys.stderr)
        raise SystemExit(1) from None
