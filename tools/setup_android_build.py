#!/usr/bin/env python3
"""Validate native plugins and install Godot's stock Android Gradle project."""

import argparse
import os
import re
import shutil
import stat
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import release_common as common


PROJECT_DIR = common.ROOT
VERSION = "4.7.stable"
EXPECTED_PACKAGE_NAME = common.PACKAGE
REQUIRED_PLUGIN_FILES = tuple(common.ANDROID_CONFIG.get("plugin_files", []))


def verify_plugins_and_preset(root: Path) -> None:
    root = Path(root).resolve()
    if not common.ANDROID_CONFIG.get("gradle"):
        return
    missing = [rel for rel in REQUIRED_PLUGIN_FILES if not (root / rel).is_file() or (root / rel).stat().st_size == 0]
    if missing:
        raise RuntimeError("缺少 Android 原生插件文件: " + ", ".join(missing))
    for rel in REQUIRED_PLUGIN_FILES:
        if rel.endswith(".aar"):
            with ZipFile(root / rel) as archive:
                archive.getinfo("classes.jar")
    presets = root / "export_presets.cfg"
    if not presets.is_file():
        raise RuntimeError(f"缺少 {presets}")
    text = presets.read_text(encoding="utf-8")
    if not re.search(r"^gradle_build/use_gradle_build=true$", text, re.MULTILINE):
        raise RuntimeError("export_presets.cfg 未启用 gradle_build/use_gradle_build=true")
    package = re.search(r'^package/unique_name="([^"]+)"$', text, re.MULTILINE)
    if not package or package.group(1) != EXPECTED_PACKAGE_NAME:
        raise RuntimeError(f"export_presets.cfg 包名必须保持为 {EXPECTED_PACKAGE_NAME}")
    project = (root / "project.godot").read_text(encoding="utf-8")
    for plugin in common.ANDROID_CONFIG.get("plugin_configs", []):
        if f'"res://{plugin}"' not in project:
            raise RuntimeError(f"project.godot 未启用插件: {plugin}")


def _find_source(templates: Path | None) -> Path:
    home = Path.home()
    paths = [
        Path(os.environ.get("XDG_DATA_HOME", home / ".local/share")) / "godot/export_templates",
        home / "Library/Application Support/Godot/export_templates",
    ]
    if os.environ.get("APPDATA"):
        paths.insert(0, Path(os.environ["APPDATA"]) / "Godot/export_templates")
    if os.environ.get("GODOT_TEMPLATES_DIR"):
        paths.insert(0, Path(os.environ["GODOT_TEMPLATES_DIR"]))
    if templates is not None:
        paths.insert(0, templates)
    for base in paths:
        for folder in (base / VERSION, base):
            source = folder / "android_source.zip"
            if source.is_file():
                return source
    raise FileNotFoundError(f"未找到 Godot {VERSION} 的 android_source.zip；请安装匹配的导出模板。")


def install_android_build_template(root: Path, templates: Path | None = None, force: bool = False) -> Path:
    android = root / "android"
    build = android / "build"
    marker = android / ".build_version"
    if build.exists():
        if marker.is_file() and marker.read_text(encoding="utf-8").strip() == VERSION and (build / "build.gradle").is_file():
            (android / ".gdignore").touch()
            return build
        if not force:
            raise RuntimeError("已有 Android Gradle 工程，但版本或内容不匹配。请备份后使用 --force。")
        shutil.rmtree(build)
    source = _find_source(templates)
    android.mkdir(parents=True, exist_ok=True)
    (android / ".gdignore").touch()
    with TemporaryDirectory(prefix="godot-android-", dir=android) as staging:
        unpacked = Path(staging)
        with ZipFile(source) as archive:
            archive.extractall(unpacked)
        if not (unpacked / "build.gradle").is_file():
            raise RuntimeError("Godot Android 模板缺少 build.gradle")
        wrapper = unpacked / "gradlew"
        if os.name == "posix":
            wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)
        shutil.move(unpacked, build)
    marker.write_text(VERSION + "\n", encoding="utf-8")
    return build


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--templates-dir", type=Path)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        verify_plugins_and_preset(PROJECT_DIR)
        if not args.check_only:
            print("Android Gradle 模板已准备：", install_android_build_template(PROJECT_DIR, args.templates_dir, args.force))
    except (OSError, RuntimeError, KeyError) as error:
        parser.exit(1, f"Android 发布失败：{error}\n")


if __name__ == "__main__":
    main()
