#!/usr/bin/env python3
"""Shared, config-driven helpers for the release tooling."""

import json
import re
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "tools" / "release_project.json"
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
PROJECT = CONFIG["slug"]
PACKAGE = CONFIG["package"]
WEB_FILES = ("index.html", "index.js", "index.wasm", "index.pck")
SECRET_NAMES = ("ANDROID_KEYSTORE_BASE64", "ANDROID_KEYSTORE_ALIAS", "ANDROID_KEYSTORE_PASSWORD")
PLUGIN_KEYS = tuple(CONFIG.get("android", {}).get("plugins", []))
DEFAULT_ADMOB_APP_ID = CONFIG.get("android", {}).get("admob_app_id")
VERSION_CONFIG = CONFIG.get("version", {})
EXPORT_CONFIG = CONFIG.get("export", {})
ANDROID_CONFIG = CONFIG.get("android", {})


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


def first_parent_count(root: Path) -> int:
    if git(root, "rev-parse", "--is-shallow-repository") != "false":
        raise ValueError("版本计算需要完整 Git 历史（fetch-depth: 0）")
    return int(git(root, "rev-list", "--first-parent", "--count", "HEAD"))


def release_number(root: Path) -> int:
    number = first_parent_count(root) + int(VERSION_CONFIG.get("first_parent_offset", 0))
    if number < 1:
        raise ValueError("初始提交没有发布版本")
    return number


def read_version(config: str) -> str:
    match = re.search(r'^config/version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$', config, re.M)
    if not match:
        raise ValueError('project.godot 必须声明数字格式的 config/version（例如 "0.1.0"）')
    return match[1]


def parse_preset_version(presets_text: str) -> tuple[int, str]:
    code_match = re.search(r'^version/code=(\d+)$', presets_text, flags=re.MULTILINE)
    name_match = re.search(r'^version/name="([^"]+)"$', presets_text, flags=re.MULTILINE)
    if not code_match or not name_match:
        raise ValueError("export_presets.cfg 中缺少 version/code 或 version/name")
    return int(code_match.group(1)), name_match.group(1).strip()


def set_version_code(presets: str, code: int) -> str:
    if not 1 <= code <= 2_100_000_000:
        raise ValueError("Android versionCode 超出允许范围")
    result, count = re.subn(r"^version/code=[0-9]+$", f"version/code={code}", presets, flags=re.M)
    if count != 1:
        raise ValueError("export_presets.cfg 必须有且仅有一个 version/code")
    return result


def set_preset_version(presets: str, code: int, name: str) -> str:
    result = set_version_code(presets, code)
    result, count = re.subn(r'^version/name="[^"]+"$', f'version/name="{name}"', result, flags=re.M)
    if count != 1:
        raise ValueError("export_presets.cfg 必须有且仅有一个 version/name")
    return result


def force_unsigned(presets: str) -> str:
    result, count = re.subn(r"^package/signed=(true|false)$", "package/signed=false", presets, flags=re.M)
    if count > 1:
        raise ValueError("export_presets.cfg 中 package/signed 超过一处")
    # Godot validates keystore fields even for unsigned exports when a path is set.
    for key in ("keystore/release", "keystore/release_user", "keystore/release_password"):
        result = re.sub(rf'^{key}="[^"]*"$', f'{key}=""', result, flags=re.M)
    return result


def compute_version_for_commit(
    repo_dir: Path, commit_sha: str = "HEAD", presets_rel: str = "export_presets.cfg"
) -> dict:
    repo = Path(repo_dir).resolve()
    resolved_sha = git(repo, "rev-parse", commit_sha)
    presets_text = git(repo, "show", f"{resolved_sha}:{presets_rel}")
    preset_code, preset_name = parse_preset_version(presets_text)
    count = int(git(repo, "rev-list", "--first-parent", "--count", resolved_sha))

    if VERSION_CONFIG.get("monotonic_preset"):
        last_change_sha = git(
            repo,
            "log",
            resolved_sha,
            "-n",
            "1",
            "--first-parent",
            "-S",
            "version/code=",
            "--format=%H",
            "--",
            presets_rel,
        )
        commits_since_change = (
            int(git(repo, "rev-list", "--first-parent", "--count", f"{last_change_sha}..{resolved_sha}"))
            if last_change_sha
            else count
        )
        version_code = max(count, preset_code + commits_since_change)
        parts = preset_name.split(".")
        version_name = (
            f"{parts[0]}.{parts[1]}.{version_code}"
            if len(parts) >= 2 and all(part.isdigit() for part in parts[:2])
            else f"1.0.{version_code}"
        )
    else:
        version_code = count + int(VERSION_CONFIG.get("first_parent_offset", 0))
        if version_code < 1:
            raise ValueError("初始提交没有发布版本")
        project_text = git(repo, "show", f"{resolved_sha}:project.godot")
        version_name = read_version(project_text)

    return {
        "commit_sha": resolved_sha,
        "version_code": version_code,
        "version_name": version_name,
        "preset_code_at_commit": preset_code,
        "first_parent_count": count,
    }


def package_web(web: Path, archive: Path) -> None:
    for name in WEB_FILES:
        path = web / name
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"Web 导出缺少非空的 {name}")
    archive.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as zipped:
        for path in sorted(web.rglob("*")):
            if path.is_file() and path.name != ".gdignore":
                zipped.write(path, path.relative_to(web))


def strip_autoloads(text: str) -> tuple[str, bool]:
    keys = EXPORT_CONFIG.get("strip_autoloads", [])
    if not keys:
        return text, False
    lines = text.splitlines(keepends=True)
    kept = [line for line in lines if not any(line.strip().startswith(f"{key}=") for key in keys)]
    return "".join(kept), len(kept) != len(lines)


def ensure_gdignore(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / ".gdignore").touch()
