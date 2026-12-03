#!/usr/bin/env python3
"""使用 release 密钥签名并验证 CI 产出的 Android APK。"""

import argparse
import base64
import binascii
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from export import PROJECT, ROOT


SECRET_NAMES = ("ANDROID_KEYSTORE_BASE64", "ANDROID_KEYSTORE_ALIAS", "ANDROID_KEYSTORE_PASSWORD")
PACKAGE = "io.github.wangxu627.godottechvalidation"


def load_credentials(environment: dict[str, str]) -> tuple[bytes, str, str]:
    missing = [key for key in SECRET_NAMES if not environment.get(key)]
    if missing:
        raise ValueError(f"GitHub Environment 'release' 缺少：{', '.join(missing)}")
    encoded, alias, password = (environment[key] for key in SECRET_NAMES)
    try:
        return base64.b64decode(encoded, validate=True), alias, password
    except (ValueError, binascii.Error):
        raise ValueError("ANDROID_KEYSTORE_BASE64 必须是非空的单行 Base64") from None


def verify_badging(badging: str, version: dict) -> None:
    package = next((line for line in badging.splitlines() if line.startswith("package: ")), "")
    fields = dict(re.findall(r"(\w+)='([^']*)'", package))
    for key, expected in (
        ("name", PACKAGE),
        ("versionCode", str(version["version_code"])),
        ("versionName", version["version_name"]),
    ):
        if fields.get(key) != expected:
            raise ValueError(f"APK {key} 与预期值 {expected} 不一致")


def sign(root: Path, build_tools: Path, environment: dict[str, str]) -> None:
    data, alias, password = load_credentials(environment)
    clean_env = {key: value for key, value in environment.items() if key not in SECRET_NAMES}
    source = root / "build" / "android"
    version = json.loads((source / "version.json").read_text(encoding="utf-8"))
    dist = root / "dist"
    with TemporaryDirectory(prefix="godot-sign-", dir=environment.get("RUNNER_TEMP")) as directory:
        key_file = Path(directory) / "release.keystore"
        with open(os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(data)
        # 临时 APK 保留在同一文件系统，验证通过后才移入 dist。
        with TemporaryDirectory(prefix="sign-", dir=dist) as staging:
            signed = Path(staging) / "signed.apk"
            signer = str(build_tools / "apksigner")
            # 密码通过环境变量传递；失败时不回显命令参数或签名工具输出。
            result = subprocess.run([
                signer, "sign", "--ks", str(key_file), "--ks-key-alias", alias,
                "--ks-pass", "env:SIGNING_PASSWORD", "--key-pass", "env:SIGNING_PASSWORD",
                "--out", str(signed), str(source / "unsigned.apk"),
            ], env={**clean_env, "SIGNING_PASSWORD": password}, capture_output=True)
            if result.returncode:
                raise ValueError("APK 签名失败；请确认 keystore、别名和密码匹配")
            subprocess.run([signer, "verify", "--print-certs", str(signed)], env=clean_env, check=True)
            subprocess.run(
                [str(build_tools / "zipalign"), "-c", "-P", "16", "4", str(signed)], env=clean_env, check=True
            )
            badging = subprocess.check_output(
                [str(build_tools / "aapt2"), "dump", "badging", str(signed)], env=clean_env, text=True
            )
            verify_badging(badging, version)
            signed.replace(dist / f"{PROJECT}-android.apk")
    print(f"已验证 APK：{PACKAGE} v{version['version_name']} (code {version['version_code']})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--build-tools", type=Path)
    args = parser.parse_args()
    if not args.validate_only and args.build_tools is None:
        parser.error("签名需要 --build-tools")
    try:
        if args.validate_only:
            load_credentials(dict(os.environ))
        else:
            sign(ROOT, args.build_tools, dict(os.environ))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Android 发布失败：{error}\n")


if __name__ == "__main__":
    main()
