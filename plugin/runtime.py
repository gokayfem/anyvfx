"""Provision the versioned plugin runtime and dispatch the existing AnyVFX tools."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from urllib.request import urlopen
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
VENDOR = ROOT / "vendor" / "shader-skills"
BUNDLER = VENDOR / "skills" / "shader-art-coding" / "scripts" / "glsl_tools.py"
TOOLS = (
    "baseline", "beforeafter", "build", "build_viewer", "capture", "crop", "export", "finish",
    "fitmap", "go", "grid", "new", "probe", "refit", "render", "sheet", "track",
)
WINDOWS = sys.platform == "win32"
EXE = ".exe" if WINDOWS else ""


@contextmanager
def setup_lock(runtime):
    """Serialize provisioning and release the lock even when the installer exits early."""
    with (runtime / "setup.lock").open("a+b") as handle:
        if WINDOWS:
            import msvcrt

            # The region can extend beyond EOF. Retry because LK_LOCK has a short fixed timeout.
            for attempt in range(300):
                handle.seek(0)
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if attempt == 299:
                        raise
                    time.sleep(1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def run(args, env):
    subprocess.run([str(arg) for arg in args], env=env, check=True)


def runtime_env(runtime):
    env = {key: value for key, value in os.environ.items() if not key.startswith("UV_")}
    env.update(
        UV_PYTHON_INSTALL_DIR=str(runtime / "python"),
        UV_CACHE_DIR=str(runtime / "uv-cache"),
        PLAYWRIGHT_BROWSERS_PATH=str(runtime / "chromium"),
        SHADER_SKILLS=str(VENDOR),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
        PYTHONIOENCODING="utf-8",
    )
    for name in ("PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD", "IMAGEIO_FFMPEG_EXE", "ANYVFX_FFMPEG", "PYTHONPATH", "PYTHONHOME"):
        env.pop(name, None)
    return env


def install_validator(runtime, asset):
    version = asset["version"]
    platform, digest = asset["assets"][sys.platform]
    name = f"glslang-{version}-{platform}-release.zip"
    url = f"https://github.com/KhronosGroup/glslang/releases/download/{version}/{name}"
    destination = runtime / "bin"
    destination.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        archive = Path(tmp) / name
        with urlopen(url, timeout=60) as source, archive.open("wb") as target:
            shutil.copyfileobj(source, target)
        with archive.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != digest:
                raise ValueError(f"Checksum mismatch for {name}")
        # Upstream's Unix glslangValidator is a symlink to glslang. Install the executable under the name
        # the upstream shader-skills checker expects on every platform.
        exe = Path(tmp) / ("glslangValidator" + EXE)
        with ZipFile(archive) as release, release.open("bin/glslang" + EXE) as source, exe.open("wb") as target:
            shutil.copyfileobj(source, target)
        exe.chmod(0o755)
        exe.replace(destination / exe.name)


def setup(runtime, python, env, enable_capture=False, enable_validator=False):
    uv = runtime / ("uv" + EXE)
    ready = runtime / "ready"
    venv = runtime / "venv"
    optional = json.loads((HERE / "optional.json").read_text(encoding="utf-8"))
    capture_preference = runtime.parent / "enable-capture"
    validator_preference = runtime.parent / "enable-validator"
    with setup_lock(runtime):
        if not (ready.is_file() and python.is_file()):
            print("Setting up AnyVFX Python packages and Chromium…", flush=True)
            if not python.is_file():
                run([uv, "venv", "--no-config", "--python", sys.executable, venv], env)
            run([uv, "pip", "sync", "--quiet", "--no-config", "--only-binary", ":all:", "--python", python,
                 HERE / "requirements.lock"], env)
            run([python, "-I", "-B", "-X", "utf8", "-m", "playwright", "install", "--only-shell", "chromium"], env)
            ready.touch()
        if enable_capture or capture_preference.is_file():
            capture_ready = runtime / "capture-ready"
            if not capture_ready.is_file():
                run([uv, "pip", "install", "--quiet", "--no-config", "--only-binary", ":all:", "--no-deps", "--python",
                     python, optional["ffmpeg"]], env)
                capture_ready.touch()
            capture_preference.touch()
        if enable_validator or validator_preference.is_file():
            validator = runtime / "bin" / ("glslangValidator" + EXE)
            if not validator.is_file():
                install_validator(runtime, optional["glslang"])
            validator_preference.touch()


def work_folder(args, runtime):
    if not args or args[0].startswith("-"):
        raise ValueError("Pass the work folder as the first tool argument.")
    folder = Path(args[0]).resolve()
    if folder.is_relative_to(ROOT) or folder.is_relative_to(runtime.resolve().parent):
        raise ValueError("Choose a work folder outside the installed plugin and its data directory.")
    return str(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("command", choices=("setup", "search", *TOOLS))
    parser.add_argument("args", nargs=argparse.REMAINDER)
    options = parser.parse_args()
    runtime = options.runtime.resolve()
    command = options.command
    env = runtime_env(runtime)
    python = runtime / "venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    enable_capture = enable_validator = False
    if command == "setup":
        flags = argparse.ArgumentParser(prog="setup")
        flags.add_argument("--capture", action="store_true", help="install the managed FFmpeg binary")
        flags.add_argument("--validate", action="store_true", help="install the managed glslangValidator")
        args = flags.parse_args(options.args)
        enable_capture, enable_validator = args.capture, args.validate
    elif command != "search":
        options.args[0:1] = [work_folder(options.args, runtime)]
        if command == "capture" and not (runtime.parent / "enable-capture").is_file():
            raise ValueError("Run setup --capture with this launcher before generating a 60 fps video.")

    setup(runtime, python, env, enable_capture, enable_validator)
    if command == "setup":
        print(f"AnyVFX {runtime.name} is ready.")
        return
    env["PATH"] = str(runtime / "bin") + os.pathsep + env.get("PATH", os.defpath)
    if command == "search":
        run([python, "-I", "-B", "-X", "utf8", BUNDLER, "search", *options.args], env)
        return
    if command == "capture":
        ffmpeg = subprocess.check_output(
            [str(python), "-I", "-B", "-X", "utf8", "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
            env=env, encoding="utf-8",
        ).strip()
        env["ANYVFX_FFMPEG"] = ffmpeg
    # The tools add their own directory to sys.path after startup. Isolated mode also skips user site-packages.
    run([python, "-I", "-B", "-X", "utf8", ROOT / "tools" / f"{command}.py", *options.args], env)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except (OSError, ValueError) as error:
        sys.exit(f"AnyVFX: {error}")
