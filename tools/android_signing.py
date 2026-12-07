#!/usr/bin/env python3
"""Validate release credentials, sign APKs, and verify Android release artifacts."""

import argparse
import base64
import binascii
import json
import os
import re
import stat
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import release_common as common


PROJECT_DIR = common.ROOT
LOCAL_CONFIG = PROJECT_DIR / ".android-signing.local.json"
ENV_PATH = "GODOT_ANDROID_KEYSTORE_RELEASE_PATH"
ENV_USER = "GODOT_ANDROID_KEYSTORE_RELEASE_USER"
ENV_PASSWORD = "GODOT_ANDROID_KEYSTORE_RELEASE_PASSWORD"
SECRET_NAMES = common.SECRET_NAMES
PACKAGE = common.PACKAGE
PLUGIN_KEYS = common.PLUGIN_KEYS
DEFAULT_ADMOB_APP_ID = common.DEFAULT_ADMOB_APP_ID


def release_environment(project_dir=PROJECT_DIR, environ=None):
    """Return an environment for Godot-integrated signing; fail closed on unsafe config."""
    root = Path(project_dir).resolve()
    env = dict(os.environ if environ is None else environ)
    provided = [bool(env.get(key)) for key in (ENV_PATH, ENV_USER, ENV_PASSWORD)]
    if any(provided):
        if not all(provided):
            raise ValueError("签名环境变量必须同时提供密钥库路径、别名和密码。")
        keystore, user, password = (env[key] for key in (ENV_PATH, ENV_USER, ENV_PASSWORD))
    else:
        local_file = root / ".android-signing.local.json"
        try:
            if os.name == "posix" and stat.S_IMODE(local_file.stat().st_mode) & 0o077:
                raise ValueError("本地签名配置权限过宽，请执行 chmod 600 .android-signing.local.json。")
            with local_file.open(encoding="utf-8") as stream:
                config = json.load(stream)
            if not isinstance(config, dict):
                raise ValueError("本地签名配置必须是 JSON 对象。")
            keystore, user, password = (config.get(key) for key in ("keystore", "user", "password"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(
                "缺少 Android 发布签名配置：请设置 GODOT_ANDROID_KEYSTORE_RELEASE_* 环境变量或配置 .android-signing.local.json。"
            ) from exc
    if not all(isinstance(value, str) and value for value in (keystore, user, password)):
        raise ValueError("签名配置必须包含非空的密钥库路径、别名和密码。")
    if keystore.startswith("res://"):
        keystore = str(root / keystore[len("res://"):])
    elif not os.path.isabs(keystore):
        keystore = str(root / keystore)
    keystore = str(Path(keystore).resolve())
    if not Path(keystore).is_file():
        raise ValueError(f"未找到配置的签名密钥库 ({keystore})；不会自动生成临时替代密钥。")
    env.update({ENV_PATH: keystore, ENV_USER: user, ENV_PASSWORD: password})
    return env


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


def verify_monetization_manifest(manifest: str, project: str) -> None:
    if not PLUGIN_KEYS:
        return
    groups = re.split(r"^\s*E: ", manifest, flags=re.MULTILINE)
    metadata = {}
    for group in groups:
        if not group.startswith("meta-data "):
            continue
        name = re.search(r'android:name(?:\([^)]*\))?="([^"]+)"', group)
        value = re.search(r'android:value(?:\([^)]*\))?="([^"]+)"', group)
        if name and value:
            metadata[name.group(1)] = value.group(1)
    for plugin in PLUGIN_KEYS:
        if plugin not in metadata:
            raise ValueError(f"APK 缺少原生插件声明：{plugin}")
    if DEFAULT_ADMOB_APP_ID:
        app_id = re.search(r'^general/android/app_id="([^"]+)"$', project, flags=re.MULTILINE)
        expected_app_id = app_id.group(1) if app_id else DEFAULT_ADMOB_APP_ID
        if metadata.get("com.google.android.gms.ads.APPLICATION_ID") != expected_app_id:
            raise ValueError("APK 中 AdMob APPLICATION_ID 缺失或与项目配置不一致")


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
        with TemporaryDirectory(prefix="sign-", dir=dist) as staging:
            signed = Path(staging) / "signed.apk"
            signer = str(build_tools / "apksigner")
            result = subprocess.run(
                [
                    signer, "sign", "--ks", str(key_file), "--ks-key-alias", alias,
                    "--ks-pass", "env:SIGNING_PASSWORD", "--key-pass", "env:SIGNING_PASSWORD",
                    "--out", str(signed), str(source / "unsigned.apk"),
                ],
                env={**clean_env, "SIGNING_PASSWORD": password},
                capture_output=True,
            )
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
            if PLUGIN_KEYS:
                manifest = subprocess.check_output(
                    [str(build_tools / "aapt2"), "dump", "xmltree", "--file", "AndroidManifest.xml", str(signed)],
                    env=clean_env,
                    text=True,
                )
                verify_monetization_manifest(manifest, (root / "project.godot").read_text(encoding="utf-8"))
            signed.replace(dist / f"{common.PROJECT}-android.apk")
    print(f"已验证 APK：{PACKAGE} v{version['version_name']} (code {version['version_code']})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--check", action="store_true", help="校验 Godot 集成签名配置")
    parser.add_argument("--build-tools", type=Path)
    args = parser.parse_args()
    try:
        if args.check:
            release_environment()
            return
        if args.validate_only:
            load_credentials(dict(os.environ))
        else:
            if args.build_tools is None:
                parser.error("签名需要 --build-tools")
            sign(common.ROOT, args.build_tools, dict(os.environ))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Android 发布失败：{error}\n")


if __name__ == "__main__":
    main()
