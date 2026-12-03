import base64
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import android_signing
import export


class VersionTests(unittest.TestCase):
    def test_counts_only_the_first_parent_and_rejects_shallow_history(self):
        def git(root, *args):
            subprocess.run(["git", *args], cwd=root, capture_output=True, check=True)

        with TemporaryDirectory() as directory:
            repo = Path(directory) / "repo"
            git(directory, "init", "-b", "main", str(repo))
            git(repo, "config", "user.name", "CI test")
            git(repo, "config", "user.email", "ci@example.invalid")
            git(repo, "commit", "--allow-empty", "-m", "root")
            git(repo, "switch", "-c", "topic")
            git(repo, "commit", "--allow-empty", "-m", "topic")
            git(repo, "switch", "main")
            git(repo, "merge", "--no-ff", "topic", "-m", "merge")
            self.assertEqual(export.first_parent_count(repo), 2)
            git(directory, "clone", "--depth", "1", repo.as_uri(), "shallow")
            with self.assertRaisesRegex(ValueError, "fetch-depth"):
                export.first_parent_count(Path(directory) / "shallow")

    def test_version_fields(self):
        self.assertEqual(export.read_version('[application]\nconfig/version="0.1.0"\n'), "0.1.0")
        with self.assertRaises(ValueError):
            export.read_version('config/version="beta"')
        self.assertEqual(export.set_version_code("version/code=1\n", 42), "version/code=42\n")
        for invalid in ("", "version/code=1\nversion/code=2\n"):
            with self.assertRaises(ValueError):
                export.set_version_code(invalid, 42)
        with self.assertRaises(ValueError):
            export.set_version_code("version/code=1\n", 2_100_000_001)

    def test_failed_android_export_restores_the_preset(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            preset = root / "export_presets.cfg"
            original = b"version/code=1\n"
            preset.write_bytes(original)
            (root / "project.godot").write_text('config/version="0.1.0"\n', encoding="utf-8")

            def run(command, **_):
                if "--export-release" in command:
                    self.assertEqual(preset.read_bytes(), b"version/code=42\n")
                    raise subprocess.CalledProcessError(1, command)

            with patch.object(export, "first_parent_count", return_value=42), patch.object(
                export.subprocess, "run", side_effect=run
            ), self.assertRaises(subprocess.CalledProcessError):
                export.export(root, "godot", "Android")
            self.assertEqual(preset.read_bytes(), original)
            self.assertFalse((root / "build/android/version.json").exists())


class WebPackageTests(unittest.TestCase):
    def test_requires_assets_and_preserves_relative_paths(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            web, archive = root / "web", root / "web.zip"
            web.mkdir()
            with self.assertRaisesRegex(ValueError, "index.html"):
                export.package_web(web, archive)
            for name in export.WEB_FILES:
                (web / name).write_bytes(b"data")
            (web / ".gdignore").touch()
            (web / "nested").mkdir()
            (web / "nested/resource").write_bytes(b"asset")
            export.package_web(web, archive)
            with ZipFile(archive) as zipped:
                self.assertEqual(set(zipped.namelist()), {*export.WEB_FILES, "nested/resource"})


class SigningTests(unittest.TestCase):
    def test_missing_and_invalid_credentials_fail_without_values(self):
        with self.assertRaisesRegex(ValueError, "ANDROID_KEYSTORE_ALIAS"):
            android_signing.load_credentials({})
        env = dict(zip(android_signing.SECRET_NAMES, ("*not-base64*", "alias", "unprintable-test-value")))
        with self.assertRaises(ValueError) as error:
            android_signing.load_credentials(env)
        self.assertNotIn("unprintable-test-value", str(error.exception))
        env["ANDROID_KEYSTORE_BASE64"] = base64.b64encode(b"bytes").decode()
        self.assertEqual(android_signing.load_credentials(env), (b"bytes", "alias", "unprintable-test-value"))

    def test_checks_exact_package_and_versions(self):
        version = {"version_code": 42, "version_name": "0.1.0"}
        correct = f"package: name='{android_signing.PACKAGE}' versionCode='42' versionName='0.1.0'"
        android_signing.verify_badging(correct, version)
        for wrong in (
            correct.replace(android_signing.PACKAGE, f"{android_signing.PACKAGE}.debug"),
            correct.replace("'42'", "'420'"),
            correct.replace("'0.1.0'", "'0.1.1'"),
            "",
        ):
            with self.assertRaises(ValueError):
                android_signing.verify_badging(wrong, version)


if __name__ == "__main__":
    unittest.main()
