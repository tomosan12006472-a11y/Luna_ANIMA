"""Check selected ANIMA/SAA twin-repo files for one-sided drift.

Run from either directory:

    python tools/twin_sync_check.py --update
    python tools/twin_sync_check.py

Exit codes: 0 = all monitored files match the baseline pair, 1 = drift/warning,
2 = tool/configuration error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
SIBLING_REPO = Path(r"D:\AI\SAA_claude")
MANIFEST_PATH = Path(__file__).with_name("twin_sync_manifest.json")

MONITORED_PATHS = [
    "app/auth.py",
    "app/responses.py",
    "app/history_search.py",
    "app/prompt_converter.py",
    "app/_shared_utils.py",
    "app/output_organizer.py",
    "app/positive_prompt_favorites_store.py",
    "app/character_names.py",
    "app/dynamic_prompt.py",
    "app/model_info_cache.py",
    "app/positive_prompt_templates_store.py",
    "app/public_save_finish.py",
    "app/schemas/auth.py",
    "app/schemas/catalog.py",
    "app/schemas/settings.py",
    "app/face_detailer.py",
    "tools/payload_regression_check.py",
    "scripts/verify.ps1",
    "scripts/audit_frontend_move.mjs",
    "scripts/smoke_check.py",
    "docs/verification-runbook.md",
]


def _utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _repo_path(root: Path, relative_path: str) -> Path:
    rel = Path(relative_path)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"unsafe relative path: {relative_path}")
    return root.joinpath(*relative_path.split("/"))


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _hash_pair(relative_path: str) -> dict[str, str | None]:
    return {
        "anima": _sha256_file(_repo_path(REPO_ROOT, relative_path)),
        "saa": _sha256_file(_repo_path(SIBLING_REPO, relative_path)),
    }


def _short_hash(value: str | None) -> str:
    return value[:12] if value else "missing"


def _load_manifest() -> dict[str, Any]:
    if not MANIFEST_PATH.is_file():
        raise FileNotFoundError(f"manifest not found: {MANIFEST_PATH}")
    with MANIFEST_PATH.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise ValueError("manifest schema_version must be 1")
    files = data.get("files")
    if not isinstance(files, list):
        raise ValueError("manifest files must be a list")
    return data


def _manifest_entries(data: dict[str, Any]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for raw in data.get("files", []):
        if not isinstance(raw, dict):
            raise ValueError("manifest file entry must be an object")
        relative_path = raw.get("path")
        hashes = raw.get("sha256")
        if not isinstance(relative_path, str) or not isinstance(hashes, dict):
            raise ValueError("manifest file entry must contain path and sha256")
        if not isinstance(hashes.get("anima"), str) or not isinstance(hashes.get("saa"), str):
            raise ValueError(f"manifest entry has invalid hashes: {relative_path}")
        _repo_path(REPO_ROOT, relative_path)
        entries.append({"path": relative_path, "sha256": hashes})
    return entries


def update_manifest() -> int:
    missing: list[str] = []
    files: list[dict[str, Any]] = []
    for relative_path in MONITORED_PATHS:
        hashes = _hash_pair(relative_path)
        if not hashes["anima"] or not hashes["saa"]:
            missing_sides = [side for side, value in hashes.items() if not value]
            print(f"[MISSING] {relative_path} missing={','.join(missing_sides)}")
            missing.append(relative_path)
            continue
        files.append({"path": relative_path, "sha256": hashes})
        print(f"[BASELINE] {relative_path} anima={_short_hash(hashes['anima'])} saa={_short_hash(hashes['saa'])}")
    if missing:
        print(f"\nNG: {len(missing)} file(s) missing. Manifest was not updated.")
        return 1

    manifest = {
        "schema_version": 1,
        "sibling_repo": str(SIBLING_REPO),
        "files": files,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nOK: wrote {MANIFEST_PATH} ({len(files)} file(s)).")
    return 0


def check_manifest() -> int:
    data = _load_manifest()
    entries = _manifest_entries(data)
    counts = {"SYNCED": 0, "DRIFT": 0, "BOTH-CHANGED": 0, "MISSING": 0}
    for entry in entries:
        relative_path = entry["path"]
        baseline = entry["sha256"]
        current = _hash_pair(relative_path)
        if not current["anima"] or not current["saa"]:
            missing_sides = [side for side, value in current.items() if not value]
            counts["MISSING"] += 1
            print(f"[MISSING] {relative_path} missing={','.join(missing_sides)}")
            continue

        anima_changed = current["anima"] != baseline["anima"]
        saa_changed = current["saa"] != baseline["saa"]
        if not anima_changed and not saa_changed:
            counts["SYNCED"] += 1
            print(f"[SYNCED] {relative_path} anima={_short_hash(current['anima'])} saa={_short_hash(current['saa'])}")
        elif anima_changed and saa_changed:
            counts["BOTH-CHANGED"] += 1
            print(
                f"[BOTH-CHANGED] {relative_path} "
                f"anima={_short_hash(baseline['anima'])}->{_short_hash(current['anima'])} "
                f"saa={_short_hash(baseline['saa'])}->{_short_hash(current['saa'])}"
            )
        else:
            counts["DRIFT"] += 1
            side = "anima" if anima_changed else "saa"
            print(
                f"[DRIFT] {relative_path} changed={side} "
                f"anima={_short_hash(baseline['anima'])}->{_short_hash(current['anima'])} "
                f"saa={_short_hash(baseline['saa'])}->{_short_hash(current['saa'])}"
            )

    total = sum(counts.values())
    print(
        "\nsummary: "
        f"total={total} synced={counts['SYNCED']} drift={counts['DRIFT']} "
        f"both_changed={counts['BOTH-CHANGED']} missing={counts['MISSING']}"
    )
    if counts["DRIFT"] or counts["BOTH-CHANGED"] or counts["MISSING"]:
        return 1
    return 0


def main() -> int:
    _utf8_console()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update", action="store_true", help="regenerate baseline hashes")
    args = parser.parse_args()
    try:
        return update_manifest() if args.update else check_manifest()
    except Exception as exc:
        print(f"[ERROR] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
