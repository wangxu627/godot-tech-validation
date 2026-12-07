#!/usr/bin/env python3
"""Export Web ZIPs or Android APKs using tools/release_project.json."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import release_common as common
import setup_android_build


ROOT = common.ROOT
PROJECT = common.PROJECT
WEB_FILES = common.WEB_FILES
DEFAULT_GODOT_CANDIDATES = (
    r"E:\Godot_v4.7-stable_win64\Godot_v4.7-stable_win64_console.exe",
    r"C:\Program Files\Godot\Godot_v4.7-stable_win64_console.exe",
    "/Applications/Godot.app/Contents/MacOS/Godot",
)


def first_parent_count(root: Path) -> int:
    return common.first_parent_count(root)


def release_number(root: Path) -> int:
    number = first_parent_count(root) + int(common.VERSION_CONFIG.get("first_parent_offset", 0))
    if number < 1:
        raise ValueError("初始提交没有发布版本")
    return number


def read_version(config: str) -> str:
    return common.read_version(config)


def set_version_code(presets: str, code: int) -> str:
    return common.set_version_code(presets, code)


def package_web(web: Path, archive: Path) -> None:
    common.package_web(web, archive)


def strip_autoload(text: str) -> tuple[str, bool]:
    return common.strip_autoloads(text)


def find_godot(explicit=None) -> str:
    if explicit:
        if os.path.isfile(explicit):
            return explicit
        raise SystemExit(f"[错误] 找不到 Godot 可执行文件: {explicit}")
    env_godot = os.environ.get("GODOT_BIN")
    if env_godot and os.path.isfile(env_godot):
        return env_godot
    for candidate in DEFAULT_GODOT_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate
    found = shutil.which("godot") or shutil.which("godot4")
    if found:
        return found
    raise SystemExit("[错误] 找不到 Godot 4.7 可执行文件。请用 --godot <路径> 指定，或把 Godot 加入 PATH。")


def restore(path: Path, original_text: str) -> bool:
    path = Path(path)
    try:
        if path.read_text(encoding="utf-8") == original_text:
            return True
        path.write_text(original_text, encoding="utf-8")
        return path.read_text(encoding="utf-8") == original_text
    except OSError:
        return False


def _version_for_export(root: Path) -> dict:
    if common.VERSION_CONFIG.get("monotonic_preset"):
        return common.compute_version_for_commit(root)
    return {
        "version_code": release_number(root),
        "version_name": read_version((root / "project.godot").read_text(encoding="utf-8")),
    }


def export(root: Path, godot: str, platform: str, *, debug: bool = False, unsigned: bool = False, out=None) -> None:
    root = Path(root)
    if out is None:
        destination = root / "build" / platform.lower()
        destination.mkdir(parents=True, exist_ok=False)
        output = destination / ("index.html" if platform == "Web" else "unsigned.apk")
    else:
        output = Path(out)
        destination = output.parent
    destination.mkdir(parents=True, exist_ok=True)
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    common.ensure_gdignore(destination.parent)
    common.ensure_gdignore(dist)

    if platform == "Android" and common.ANDROID_CONFIG.get("gradle") and root.resolve() == ROOT:
        setup_android_build.verify_plugins_and_preset(root)
        setup_android_build.install_android_build_template(root)

    project_path = root / "project.godot"
    original_project = project_path.read_text(encoding="utf-8")
    stripped, _ = strip_autoload(original_project)
    presets_path = root / "export_presets.cfg"
    original_presets = presets_path.read_bytes()
    version = _version_for_export(root) if platform == "Android" else None
    effective_presets = original_presets.decode("utf-8")
    if version is not None:
        if common.VERSION_CONFIG.get("monotonic_preset"):
            effective_presets = common.set_preset_version(
                effective_presets, version["version_code"], version["version_name"]
            )
        else:
            effective_presets = common.set_version_code(effective_presets, version["version_code"])
        if unsigned or not common.ANDROID_CONFIG.get("sign_in_godot", False):
            effective_presets = common.force_unsigned(effective_presets)

    mode = "debug" if debug else "release"
    command = [godot, "--headless", "--path", str(root)]
    run_env = os.environ.copy()
    if (
        platform == "Android"
        and not debug
        and not unsigned
        and common.ANDROID_CONFIG.get("sign_in_godot", False)
    ):
        import android_signing

        run_env = android_signing.release_environment(root, run_env)
    try:
        if stripped != original_project:
            project_path.write_text(stripped, encoding="utf-8")
        if effective_presets.encode("utf-8") != original_presets:
            presets_path.write_text(effective_presets, encoding="utf-8")
        subprocess.run([*command, "--import", "--quit"], check=True, env=run_env)
        subprocess.run([*command, f"--export-{mode}", platform, str(output)], check=True, env=run_env)
    finally:
        restore(project_path, original_project)
        presets_path.write_bytes(original_presets)

    if platform == "Web":
        package_web(destination, dist / f"{PROJECT}-web.zip")
        return

    if not output.is_file() or output.stat().st_size == 0:
        raise ValueError("Android 导出未生成非空 APK")
    (destination / "version.json").write_text(
        json.dumps(version, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("Web", "Android", "release-number"))
    parser.add_argument("--godot", default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--unsigned", action="store_true", help="CI 导出未签名 APK，随后由 android_signing.py 签名")
    options = parser.parse_args()
    try:
        if options.target == "release-number":
            print(release_number(ROOT))
        else:
            export(
                ROOT,
                find_godot(options.godot),
                options.target,
                debug=options.debug,
                unsigned=options.unsigned,
                out=options.out,
            )
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"导出失败：{error}\n")


if __name__ == "__main__":
    main()
