"""Exercise the installed payload from a project with spaces in its paths."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def smoke(plugin, data, project):
    source = project / "input clip.gif"
    frames = []
    for x in (16, 20):
        frame = Image.new("RGB", (64, 64), (35, 45, 70))
        ImageDraw.Draw(frame).rectangle((x, 16, x + 12, 28), fill=(226, 176, 115))
        frames.append(frame)
    frames[0].save(source, save_all=True, append_images=frames[1:], duration=30, loop=0)

    if sys.platform == "win32":
        launch = [
            "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(plugin / "plugin/run.ps1"),
        ]
    else:
        launch = ["sh", str(plugin / "plugin/run.sh")]

    def tool(*args, env=None):
        proc = subprocess.run(
            [*launch, str(data), *args], cwd=project, env=env, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
        )
        print(proc.stdout, end="", flush=True)
        proc.check_returncode()
        return proc.stdout

    def record_tree(folder):
        return {p.relative_to(folder): hashlib.sha256(p.read_bytes()).digest()
                for p in folder.rglob("*") if p.is_file()}

    # Poison legacy paths, so setup cannot pass by finding a sibling dependency or using old browsers.
    env = dict(os.environ, SHADER_SKILLS=str(project / "missing shader library"),
               PLAYWRIGHT_BROWSERS_PATH=str(project / "missing browsers"))
    before = record_tree(plugin)
    tool("setup", "--capture", "--validate", env=env)
    # Block proxy-aware downloads in the remaining commands.
    env.update(HTTPS_PROXY="http://127.0.0.1:1", HTTP_PROXY="http://127.0.0.1:1", NO_PROXY="")
    tool("search", "fbm", env=env)
    tool("new", "clip work", source.name, env=env)
    clip = project / "clip work"
    original = (clip / "shader.glsl").read_bytes()
    assert "K_BOX_DX" in tool("track", "clip work", "box:14,14,32,31", env=env)
    scene_metadata = clip / "scene/meta.json"
    metadata = json.loads(scene_metadata.read_text(encoding="utf-8"))
    metadata["lightmap"] = {"frame": 1, "rect": [0, 0, 64, 64], "nx": 3, "ny": 3}
    scene_metadata.write_text(json.dumps(metadata), encoding="utf-8")
    tool("refit", "clip work/scene", env=env)
    output = tool("finish", "clip work", env=env)
    assert "ALL MAE" in output
    version = (plugin / "plugin/runtime.lock").read_text().split()[0]
    validator = data / version / "bin" / ("glslangValidator.exe" if sys.platform == "win32" else "glslangValidator")
    subprocess.run([str(validator), "--version"], check=True)
    tool("baseline", "clip work", env=env)
    tool("beforeafter", "clip work", "1", env=env)
    tool("capture", "clip work", "1", env=env)

    for file in ("analysis/ANALYSIS.md", "scene/lightmap.glsl", "shader.out.glsl", "out/all.png",
                 "compare.gif", "compare.html", "live.mp4", "baseline/shader.glsl"):
        assert (clip / file).stat().st_size > 0, file
    assert (clip / "shader.glsl").read_bytes() == original
    assert before == record_tree(plugin), "Workflow changed the installed payload"


def export_package(destination):
    destination.mkdir()
    with subprocess.Popen(["git", "archive", "HEAD"], cwd=ROOT, stdout=subprocess.PIPE) as git:
        with tarfile.open(fileobj=git.stdout, mode="r|") as archive:
            archive.extractall(destination, filter="data")
        if git.wait():
            raise RuntimeError("git archive failed")


if __name__ == "__main__":
    with TemporaryDirectory(prefix="AnyVFX smoke ") as tmp:
        base = Path(tmp)
        if len(sys.argv) > 1:
            plugin = Path(sys.argv[1]).resolve()
        else:
            plugin = base / "Installed AnyVFX"
            export_package(plugin)
        project = base / "separate project"
        project.mkdir()
        data = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else base / "Plugin Data"
        smoke(plugin, data, project)
