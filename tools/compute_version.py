#!/usr/bin/env python3
"""Compatibility CLI for the shared release version calculator."""

import argparse
import json
from pathlib import Path

import release_common as common


PROJECT_DIR = common.ROOT
DEFAULT_PRESETS = PROJECT_DIR / "export_presets.cfg"


def compute_version_for_commit(repo_dir, commit_sha="HEAD", presets_rel="export_presets.cfg"):
    return common.compute_version_for_commit(Path(repo_dir), commit_sha, presets_rel)


def parse_preset_version(presets_text):
    return common.parse_preset_version(presets_text)


def apply_version_to_presets(presets_path, version_code, version_name):
    path = Path(presets_path)
    text = path.read_text(encoding="utf-8")
    common.parse_preset_version(text)
    text = common.set_preset_version(text, version_code, version_name)
    path.write_text(text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit-sha", default="HEAD")
    parser.add_argument("--presets", default=str(DEFAULT_PRESETS))
    parser.add_argument("--update", action="store_true")
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args()
    info = compute_version_for_commit(PROJECT_DIR, commit_sha=args.commit_sha)
    if args.update:
        apply_version_to_presets(args.presets, info["version_code"], info["version_name"])
    payload = json.dumps(info, ensure_ascii=False, indent=2)
    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
