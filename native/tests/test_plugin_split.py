"""Tests for the split Codex plugins and their shared image backend."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
UE_PLUGIN = ROOT / "plugins" / "ue-context-monitor"
IMAGE_PLUGIN = ROOT / "plugins" / "image-compressor"
sys.path.insert(0, str(ROOT / "native"))
sys.path.insert(0, str(ROOT / "server"))

import image_core  # noqa: E402
import ue_context_monitor as core  # noqa: E402


def _make_image(path: Path, size: tuple[int, int] = (1600, 1000)) -> None:
    Image.new("RGB", size, (60, 140, 220)).save(path)


class SplitManifestTests(unittest.TestCase):
    def test_shared_image_core_copies_are_identical(self):
        self.assertEqual(
            (ROOT / "server" / "image_core.py").read_bytes(),
            (IMAGE_PLUGIN / "server" / "image_core.py").read_bytes(),
        )
        self.assertEqual(
            (ROOT / "server" / "image_core.py").read_bytes(),
            (UE_PLUGIN / "server" / "image_core.py").read_bytes(),
        )

    def test_ue_plugin_server_mirrors_shared_server(self):
        expected = sorted(p.name for p in (ROOT / "server").iterdir() if p.is_file() and p.suffix.lower() in {".py", ".html"})
        actual = sorted(p.name for p in (UE_PLUGIN / "server").iterdir() if p.is_file() and p.suffix.lower() in {".py", ".html"})
        self.assertEqual(actual, expected)
        for name in expected:
            self.assertEqual((ROOT / "server" / name).read_bytes(), (UE_PLUGIN / "server" / name).read_bytes(), name)

    def test_marketplace_exposes_both_plugins(self):
        marketplace = json.loads((ROOT / ".agents" / "plugins" / "marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(marketplace["name"], "local-tools")
        names = [entry["name"] for entry in marketplace["plugins"]]
        self.assertEqual(names, ["ue-context-monitor", "image-compressor"])
        image_entry = next(entry for entry in marketplace["plugins"] if entry["name"] == "image-compressor")
        self.assertEqual(image_entry["source"], "./plugins/image-compressor")
        ue_entry = next(entry for entry in marketplace["plugins"] if entry["name"] == "ue-context-monitor")
        self.assertEqual(ue_entry["source"], "./plugins/ue-context-monitor")

    def test_image_plugin_has_its_own_icon(self):
        image_icon = (IMAGE_PLUGIN / "assets" / "icon.png").read_bytes()
        ue_icon = (ROOT / "assets" / "icon.png").read_bytes()
        self.assertNotEqual(image_icon, ue_icon)
        self.assertTrue((IMAGE_PLUGIN / "assets" / "make_icon.py").is_file())
        manifest = json.loads((IMAGE_PLUGIN / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["interface"]["composerIcon"], "./assets/icon.png")
        self.assertEqual(manifest["interface"]["logo"], "./assets/logo.png")

    def test_ue_plugin_has_no_image_hooks_and_image_plugin_is_self_contained(self):
        ue_manifest = json.loads((UE_PLUGIN / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        image_manifest = json.loads((IMAGE_PLUGIN / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertNotIn("hooks", ue_manifest)
        self.assertEqual(image_manifest["name"], "image-compressor")
        self.assertEqual(image_manifest["hooks"], "./hooks/hooks.json")
        self.assertEqual(image_manifest["mcpServers"], "./.mcp.json")
        self.assertTrue((IMAGE_PLUGIN / "hooks" / "image_guard.py").is_file())
        self.assertTrue((IMAGE_PLUGIN / "skills" / "image-compressor" / "SKILL.md").is_file())
        self.assertTrue((UE_PLUGIN / "server" / "dashboard.html").is_file())
        self.assertFalse((ROOT / ".mcp.json").exists())
        self.assertFalse((ROOT / ".codex-plugin").exists())

    def test_ue_plugin_requests_filtered_surface(self):
        config = json.loads((UE_PLUGIN / ".mcp.json").read_text(encoding="utf-8"))
        env = config["mcpServers"]["ue_context_monitor"]["env"]
        self.assertEqual(env["UE_CONTEXT_MONITOR_SURFACE"], "ue")
        skill = (UE_PLUGIN / "skills" / "ue-context-monitor" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("ue_compress_image", skill)
        self.assertIn("compress_image", skill)


class ImageCoreTests(unittest.TestCase):
    def test_compression_keeps_original_and_respects_max_side(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "source.png"
            _make_image(source)
            before = source.read_bytes()
            result = image_core.compress_image_path(str(source), max_side=512, quality=80, output=str(root / "out.jpg"))
            self.assertTrue(result["ok"])
            self.assertEqual(result["output"]["width"], 512)
            self.assertEqual(result["output"]["height"], 320)
            self.assertTrue((root / "out.jpg").is_file())
            self.assertEqual(source.read_bytes(), before)

    def test_native_tool_path_still_uses_image_core(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "native.png"
            _make_image(source)
            result = core.handle_tool("ue_compress_image", {"path": str(source), "max_side": 512})
            self.assertFalse(result.get("isError"))
            self.assertEqual(result["structuredContent"]["output"]["width"], 512)
            self.assertTrue(source.is_file())


class ToolSurfaceTests(unittest.TestCase):
    def test_ue_surface_hides_image_tools_but_keeps_dashboard_internal_handler(self):
        previous = core.SURFACE
        try:
            core.SURFACE = "ue"
            tools = core.tool_definitions()
            names = {tool["name"] for tool in tools}
            self.assertEqual(len(tools), 11)
            self.assertTrue(core.IMAGE_TOOL_NAMES.isdisjoint(names))
            self.assertIn("ue_context_status", names)
            self.assertNotIn("ue_compress_image", core.server_instructions())
            response = core.handle_tool("ue_compress_image", {})
            self.assertTrue(response.get("isError"))
        finally:
            core.SURFACE = previous

    def test_all_surface_keeps_original_native_tool_list(self):
        previous = core.SURFACE
        try:
            core.SURFACE = "all"
            names = {tool["name"] for tool in core.tool_definitions()}
            self.assertTrue(core.IMAGE_TOOL_NAMES.issubset(names))
        finally:
            core.SURFACE = previous


class ImageServerTests(unittest.TestCase):
    def test_json_rpc_lists_and_runs_image_tools(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "shot.png"
            _make_image(source)
            requests = [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "compress_image", "arguments": {"path": str(source), "max_side": 512}},
                },
            ]
            env = {**os.environ, "UE_CONTEXT_MONITOR_DATA": str(root / "data"), "PYTHONUTF8": "1"}
            proc = subprocess.run(
                [sys.executable, str(IMAGE_PLUGIN / "server" / "image_server.py")],
                input="".join(json.dumps(item) + "\n" for item in requests),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=60,
                env=env,
                cwd=str(IMAGE_PLUGIN),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            replies = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
            self.assertEqual(replies[0]["result"]["serverInfo"]["name"], "image-compressor")
            self.assertEqual([tool["name"] for tool in replies[1]["result"]["tools"]], ["compress_image", "open_image_original"])
            self.assertFalse(replies[2]["result"].get("isError"))
            self.assertEqual(replies[2]["result"]["structuredContent"]["output"]["width"], 512)


class ImageHookTests(unittest.TestCase):
    def test_hook_compresses_then_blocks_duplicate_and_resets_on_compact(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root / "hook-shot.png"
            _make_image(source)
            env = {**os.environ, "UE_CONTEXT_MONITOR_DATA": str(root / "data"), "PYTHONUTF8": "1"}
            event = {"session_id": "test-session", "tool_name": "view_image", "tool_input": {"path": str(source)}}

            def hook(action: str) -> dict | None:
                proc = subprocess.run(
                    [sys.executable, str(IMAGE_PLUGIN / "hooks" / "image_guard.py"), action],
                    input=json.dumps(event),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=60,
                    env=env,
                    cwd=str(IMAGE_PLUGIN),
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return json.loads(proc.stdout) if proc.stdout.strip() else None

            first = hook("pre-read")["hookSpecificOutput"]
            self.assertEqual(first["permissionDecision"], "allow")
            self.assertNotEqual(first["updatedInput"]["path"], str(source))
            second = hook("pre-read")["hookSpecificOutput"]
            self.assertEqual(second["permissionDecision"], "deny")
            hook("post-compact")
            third = hook("pre-read")["hookSpecificOutput"]
            self.assertEqual(third["permissionDecision"], "allow")


if __name__ == "__main__":
    unittest.main()
