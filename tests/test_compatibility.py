"""Standalone probes; no private source or application dependencies."""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="compatibility probe ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_python_minimum(self):
        self.assertGreaterEqual(sys.version_info, (3, 11))

    def test_unicode_and_spaces(self):
        path = self.root / "folder with spaces"
        path.mkdir()
        f = path / "café.txt"
        f.write_text("Olá, mundo!", encoding="utf-8")
        self.assertEqual(f.read_text(encoding="utf-8"), "Olá, mundo!")

    def test_json_roundtrip(self):
        f = self.root / "fixture.json"
        expected = {"name": "Exemplo fictício", "enabled": True, "count": 3}
        f.write_text(json.dumps(expected, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(json.loads(f.read_text(encoding="utf-8")), expected)

    def test_zip_roundtrip_and_hash(self):
        f = self.root / "fixture.zip"
        data = b"synthetic fixture only"
        with zipfile.ZipFile(f, "w", compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("sample.txt", data)
        with zipfile.ZipFile(f) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(hashlib.sha256(z.read("sample.txt")).digest(),
                             hashlib.sha256(data).digest())

    def test_subprocess_with_spaces(self):
        script = self.root / "fixture with spaces.py"
        script.write_text("print('fixture-ok')\n", encoding="utf-8")
        result = subprocess.run([sys.executable, str(script)], capture_output=True,
                                text=True, timeout=10, check=True)
        self.assertEqual(result.stdout.strip(), "fixture-ok")

    def test_hardlink_detection(self):
        target = self.root / "target.txt"
        target.write_text("fixture", encoding="utf-8")
        link = self.root / "hardlink.txt"
        try:
            os.link(target, link)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Hardlinks unavailable: {type(exc).__name__}")
        self.assertGreaterEqual(target.stat().st_nlink, 2)
        self.assertTrue(os.path.samefile(target, link))

    def test_symlink_detection(self):
        target = self.root / "target.txt"
        target.write_text("fixture", encoding="utf-8")
        link = self.root / "symbolic.txt"
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Symlinks unavailable: {type(exc).__name__}")
        self.assertTrue(stat.S_ISLNK(link.lstat().st_mode))
        self.assertEqual(link.resolve(), target.resolve())

    @unittest.skipUnless(os.name == "nt", "NTFS junction probe requires Windows")
    def test_windows_junction(self):
        target = self.root / "target"
        target.mkdir()
        link = self.root / "junction"
        try:
            result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J",
                                     str(link), str(target)], capture_output=True,
                                    text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(link.lstat().st_file_attributes & 0x400)
        finally:
            if link.exists():
                os.rmdir(link)

    def test_native_shell(self):
        if os.name == "nt":
            f = self.root / "launcher.bat"
            f.write_bytes(b"@echo off\r\npowershell.exe -NoProfile -NonInteractive -Command \"Write-Output 'fixture-ok'\"\r\nexit /b %errorlevel%\r\n")
            cmd = ["cmd.exe", "/d", "/c", "call", "launcher.bat"]
        else:
            bash = shutil.which("bash")
            self.assertIsNotNone(bash)
            f = self.root / "launcher.command"
            f.write_text("#!/usr/bin/env bash\nprintf 'fixture-ok\\n'\n", encoding="utf-8")
            cmd = [bash, str(f)]
        result = subprocess.run(cmd, cwd=self.root, capture_output=True,
                                text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "fixture-ok")

    @unittest.skipUnless(os.name == "posix", "POSIX permissions probe")
    def test_posix_file_permission(self):
        f = self.root / "fixture.txt"
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write("fixture")
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
