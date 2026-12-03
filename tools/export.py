#!/usr/bin/env python3
"""导出 Web ZIP 或未签名的 Android APK；不读取发布凭据。"""

import argparse
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
PROJECT = "godot-tech-validation"
WEB_FILES = ("index.html", "index.js", "index.wasm", "index.pck")


def first_parent_count(root: Path) -> int:
    if subprocess.check_output(
        ["git", "rev-parse", "--is-shallow-repository"], cwd=root, text=True
    ).strip() != "false":
        raise ValueError("版本计算需要完整 Git 历史（fetch-depth: 0）")
    return int(subprocess.check_output(
        ["git", "rev-list", "--first-parent", "--count", "HEAD"], cwd=root, text=True
    ))


def read_version(config: str) -> str:
    match = re.search(r'^config/version\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$', config, re.M)
    if not match:
        raise ValueError('project.godot 必须声明数字格式的 config/version（例如 "0.1.0"）')
    return match[1]


def set_version_code(presets: str, code: int) -> str:
    if not 1 <= code <= 2_100_000_000:
        raise ValueError("Android versionCode 超出允许范围")
    result, count = re.subn(r"^version/code=[0-9]+$", f"version/code={code}", presets, flags=re.M)
    if count != 1:
        raise ValueError("export_presets.cfg 必须有且仅有一个 version/code")
    return result


def package_web(web: Path, archive: Path) -> None:
    for name in WEB_FILES:
        path = web / name
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"Web 导出缺少非空的 {name}")
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as zipped:
        for path in sorted(web.rglob("*")):
            if path.is_file() and path.name != ".gdignore":
                zipped.write(path, path.relative_to(web))


def export(root: Path, godot: str, platform: str) -> None:
    destination = root / "build" / platform.lower()
    destination.mkdir(parents=True, exist_ok=False)
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    for directory in (destination.parent, dist):
        (directory / ".gdignore").touch()
    command = [godot, "--headless", "--path", str(root)]
    subprocess.run([*command, "--import", "--quit"], check=True)
    if platform == "Web":
        subprocess.run([*command, "--export-release", platform, str(destination / "index.html")], check=True)
        package_web(destination, dist / f"{PROJECT}-web.zip")
        return

    apk = destination / "unsigned.apk"
    code = first_parent_count(root)
    name = read_version((root / "project.godot").read_text(encoding="utf-8"))
    presets = root / "export_presets.cfg"
    original = presets.read_bytes()
    effective = set_version_code(original.decode("utf-8"), code)
    try:
        presets.write_text(effective, encoding="utf-8")
        subprocess.run([*command, "--export-release", platform, str(apk)], check=True)
    finally:
        presets.write_bytes(original)
    if not apk.is_file() or not apk.stat().st_size:
        raise ValueError("Android 导出未生成非空 APK")
    (destination / "version.json").write_text(
        json.dumps({"version_code": code, "version_name": name}) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("Web", "Android"))
    parser.add_argument("--godot", default="godot")
    options = parser.parse_args()
    try:
        export(ROOT, options.godot, options.platform)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"导出失败：{error}\n")


if __name__ == "__main__":
    main()
