"""Restore original crawler downloads from the byte-identical evidence files.

This script never contacts a website. The raw supplement contains original
HTML and crawler logs; its 509 original binary attachments are already stored
as evidence/SHA.ext in the four evidence archives. Combine archives in one
repository directory before running this script.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path


HEX64 = re.compile(r"[0-9a-f]{64}\Z")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def safe_path(root: Path, value: object, prefix: str) -> Path | None:
    if not isinstance(value, str) or not value.startswith(prefix + "/"):
        return None
    relative = Path(value)
    if relative.is_absolute() or any(part in (".", "..") for part in relative.parts):
        return None
    path = root / relative
    # resolve() also resolves an existing symlink in a parent directory when
    # the final file does not yet exist.
    if not path.resolve().is_relative_to(root):
        return None
    return path


def checked_file(path: Path | None, expected_sha: str, expected_bytes: int) -> bool:
    return (path is not None and path.is_file() and path.stat().st_size == expected_bytes
            and digest(path) == expected_sha)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, default=Path(__file__).resolve().parents[1],
                        help="Repository root containing raw/ and evidence/")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-only", action="store_true",
                      help="Verify all original attachment bytes in evidence plus HTML/logs; do not restore")
    mode.add_argument("--inventory-only", action="store_true",
                      help="Verify only included HTML/logs and manifest metadata; does not verify attachments")
    parser.add_argument("--hardlink", action="store_true",
                        help="For restore mode, try hard links before copying (requires same filesystem)")
    args = parser.parse_args()
    root = args.repository.resolve()
    errors: list[str] = []
    try:
        inventory = json.loads((root / "raw/manifest.json").read_text(encoding="utf-8"))
        log_manifest = json.loads((root / "raw/log-manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(json.dumps({"result": "FAIL", "reason": f"cannot read raw manifests: {exc.__class__.__name__}"},
                         ensure_ascii=False))
        return 2
    assets = inventory.get("raw_assets", [])
    pages = inventory.get("raw_pages", [])
    logs = log_manifest.get("logs", [])
    if not isinstance(assets, list) or not isinstance(pages, list) or not isinstance(logs, list):
        print('{"result":"FAIL","reason":"raw manifests must contain arrays"}')
        return 2
    if inventory.get("summary", {}).get("raw_asset_unique_sha256") != len(assets):
        errors.append("raw asset count differs from inventory summary")
    if inventory.get("summary", {}).get("original_html_pages_located") != len(pages):
        errors.append("raw HTML count differs from inventory summary")

    html_checked = 0
    for item in pages:
        expected = item.get("sha256")
        size = item.get("bytes")
        path = safe_path(root, item.get("restore_target"), "raw/pages")
        if not isinstance(expected, str) or not HEX64.fullmatch(expected) or not isinstance(size, int):
            errors.append("invalid HTML manifest entry")
        elif not checked_file(path, expected, size):
            errors.append(f"original HTML missing or mismatched: {item.get('restore_target')}")
        else:
            html_checked += 1

    logs_checked = 0
    for item in logs:
        expected = item.get("sha256")
        size = item.get("bytes")
        path = safe_path(root, item.get("package_path"), "raw/logs")
        if not isinstance(expected, str) or not HEX64.fullmatch(expected) or not isinstance(size, int):
            errors.append("invalid crawler log manifest entry")
        elif not checked_file(path, expected, size):
            errors.append(f"crawler log missing or mismatched: {item.get('package_path')}")
        else:
            logs_checked += 1

    assets_checked = 0
    assets_restored = 0
    existing_raw_verified = 0
    for item in assets:
        expected = item.get("sha256")
        size = item.get("bytes")
        storage = safe_path(root, item.get("storage_path"), "evidence")
        destination = safe_path(root, item.get("restore_target"), "raw/assets")
        if (not isinstance(expected, str) or not HEX64.fullmatch(expected)
                or not isinstance(size, int) or storage is None or destination is None):
            errors.append("invalid original asset manifest entry")
            continue
        if Path(item["storage_path"]).stem != expected or Path(item["restore_target"]).stem != expected:
            errors.append(f"asset path/hash mismatch: {expected}")
            continue
        if args.inventory_only:
            continue
        if not checked_file(storage, expected, size):
            errors.append(f"original attachment absent or SHA mismatch in evidence: {item['storage_path']}")
            continue
        assets_checked += 1
        if destination.is_file():
            if checked_file(destination, expected, size):
                existing_raw_verified += 1
            else:
                errors.append(f"existing raw attachment mismatches: {item['restore_target']}")
            continue
        if args.verify_only:
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            if args.hardlink:
                try:
                    os.link(storage, destination)
                except OSError:
                    shutil.copy2(storage, destination)
            else:
                shutil.copy2(storage, destination)
            if not checked_file(destination, expected, size):
                errors.append(f"restored raw attachment SHA mismatch: {item['restore_target']}")
            else:
                assets_restored += 1
        except OSError as exc:
            errors.append(f"restore failed: {item['restore_target']}: {exc.__class__.__name__}")

    scope = ("HTML/log inventory only; original binary attachments NOT byte-verified"
             if args.inventory_only else
             "HTML/logs and original binary bytes verified in evidence; no files restored"
             if args.verify_only else
             "HTML/logs and original binary bytes verified; missing raw/assets restored")
    report = {
        "result": "FAIL" if errors else "PASS",
        "scope": scope,
        "html_files_verified": html_checked,
        "crawler_logs_verified": logs_checked,
        "original_assets_declared": len(assets),
        "original_assets_byte_verified_in_evidence": assets_checked,
        "existing_raw_assets_verified": existing_raw_verified,
        "raw_assets_restored": assets_restored,
        "error_count": len(errors),
        "errors": errors[:25],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
