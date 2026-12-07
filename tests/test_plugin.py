"""Verify that the marketplace can ship a self-contained AnyVFX plugin."""
import importlib.util
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("anyvfx_plugin_runtime", ROOT / "plugin/runtime.py")
runtime = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)


class PluginPackage(unittest.TestCase):
    def test_marketplace_and_runtime_version(self):
        manifest = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        [entry] = market["plugins"]
        self.assertEqual(entry["name"], manifest["name"])
        self.assertEqual((ROOT / entry["source"]).resolve(), ROOT)
        self.assertNotIn("version", entry, "The plugin manifest is the marketplace version source")
        self.assertEqual(manifest["skills"], ".")
        version, uv, python = (ROOT / "plugin/runtime.lock").read_text().splitlines()[0].split()
        self.assertEqual(version, manifest["version"])
        for value in (version, uv, python):
            self.assertRegex(value, r"^\d+\.\d+\.\d+$")

    def test_workflow_assets_and_dependencies(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(runtime.TOOLS, tuple(sorted(p.stem for p in (ROOT / "tools").glob("*.py")
                                                     if p.stem != "common")))
        self.assertLessEqual(set(re.findall(r"python tools/([a-z_]+)\.py", skill)), set(runtime.TOOLS))
        base = runtime.VENDOR / "skills/shader-art-coding"
        for path in (runtime.BUNDLER, base / "SKILL.md", base / "glsl/common.glsl",
                     base / "references/library-index.md", runtime.VENDOR / "LICENSE", runtime.VENDOR / "CREDITS.md",
                     ROOT / "template/shader.glsl", ROOT / "examples/04-foundry-waveform/scene/env.glsl"):
            self.assertGreater(path.stat().st_size, 0, path)
        revision = (runtime.VENDOR / "REVISION").read_text().strip()
        self.assertRegex(revision, r"^[0-9a-f]{40}$")
        pins = re.findall(r"^\w[\w-]*==[^\s]+", (ROOT / "requirements.txt").read_text(), re.M)
        locked = (ROOT / "plugin/requirements.lock").read_text().splitlines()
        self.assertLessEqual(set(pins), set(locked))

    def test_project_writes_stay_outside_plugin(self):
        with TemporaryDirectory(prefix="plugin test ") as directory:
            data = Path(directory) / "plugin data"
            for path in (ROOT / "examples", data / "other version" / "clip"):
                with self.assertRaisesRegex(ValueError, "outside"):
                    runtime.work_folder([str(path)], data / "1.0.0")
            folder = Path(directory) / "clip with spaces"
            self.assertEqual(runtime.work_folder([str(folder)], data / "1.0.0"), str(folder.resolve()))
