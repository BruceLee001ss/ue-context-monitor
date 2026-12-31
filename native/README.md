# UE 续航 — native desktop app

This folder builds the standalone **Qt Widgets** desktop app for UE 续航.
It is a real compiled-style desktop program: **no WebView, no Electron, no browser
`--app` window**. The UI is native Qt; the backend is the existing Python core.

## Run from source

Requirements: Windows 10/11, Python 3.11+ (recommended 3.12).

```powershell
python -m pip install -r native/requirements.txt
python native/run.py
```

Options:

```text
--minimized        start in the system tray
--version          print the native app version
--start-page N     internal/testing: 0 overview, 1 details, 2 settings
--smoke-test       internal/testing: show briefly and exit
--screenshot PATH  internal/testing: save a window grab before --smoke-test exits
```

## Controls

- System tray: **显示仪表盘 / 显示 Mini 悬浮条 / 开机自启 / 退出 UE 续航**
- Close button hides the window to tray; the app keeps polling slowly in the background.
- `Ctrl+Alt+U` shows the always-on-top Mini and minimizes the full window
  (Windows; the hotkey is isolated in `shell.py` for porting).
- Click the Mini to restore the window (the Mini hides itself); drag it
  anywhere; right-click it to hide. Minimizing the window also shows the Mini,
  and restoring from the taskbar hides it again.
- Hover the Mini to pull a detail sheet down from the fixed top bar (threshold,
  distance to threshold, compaction count, tool calls, first-token latency, UE
  MCP state). It stays inside the same card and corners, separated by an inset
  hairline, a soft fold shadow and a faint blue-grey surface. Near the bottom
  edge the bar stays put and the sheet opens upward instead. Move away to
  collapse. The logo uses the 1024 px source resampled to the current screen
  DPR instead of the old fixed 128 px bitmap.
- Launching a second copy only wakes the existing window (single instance).
- Image files can be dropped on the window or pasted with `Ctrl+V` (when the clipboard holds an image).
- Project menu: add an existing UE project, remove manual entries, or switch projects.
- Session menu: pin a Codex session or return to **跟随最新会话**.
- Window geometry, last project and per-project session pins are stored by Qt `QSettings`.

## Architecture

```text
server/ue_context_monitor.py          shared core (also used by the Codex plugin)
        │ direct import, one serialized worker thread
native/ue_survival/backend.py         BackendRunner + core accessors
        │ Qt signals
native/ue_survival/main_window.py     native window + pages + actions
native/ue_survival/mini_window.py     QPainter Mini widget
native/ue_survival/shell.py           tray, autostart, Win32 hotkey thread
```

The native app does not start an HTTP server. Only the Codex plugin still uses
its optional local dashboard server / MCP App path.

## Build portable Windows release

```powershell
python -m pip install -r native/requirements-build.txt
python native/build.py
```

Outputs:

- `dist/UE-Context-Monitor/UE-Context-Monitor.exe` — portable folder; no Python or browser required
- `dist/UE-Context-Monitor-<version>-windows-x64.zip`

`native/build.py` uses PyInstaller in one-folder mode (no startup extraction),
collects only the Qt modules used (Core, Gui, Widgets, Network, Svg), includes the
core and icons, excludes unused optional dependencies, and prunes unused Qt
plugins. The native app is unsigned; Windows SmartScreen may warn.

## Tests

```powershell
python -m unittest discover -s native/tests -v
python -m compileall -q native
```

The GUI smoke path is useful on a Windows desktop:

```powershell
python native/run.py --smoke-test --screenshot smoke.png --start-page 0
```

Packaged smoke (no Python needed):

```powershell
dist\UE-Context-Monitor\UE-Context-Monitor.exe --smoke-test --screenshot smoke.png
```

The test suite also covers the split Codex plugins: manifest/marketplace shape,
shared image-core parity, the filtered UE tool surface, the standalone image MCP
server, and the image hook's compress → duplicate-block → compact-reset cycle.

## Platform notes

- Windows is the tested target for 0.8.10.
- Qt, QSettings, tray, autostart helper and the core are portable. macOS/Linux
  packaging and a native global-hotkey adapter remain future work; on those
  platforms the hotkey is a no-op today.
- The Codex plugin remains optional. The native app reuses the core directly and
  does not require Codex to be running for manual projects.

See the repository root [README](../README.md) for the product overview, Codex
plugin notes and licenses.
