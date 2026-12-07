# AnyVFX for Claude Code

The AnyVFX repository hosts its Claude Code marketplace. Use a current Claude Code release with
[`CLAUDE_PLUGIN_DATA` support](https://code.claude.com/docs/en/plugins/manifest-reference#environment-variables).
The repository's [skill](../SKILL.md) is also the installed plugin's workflow.

## Install and run

From a terminal, register the marketplace and install at user scope:

```text
claude plugin marketplace add gokayfem/anyvfx
claude plugin install anyvfx@anyvfx --scope user
```

Installation enables the plugin by default. If it was disabled, run
`claude plugin enable anyvfx@anyvfx --scope user`. Start Claude Code from the directory containing your project.
If it is already open, run `/reload-plugins` or start a new session. Enter:

```text
/anyvfx:anyvfx "input clips/reference.gif" "work/my effect"
```

The first path is a GIF on disk, relative to your project or absolute, or an HTTPS GIF URL. The second path is the
directory where AnyVFX will write its results. Quote paths with spaces. Each clip has its own folder. Ask to
resume a clip using its existing work folder and `source.gif`. Open `compare.html` and look at each pass with the
agent.

## First use and platform requirements

Setup fetches the versioned uv launcher and CPython from GitHub, Python packages from PyPI, and the Chromium
headless shell and supporting components from Playwright's CDN. It installs them under Claude Code's persistent
plugin data directory, with a separate runtime for each plugin version. Setup does not need a separate Python
install or a shader-skills checkout. Later runs use those local dependencies. Rendering uses an offline Chromium
context. A local GIF needs no network access after setup. An HTTPS input is downloaded only when requested.

- **macOS 14 or later, Apple silicon or Intel.** The launcher uses the system shell, curl, tar and shasum. Chromium must be
  able to use ANGLE/Metal. The published example measurements were made on Apple silicon.
- **Ubuntu 24.04 x64.** The launcher needs a POSIX shell, curl, tar and shasum. On a minimal Linux system,
  Chromium also needs [Playwright's OS libraries](https://playwright.dev/python/docs/browsers#install-system-dependencies).
  If Chromium reports missing libraries, use the versioned runtime's Python (under
  `<plugin data>/<version>/venv/bin/python`) to run `-m playwright install-deps chromium`. That OS-level command
  can require administrator access.
- **Windows 11 x64.** The launcher uses Windows PowerShell and `curl.exe`. Install Claude Code and its shell
  prerequisites. The skill uses `powershell.exe -NoProfile -ExecutionPolicy Bypass -File` with the bundled script.
  This sets execution policy for that process only. Organization policies can still prevent execution.
- **Rendering outside macOS** requests Chromium's software WebGL fallback. Clean-runner smoke tests exercise
  that fallback with a tiny clip. The four example shaders and their performance and error numbers were
  characterized on Apple silicon. Larger clips and other graphics configurations may behave differently.

## Optional tools

Ask Claude Code to enable AnyVFX's 60 fps capture, GLSL validation, or both. It runs the same setup command
with `--capture` for FFmpeg (from the pinned imageio-ffmpeg wheel), `--validate` for the Khronos
`glslangValidator` binary, or both flags. The plugin remembers these choices across upgrades. The shader library's
ordinary lint runs on every build. With the validator installed, builds also compile via glslang. Capture writes
`live.mp4` next to the comparison and keeps the existing workflow's motion-review limitations.

## Workflow parity

| Stage | Tools and outputs |
|---|---|
| Extract and scaffold | `new` writes the reference frames, analysis, editable shader and scene |
| Inspect, paint, fit and track | `probe`, `crop`, `grid`, `sheet`, `refit` and `track` measure colours, light map and motion |
| Build and measure | `build`, `go` and `render` bundle and render the shader with full-resolution and downsampled MAE |
| Compare and publish | `finish` generates the viewer and GIFs, while `baseline` and `beforeafter` record changes |
| Review motion | Review `compare.html` with a person and use optional `capture` for the 60 fps playback |

Keep the measured values and review limitations with the result, including when the clip was reviewed only in
stills. Re-render and review again after editing the shader.

## Update, migrate, or remove

To update from your terminal:

```text
claude plugin marketplace update anyvfx
claude plugin update anyvfx@anyvfx --scope user
```

To turn on automatic updates, open `/plugin`, go to **Marketplaces**, select **anyvfx**, and enable auto-update.
Run `/reload-plugins` when Claude Code reports an update, or start a new session. The updated plugin provisions its
new runtime when next invoked. Use the same project work folder to continue.

For migration, copy or move each existing clip folder out of the old AnyVFX checkout first, preserving
`source.gif`, `meta.json`, shader and scene sources, and any references or baseline files you need. Disable or
remove a separately installed AnyVFX skill so it does not compete with the namespaced plugin. Open Claude Code
in the new project, invoke the plugin on the copied folder, and rebuild it there. Once you have verified the
outputs and copied all work you need, the manual checkout, helper checkout and environment can be removed if
you no longer use them elsewhere.

To uninstall the user-scoped install, run `claude plugin uninstall anyvfx@anyvfx --scope user`. Claude Code can
remove its managed runtime with the plugin. Add `--keep-data` to retain the runtime cache. Separately, you can
remove the listing with `claude plugin marketplace remove anyvfx`. Your projects and their outputs are outside
both directories.

## Release checks

Keep `.claude-plugin/plugin.json` and the version on the first line of `plugin/runtime.lock` in sync. Bump the
plugin version for any changes to shipped tools, the workflow or dependencies so Claude Code installs a fresh
copy and runtime. The marketplace reads the version from the plugin manifest. The managed lock was generated
from the manual [requirements](../requirements.txt) using the command in its header. When changing the bundled
shader library, update `vendor/shader-skills/REVISION` and copy the entire shader skill folder, LICENSE and CREDITS
from that commit. The CI checks exercise the packaged tools from a separate directory.
