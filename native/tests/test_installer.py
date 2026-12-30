"""Tests for installer helpers."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "installer"))

import codex_state  # noqa: E402


CONFIG = (
    'model = "gpt-test"\r\n'
    "\r\n"
    '[plugins."ue-context-monitor@local-tools"]\r\n'
    "enabled = false # project-only\r\n"
    "\r\n"
    '[plugins."image-compressor@local-tools"]\r\n'
    "enabled = true\r\n"
    "\r\n"
    '[plugins."other@local-tools"]\r\n'
    "enabled = false\r\n"
    "\r\n"
    "[marketplaces.local-tools]\r\n"
    'source = "C:\\\\sync\\\\project"\r\n'
)


class PluginScopeTests(unittest.TestCase):
    def test_snapshot_and_restore_keep_explicit_flags_and_formatting(self):
        with tempfile.TemporaryDirectory() as td:
            config = Path(td) / "config.toml"
            config.write_bytes(CONFIG.encode("utf-8"))
            states = codex_state.snapshot(
                ["ue-context-monitor", "image-compressor"], config
            )
            self.assertEqual(states, {"ue-context-monitor": False, "image-compressor": True})

            # Simulate `codex plugin add` enabling every plugin at user scope.
            updated = CONFIG.replace("enabled = false # project-only", "enabled = true # project-only")
            updated = updated.replace(
                '[plugins."image-compressor@local-tools"]\r\nenabled = true',
                '[plugins."image-compressor@local-tools"]\r\nenabled = true',
            )
            config.write_bytes(updated.encode("utf-8"))

            self.assertEqual(codex_state.restore(states, config), 1)
            result = config.read_bytes().decode("utf-8")
            self.assertIn('enabled = false # project-only\r\n', result)
            self.assertIn('[plugins."other@local-tools"]\r\nenabled = false\r\n', result)
            self.assertIn('source = "C:\\\\sync\\\\project"\r\n', result)

    def test_restore_does_not_add_missing_sections(self):
        with tempfile.TemporaryDirectory() as td:
            config = Path(td) / "config.toml"
            config.write_text('model = "gpt-test"\n', encoding="utf-8", newline="")
            self.assertEqual(codex_state.restore({"ue-context-monitor": False}, config), 0)
            self.assertEqual(config.read_text(encoding="utf-8"), 'model = "gpt-test"\n')

    def test_cli_snapshot_and_restore(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "codex-home"
            home.mkdir()
            config = home / "config.toml"
            config.write_bytes(CONFIG.encode("utf-8"))
            state_file = Path(td) / "state.json"
            env = {**os.environ, "CODEX_HOME": str(home)}
            script = str(ROOT / "installer" / "codex_state.py")
            subprocess.run(
                [sys.executable, script, "snapshot", str(state_file), "ue-context-monitor"],
                env=env,
                check=True,
            )
            config.write_bytes(
                CONFIG.replace("enabled = false # project-only", "enabled = true # project-only").encode("utf-8")
            )
            subprocess.run(
                [sys.executable, script, "restore", str(state_file)],
                env=env,
                check=True,
            )
            self.assertIn("enabled = false # project-only", config.read_text(encoding="utf-8"))


class InstallerFilesTests(unittest.TestCase):
    def test_installer_inputs_exist_and_powershell_scripts_keep_utf8_bom(self):
        required = [
            "install.ps1",
            "uninstall.ps1",
            "install.cmd",
            "uninstall.cmd",
            "installer/UE-Context-Monitor.iss",
            "installer/ChineseSimplified.isl",
            "installer/codex_state.py",
            "build_installer.py",
        ]
        for relative in required:
            self.assertTrue((ROOT / relative).is_file(), relative)
        for relative in ("install.ps1", "uninstall.ps1"):
            self.assertTrue((ROOT / relative).read_bytes().startswith(b"\xef\xbb\xbf"), relative)


if __name__ == "__main__":
    unittest.main()
