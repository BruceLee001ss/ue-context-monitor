# 0.8.10 — 2026-12-31

## Use the full window height

- Removed the trailing spacer from the three native pages. On Home the image-compression and token-trend cards now take the remaining height; Details and Settings share the extra height across their card groups. Card content stays top-aligned and keeps its minimum heights.
- At the default 1380×880 window, the empty strip below the Home cards drops from 123 px to the normal 24 px page margin; Details and Settings fill the same way.
- Small windows still scroll instead of squeezing cards (1120×720 shows vertical scrollbars).
- Refreshed `docs/screenshots/native-home.png`, `native-details.png` and `native-settings.png` with the 0.8.10 layout.
- Tests: 33 passing (added page-fill and small-window scroll regressions).
- Version scope: native app and UE 续航 plugin are **0.8.10**; image-compressor remains **0.8.4** and its cache and trusted hooks are untouched.

# 0.8.9 — 2026-12-31

## Windows Installer (MSI) compatibility installer

- Added a per-user `UE-Context-Monitor-<version>.msi` built with WiX Toolset 3.14.1 and the official Simplified Chinese WixUI wizard. It installs the native app, Codex integration scripts and both plugins with the same layout as the Setup EXE, creates Start Menu (app, install/repair Codex plugin, uninstall) and desktop shortcuts, and registers the app in Windows Apps & Features.
- Uninstall first runs `uninstall.ps1 -FromSetup -Quiet`: it removes Codex plugins and the `local-tools` marketplace only when they belong to the installed directory, removes the `UEContextMonitor` startup value, and preserves integrations owned by a source checkout or portable copy as well as local history and images.
- The MSI does not run Codex integration automatically during installation. The Start Menu **安装或修复 Codex 插件** shortcut runs the same installer with `-NoShortcut`.
- The MSI is a compatibility path for machines where security software blocks the unsigned Inno Setup installer. On a local machine running Huorong 6.0.12.0, the Setup EXE failed creating `%TEMP%\is-*.tmp` with Error 5 even after the tray was exited; the MSI installed and uninstalled successfully through Windows Installer. Both installers remain unsigned.
- `build_msi.py` builds the MSI. GitHub Actions downloads and verifies WiX 3.14.1, builds both installers, and silently smoke-tests MSI install, shortcuts, Apps & Features registration and uninstall. Tests: 31 passing (added MSI authoring checks).
- Version scope: native app and UE 续航 plugin are **0.8.9**; image-compressor remains **0.8.4** and its cache and trusted hooks are untouched.

# 0.8.8 — 2026-12-31

## Windows installer and uninstaller

- Added a real per-user Windows Setup EXE built with Inno Setup 6. It installs the native app under `%LOCALAPPDATA%\Programs\UE-Context-Monitor`, creates Start Menu and optional desktop shortcuts, registers the app in Windows Apps & Features, and optionally installs the Codex plugins.
- Added `uninstall.cmd` / `uninstall.ps1` for source installs and integrated the same cleanup into the Setup uninstaller: owned Codex plugins and `local-tools` marketplace, shortcuts, and the `UEContextMonitor` startup value are removed. Local history and images are preserved by default; `-RemoveUserData` removes them too.
- Upgrades now snapshot explicit per-plugin user-level `enabled` flags and restore them after `codex plugin add`. This keeps "UE 续航 only in UE projects" from being reset to global by an update.
- Plugins already installed at the manifest version are skipped, so upgrading the app or the UE plugin does not rewrite the image-compressor cache. The image plugin stays at 0.8.4 and its trusted hooks remain valid.
- The installer preserves a `local-tools` marketplace managed from another location (such as a source checkout) instead of taking it over. Setup reads that ownership at install and uninstall time.
- GitHub Actions now installs a pinned Inno Setup compiler, builds the Setup EXE, and attaches it to tagged releases. Tests: 28 passing (added installer state-helper coverage and installer input checks).
- Version scope: native app and UE 续航 plugin are **0.8.8**; image-compressor remains **0.8.4**.

# 0.8.7 — 2026-12-31

## Align the sidebar summary around one visual axis

- Reworked the single-card sidebar header: the card title sits on the left and the session picker on the right; tokens, metrics, image row and actions now share one left alignment.
- Moved the usage percentage to the right end of the threshold bar as a compact status badge. This removes the previous centered stack and keeps tokens as the primary metric.
- Kept the simplified one-card iPhone-style layout from 0.8.6; the bottom tab bar and separate cards stay removed.
- Version scope unchanged: native app and UE 续航 plugin are **0.8.7**; the image-compressor plugin remains **0.8.4** and its trusted hooks are untouched.

# 0.8.6 — 2026-12-31

## Simpler iPhone-style sidebar: one card, no tab bar

- Removed the compact sidebar's bottom tab bar and the separate handoff, image and trend cards. The sidebar is now one iOS-style summary card plus the app header.
- The single card keeps the essentials only: large token count, compact usage badge, threshold progress bar, latency/UE chips, three metrics, image-compression row, and a primary **生成交接摘要** button with a quiet **打开完整窗口** link.
- The usage chart and the other secondary views remain in the full dashboard. This keeps the sidebar glanceable instead of replicating the whole app.
- The native Qt app stays macOS-style; both surfaces keep the same app icon, blue/green palette, typography and action semantics.
- Version scope unchanged: native app and UE 续航 plugin are **0.8.6**; the image-compressor plugin remains **0.8.4** and its trusted hooks do not need re-approval.

# 0.8.5 — 2026-12-31

## iPhone-style Codex sidebar, continuous with the macOS-style app

- Reworked the compact MCP App sidebar into an iPhone-style companion dashboard: centered context summary, large token count, compact usage badge, threshold bar, grouped metrics, tappable handoff row, image card, compact trend card and a floating four-item tab bar (状态 / 走势 / 压图 / 完整).
- Removed the circular gauge from the first concept: the primary metric is tokens, not a percentage. The percentage is now a small status badge, while raw tokens and remaining budget stay front and center.
- Kept visual continuity with the native macOS-style app: same app icon, blue/green palette, typography, rounded cards, handoff/chart iconography and light grouped background. The native Qt app is unchanged.
- The compact sidebar now responds cleanly at desktop, tablet and phone widths (tested at 813, 400 and 360 CSS pixels) and uses the same live data and actions as the full dashboard, including a real token-history sparkline and estimated burn rate.
- Version scope: the native app and the UE 续航 plugin advance to **0.8.5**. The image-compressor plugin remains **0.8.4**, so its trusted `PreToolUse` / `PostCompact` hook content hash is unchanged and no re-trust is required.

# 0.8.4 — 2026-12-30

## Clean marketplace label + dedicated 图片压缩 icon

- Renamed the local Codex marketplace from `ue-context-monitor` to **`local-tools`**. The plugin rows now read `图片压缩 local-tools` and `UE 续航 local-tools` instead of putting the image plugin under a UE-named marketplace. Plugin IDs become `image-compressor@local-tools` and `ue-context-monitor@local-tools`.
- `install.ps1` now installs into `local-tools` and attempts to remove the legacy `ue-context-monitor` plugin registrations and marketplace entry. Docs explain how to update existing project-level config keys.
- Added a dedicated **图片压缩** icon: a green squircle with a white photo card, sun, hills and a dark-green compression-arrow badge. The UE 续航 plugin keeps the blue UE icon. Source generator: `plugins/image-compressor/assets/make_icon.py`.
- Corrected the Desktop hook-trust guidance: `Settings → Hooks` / **Review hooks** in the desktop app; `/hooks` is the CLI command. The installers and README now say the same.
- Tests: 24 passing (added a marketplace-name assertion and an icon uniqueness check).

# 0.8.3 — 2026-12-30

## GitHub Actions packaging fix

- Fixed the CI-only PyInstaller failure from v0.8.2: excluding the top-level `backports` namespace conflicted with PyInstaller's setuptools hook (`Target module "backports" already imported as ExcludedModule`). The exclusion was removed; `backports` is still pruned from the finished bundle.
- Verified locally with the CI-equivalent toolchain (`PyInstaller 6.22.3`, `setuptools 84.2.1`, `PyInstaller-hooks-contrib 2026.11`): the portable build completes and the packaged app smoke test passes.
- Added 4 offscreen Mini geometry regression tests (downward expansion, fixed top edge, bottom-edge upward fallback, collapse). The suite now has 23 passing tests.
- v0.8.3 is the first GitHub Actions release; the v0.8.2 tag's workflow failed before creating a Release.

# 0.8.2 — 2026-12-30

## Composition estimate: stop counting duplicated internal state metadata

- Fixed the Details composition card inflating `指令与状态` by treating Codex `world_state` snapshots as if they were prompt text. These records are internal bookkeeping (host skill fingerprints, approved command prefixes, model catalog hashes, etc.) and are no longer included in the character estimate.
- Temporary instructions are now reset at compaction along with the other conversation counters. `base_instructions` remain counted, plus any developer/status messages and the compaction summary after the latest compaction.
- Added `instructionBreakdown` (`baseInstructions` / `developerMessages`) to the composition payload and show it under the native Details card and in the browser dashboard footnote.
- Verified against the active sessions: MCP `指令与状态` drops from **143,026** characters (82.7%) to **22,103** (42.4%); MyProject4 drops from **291,027** (73.5%) to **18,141** (14.8%). This corrects the estimate without changing actual model tokens (MCP remains 41,887 / 258,400 = **16.2%**).
- Tests: added regression coverage for `world_state` metadata exclusion, compaction reset and instruction breakdown. `python -m unittest discover -s native/tests` now runs 19 tests.

# 0.8.1 — 2026-12-30

## Codex integration split: 图片压缩 + UE 续航

- Split the optional Codex integration into two independently togglable plugins in the same `ue-context-monitor` marketplace:
  - **图片压缩** (`image-compressor`): standalone MCP server exposing `compress_image` and `open_image_original`, plus its own `PreToolUse` / `PostCompact` hook, skill and icons. The plugin folder is self-contained.
  - **UE 续航** (`ue-context-monitor`): keeps project/session context monitoring, dashboard, threshold, log digest, EngineWire budget, MCP health and handoff tools. Its manifest no longer declares hooks and its folder is self-contained.
- The UE MCP server runs with `UE_CONTEXT_MONITOR_SURFACE=ue`, which lists 11 UE tools and hides `ue_compress_image` / `ue_open_image` from the model. Those two handlers stay callable internally so the legacy MCP App dashboard's image card continues to work; the native app still calls them through the shared core.
- Extracted image compression, original-image opening and hook-ledger storage into `server/image_core.py`. The native app, legacy UE server and image plugin share the implementation; both plugins carry byte-identical copies and the test suite enforces that.
- Both plugins now live under `plugins/<name>/` with their own manifests, skills and required server files. Codex no longer caches the repo's `.git`, `dist`, docs or native app: the UE plugin cache dropped from 122.0 MB to 1.0 MB and the image plugin cache is 0.44 MB.
- `install.ps1` now installs both plugins and prefers the native `UE-Context-Monitor.exe` when creating the desktop shortcut (legacy browser fallback kept). `UE 续航.cmd` also prefers the native executable.
- Documented per-project activation: install both, optionally disable the UE plugin at user level, and set `[plugins."ue-context-monitor@ue-context-monitor"] enabled = true` in a trusted UE project's `.codex/config.toml`. The image plugin can stay globally enabled.
- Tests: added split-plugin coverage for manifests, shared-module parity, image compression, the model-facing UE tool surface, the image MCP server protocol, and the image hook (compress → block duplicate → reset after compact). `python -m unittest discover -s native/tests` now runs 17 tests. An isolated `CODEX_HOME` install via `install.ps1` completed for both plugins and produced only self-contained plugin folders.
- Release hygiene: `build_release.py` now excludes PyInstaller's ignored `build/` intermediates and internal `docs/superpowers` mockups, and validates both plugin folders plus shared-module parity. The source archive drops from 15.2 MB to 2.18 MB.
- Codex loading was verified with the bundled CLI: `image-compressor@ue-context-monitor` and `ue-context-monitor@ue-context-monitor` install side by side; a project-level `enabled = true` overrides user-level `enabled = false`. The new image hook still needs the normal `/hooks` trust approval inside Codex after a full restart.

# 0.7.3 — 2026-12-30

## Mini dropdown polish: fixed bar, attached details sheet

- Hovering the Mini now anchors the top status bar in place and pulls the details **downward** (96 → 244 logical px, 170 ms OutCubic). Previously the whole window jumped up by 128 px and the details looked like one continuous enlarged card.
- The dropdown remains part of the same outer card, border and rounded corners (not two floating cards). A 1 px inset hairline at the fold, an 11 px soft fold shadow and a faint blue-grey details surface separate the menu section from the white token summary. The pill now shows a small down-chevron next to `悬停看详情`; when open the hint reads `点击恢复主窗口`.
- Added a small `会话详情` header with a blue live dot; the six metrics stay in a compact 2×3 grid.
- The new default placement leaves room below for the dropdown. If the Mini is dragged near the bottom edge, the pill is kept fixed and the same attached sheet opens upward as a fallback instead of being clipped. The remembered position remains the collapsed top-left; drag/save logic understands both directions.
- Verified with real cursor movement at 150% DPI: collapsed geometry `(2141, 471, 408, 96)` → expanded `(2141, 471, 408, 244)` → collapsed `(2141, 471, 408, 96)`; top-left never moves. Bottom-edge fallback: window `(80, 1143, 408, 244)`, pill anchor unchanged at screen y=1291, inside the 1392px work area.

# 0.7.2 — 2026-12-30

## Mini hover details + crisp high-DPI logo

- The native Mini pill is no longer a static compact card. Hovering expands it (170 ms eased animation, growing upward near the bottom of the screen and clamped to the work area) to show: auto-compaction threshold, distance to threshold, compaction count, tool calls, first-token latency, and UE MCP state (name / online / latency / checking / offline). The hint text reads `悬停看详情` when collapsed and `点击恢复主窗口` when expanded.
- Collapsed height is now 96 logical px and expanded height is 224 logical px (width 408). Clicking still restores the main window; dragging works in both states, and the remembered position is the collapsed top-left.
- Logo rendering switched from a fixed 40×40 downscale of `icon-128.png` to the 1024px `icon.png` source, resampled to `40 × devicePixelRatio` and marked with the pixmap DPR so it renders crisply at 150%/200% display scaling.
- Verified with real cursor movement: hover → height 96→224 and detail screenshot; leave → 224→96; Qt window size in the packaged app followed the same behavior.

# 0.7.1 — 2026-12-30

## Mini mode now replaces the full window

- `Ctrl+Alt+U`, the tray's **显示 Mini 悬浮条**, and the in-app Mini button now minimize the main window when it is open, so the Mini actually replaces the full window instead of floating on top of it.
- Clicking the Mini restores the full window and hides the Mini. Restoring the window from the taskbar hides the Mini automatically; minimizing the window shows the Mini (existing behavior).
- Polling treats a minimized window with no visible Mini as inactive, so background refresh stays at the 15-second cadence rather than the visible 2-second cadence.
- Verified with a timed Qt event-loop test: `show_mini` → main minimized + Mini visible; taskbar restore → Mini hidden; minimize main → Mini visible; `show_main` → window normal + Mini hidden.

# 0.7.0 — 2026-12-30

## Native desktop app (Qt Widgets + PySide6, no WebView)

This is the first release where UE 续航 is a real native desktop app instead of a browser/WebView window.

- New `native/ue_survival/` app using **Qt Widgets** (PySide6 6.11, Qt 6.11) with a real native window and controls. No HTML, WebView, Electron, Edge/Chrome app mode, or embedded browser is used for the desktop app. The Qt/Python core is cross-platform; Windows is the verified target for this release.
- The native app reuses `server/ue_context_monitor.py` directly in a serialized worker thread (no localhost HTTP bridge): Codex session parsing, token/context calculations, compaction history, composition, MCP health, thresholds, EngineWire budget and image compression all come from the existing core.
- **Overview** page: token usage, percentage, threshold bar, remaining / until-threshold / ETA from the recent burn rate, first-token chip, clickable MCP health chip, image/hook summary, and a native-painted token history chart with threshold + compaction markers.
- **Details** page: context composition with native stacked bar and legend, session/tool/timing stats, warnings/errors, data-source note.
- **Settings** page: auto-compaction threshold editor, EngineWire budget apply/revert, native app notes and auto-start control.
- Project menu (add via native folder chooser, remove manual registration, manual marker), per-project session pinning with `跟随最新会话`, handoff prompt dialog with copy button, image compression via file picker / drag-and-drop / Ctrl+V clipboard image, and MCP health re-check.
- Native system tray, close-to-tray, global `Ctrl+Alt+U` (Win32 thread-local `RegisterHotKey` + Qt queued signal), always-on-top **Mini** widget (Qt painted), single-instance wake, logon auto-start (HKCU Run on Windows; macOS LaunchAgent / Linux XDG entries are implemented for future ports), window geometry persistence, and last-project / session-pin persistence in QSettings.
- Independent packaging: `native/build.py` builds a portable onedir app with PyInstaller. `UE-Context-Monitor.exe` bundles Python, Qt Widgets/Gui/Core/Network/Svg, Pillow and the core; no Python or browser install is needed on the target machine. Unused transitive packages (numpy, cryptography, tkinter, Qt Qml/Quick/Pdf/OpenGL, etc.) and unused Qt plugins are excluded; the finished bundle is **82.4 MB** in the folder and **34.5 MB** as a zip. Release assets include MIT license, README and third-party notices.
- Runtime/resource trim: the native UI refreshes only the page currently visible; project/session rebuilds are signature-gated; `load_dashboard` no longer scans the project database twice per poll; hidden windows poll every 15 s instead of every 2 s; Mini is only repainted while visible; unused imports/dead helpers were removed (6 logic unit tests pass, pyflakes clean).
- Platform-specific source files are isolated in `native/ue_survival/shell.py`; hotkey is Windows-only in this release. The Qt UI, tray, QSettings state and core are portable. The Codex plugin and its MCP-App browser UI remain in the repo for Codex integration; the native app does not require that plugin.
- Known limits: the native app currently covers the main dashboard workflows above; Codex-specific extras such as `ue_digest_log`, hook trust diagnostics and sending prompts directly into a Codex thread remain in the plugin. Plugin-level actions are still globally exposed by Codex when the plugin is enabled; splitting image compression from UE context is planned separately.
- Verified (source + packaged on Windows x64): all three pages with real Codex sessions, project switch MCP ↔ MyProject4, session switch '好好对照图…' → '你好' → follow latest, settings buttons, image compression tool + result dialog, handoff dialog, tray/mini/hotkey (`Ctrl+Alt+U`), close-to-tray, second-instance wake, auto-start enable/read/disable (left off), and packaged smoke screenshot. The pruned packaged bundle was re-tested after removing unused dependencies.

# 0.6.0 — 2026-12-30

## Standalone desktop shell: tray, global hotkey, auto-start, window memory

- Windows tray shell via `dashboard_server.py --tray`: pystray icon with menu `显示仪表盘`, `显示 Mini 悬浮条  Ctrl+Alt+U`, `开机自启` (checked, toggles HKCU Run value `UEContextMonitor`), and `退出 UE 续航` (closes UE windows and stops the local server). Missing tray deps fail open: the dashboard server still runs. Tray errors go to `~/.codex/ue-context-monitor/tray.log`.
- Global hotkey `Ctrl+Alt+U` registers with Win32 `RegisterHotKey` in a background thread and opens/focuses the always-on-top Mini widget for the current project. Hotkey and tray are stopped together on exit.
- Logon auto-start is per-user HKCU `Software\Microsoft\Windows\CurrentVersion\Run`, no admin needed; it stores `"<pythonw>" "<plugin>\server\dashboard_server.py" --tray --no-browser` so only the tray/server starts silently at logon. New `server/startup.py`.
- Window position/size memory: new `window_state.json` stores the main app window rect while visible (>=600x400, watcher every 1.5 s); opening a new window restores that rect on the current virtual screen (clamped, minimum 640x400). Single-instance still focuses an existing app window instead of spawning another. Browser tabs with the same page title are not treated as app windows.
- Installer/runtime: `install.ps1` installs/verifies `pystray` and creates the desktop shortcut with `--tray`; `UE 续航.cmd` also launches with `--tray`; README documents the shell. `server/windowing.py` gains rect/move/close helpers; `server/tray_app.py` is the tray/hotkey controller.
- No new MCP tools in this release. A full Codex restart is recommended after upgrading so the 0.6.0 server files are loaded.
- Verified: Python/installer syntax; pystray/hotkey smoke; real `pythonw dashboard_server.py --tray --no-browser` process (`/api/ping` 0.6.0, no tray errors); simulated `Ctrl+Alt+U` opened the Mini for the current MCP project; an Edge app window was moved to 170,150 / 1000x700, saved by the watcher, closed, reopened and restored to the same rect; HKCU auto-start write/read/delete (left off); tray quit closes only app-mode windows and the Mini, never ordinary browser tabs showing the dashboard.

# 0.5.8 — 2026-12-30

## Project management polish + actionable MCP health

- Add-project dialog now has a `选择文件夹…` button that calls new tool `ue_pick_project_folder` (native tkinter folder chooser, `initial` directory, cancel returns empty). Picked path fills the input; clicking 添加 still validates .uproject via `ue_add_project`.
- New `ue_remove_project(path)` tool + menu footer `－ 移除这个手动项目：<name>` shown only when current project is manual. Removal only deletes the manual projects.json entry; never deletes files or Codex-recent discovered projects. After removal the UI switches to the next remaining project.
- Project menu rows show a `手动` tag for manually added projects.
- `EngineWire 未连接` / `MCP` chips (full + compact) are now buttons: click runs `ue_mcp_health` with force refresh, disables while checking, updates chip online/offline + latency + tool count, and shows a result toast (e.g. `UE 工具仍未连接 · 连不上（端口没有监听）`). Title says 点击可重新检测.
- Tests: MCP click toast/title/class flow; add temp project -> `手动` tag -> remove -> switch back (no files removed); browse click with Playwright route stub fills input; mocked tkinter pick returns selected path/cancel empty. JS/Python syntax + no console errors.
# 0.5.7 — 2026-12-30

## Codex session switcher

- New session control: top-bar `会话 · <title> ▾` in the full window, and the compact sidebar subtitle (`本会话 · 01:55 开始 …`) is now a clickable session button. Both open one shared session menu.
- Session menu shows up to 8 recent Codex sessions for the current project: title, model, reasoning effort, updated time, ✓ active. When pinned, a footer `跟随最新会话` clears the pin.
- Backend: `build_status(project_path, session_id=None)` selects a specific thread (30 candidates / 100 DB fallback), `recentSessions` has active flags, response has `selectedSessionId`. Unknown id returns `session_not_found`. `ue_context_status` / `ue_show_dashboard` schemas accept optional `session_id`; `/api/status?session_id=` works.
- JS refresh passes the pinned `session_id`; session_not_found clears the pin (and localStorage memory), toasts, and falls back to latest. Switching project / add-project / pending_project resets the session.
- Chosen session is remembered per project in localStorage and restored on reload; if it no longer exists it falls back to latest.
- Tests (MyProject4, 3 sessions): latest 好好对照图… 39,756 → 你好 129,107 → 跟随最新 39,756. Compact menu and switching work; detailSub changes 00:42→20:44; no console errors.
# 0.5.6 — 2026-12-30

## Project manager + single-instance standalone window

- Replaced the native project <select> with a custom popover menu: checkmark for current project, name + path rows, footer `＋ 添加已有项目…`.
- New `ue_add_project(path)` tool: validates the chosen existing UE project root (must contain `.uproject`; accepts a `.uproject` file path too), stores it in `~/.codex/ue-context-monitor/projects.json`, merges manual entries at the front of `list_recent_projects`, and is immediately selectable.
- Add-project dialog (paste the project root path) in the top project bar. After adding, the UI switches to it; for a project with no Codex session it shows guidance: `还没有 Codex 会话 · 在 Codex 打开此目录并说「打开 UE 仪表盘」`.
- Single-instance standalone: `dashboard_server.open_window()` now focuses existing dashboard windows via `windowing.restore_dashboard_windows()` instead of spawning another Edge app window. If the running server gets a new `--project`, it writes `pending_project.json`; `/api/pending_project` is consumed by the standalone page (2s poll) and switches the visible project. (Windows from before this change are not auto-closed.)
- `实时` live pill's green dot now has a breathing pulse animation (disabled under prefers-reduced-motion).
- Shortened dropzone hint to `点击 / 拖入 / Ctrl+V` to avoid wrapping; Escape now also closes the project menu.
- Tests: menu MCP ↔ MyProject4 (39,756 ↔ 41,887), add temp UCMTestProject (valid persisted; cleaned), no-session guidance, pending_project auto-switch, open_window single-instance monkeypatch (restore=1, Popen=0), existing JS/Python syntax.
# 0.5.5 — 2026-12-30

## Compact sidebar polish, robust UI resource, clearer handoff prompt

- ETA display is now adaptive: <60 分钟 → 分钟；<24h → 小时；<30 天 → 天；更久 → `很久`. The 2,521-minute screenshot value now reads `≈ 1.8 天`.
- Overview subtitle and compact subtitle append `已压缩 N 次` when compaction happened; hover title shows last compaction time + before→after.
- Compact sidebar image row gets a small `压图…` button (hidden existing #fileInput → same processFile / image result dialog); 0 images still allows pressing it. No dropzone, Hook counters, or previews were added.
- `read_dashboard_html()` now falls back to the newest `server/dashboard.html` found under `~/.codex/plugins/cache/ue-context-monitor/ue-context-monitor/*/` when its own adjacent file is missing — survives Codex clearing old version cache dirs with stale MCP server processes (the root cause of the 未能显示 UE 续航 error).
- `ue_handoff_prompt` template tightened: only current-dialogue facts; do not call tools/read files/run commands; latest confirmed decisions win; use absolute paths; keep tool/command arguments and original error text; distinguish verified vs unverified; include user constraints; output Chinese bullets ≤1000 chars, no preamble; no file modifications.
- Verified via Playwright: main ETA `≈ 1.8 天`, compact subtitle `本会话 · 01:55 开始 · 已压缩 1 次`, compact `压图…` opens file chooser → compression result dialog (44KB→10KB). JS syntax OK.
- Double-click-free image input: drop an image anywhere on the page (including the compact card) or Ctrl+V an image from the clipboard → same processFile → compression result dialog. Compact hint `或拖入 / Ctrl+V`; full dropzone text mentions paste; drag highlight. Playwright verified paste and drop both open imageDialog.
# 0.5.4 — 2026-12-30

## Fix misleading context trend after long idle + compaction

- Root cause: history had 82 samples spanning 12-29 01:55 → 12-30 14:27, with a 35-hour idle gap. The chart used real elapsed time as x, crushing the actual 1.3h accrual into the left edge; the 4 intermediate HH:MM ticks wrapped across midnight (20:11, 05:19). After a compaction (168,398 → 28,073 → 36,534), the burn-rate window included the drop, so ETA showed `—`.
- Chart now uses sample-index x-axis (equal spacing per sample) and dates on ticks/range; header says `按采样点`; tooltip explains idle gaps no longer flatten the curve. Tick labels now 01:55 / 02:07 / 02:25 / 02:55 / 12-30 14:27.
- Added a dashed `压缩` marker at the first sample after the last compaction (from status.compaction.lastAt). Removed the previous forecast line: its endpoint x equalled the last sample x, so it had zero length.
- computeBurn(history, usage, compactedAt) now ignores points at/before last compaction when the window crosses it; falls back to post-compaction points. ETA recovers to `≈ 9 分钟`; caption reads `按压缩后 1 分钟 +15,837 tokens/分钟`.
- Detail range/jump clock labels also date-aware; compact sidebar ETA uses the same fixed burn.
- Version 0.5.4.

# 0.5.3 — 2026-12-30

## Compact MCP App sidebar

- When `window.parent !== window` (Codex MCP App), the full three-page shell is hidden and a new #compact one-screen summary is shown instead — no tabs, project picker, image drop, trend chart, settings or detail rows.
- Compact card: project chip + live pill; 上下文续航 with tokens / pct; progress bar + threshold tick; 剩余 / 距阈值 / ETA; 首 token + EngineWire chips; one-line warning (when present); image line; 更新于; buttons 生成交接摘要 and 打开完整窗口.
- Standalone window keeps the full three-page app. Compact mode is chosen by host context (`standalone=false`), not by viewport width. Sidebar data reuses the same status payload / computeBurn / chips.
- Sidebar empty/no-session state handled. Verified with a host stub: iframe at 520x860 → standalone=false, compact visible, window hidden, panel 387 high, no horizontal overflow or console errors.
- Fixed duplicate id `compFoot`: image result dialog now uses `imgCompFoot`, so its footer text no longer overwrites the context-composition footnote.
- Version 0.5.3.

# 0.5.2 — 2026-12-30

## Typography / spacing refinements (from reference layout)

- Sidebar widened 206→224, nav 14px / 35px high, brand icon 52px; active item now white raised card with blue icon & shadow. Section label becomes "工作区"; footer is a soft card with green status dot.
- Project bar drops the "项目" text; select 15px / 36px high; path 12px. Page h1 34px with inline sub; "实时" becomes a soft green pill; overview gets "更新于 HH:MM:SS".
- Hero: number 106px, pct 62px, h2 20px, metric value 32px with vertical dividers, taller chips; images card 372px; mini chart grows to 110px and now draws 5 local-time x ticks and a dashed forecast segment from the current point to the threshold line. Unit is "tokens/分钟".
- Settings rows slightly larger for consistency (icon 34, title 17, 12.5px description).
- Responsive rechecked at 1440/1100/760/560; no horizontal overflow / no console errors. (1440 page heights: home 638, detail 590, settings 527.)
- No data/feature changes.

# 0.5.1 — 2026-12-30

## Settings page + sidebar polish (SayAll-inspired)

- Sidebar selected item now uses a soft blue tint with blue text/icon instead of neutral gray.
- Settings page regrouped into section labels (`上下文` / `规则说明`) with a single grouped card: icon tile (32px rounded square) + title + description + right-side status/action.
- EngineWire budget and auto-compact threshold now share one grouped card with hairline divider. EngineWire state rendered as pill: green `已生效`, amber for not-yet-live/pending restart, gray for custom/error. Threshold value enlarged at right.
- "省上下文规则在做什么" card now lives under the `规则说明` section label.
- All ids/logic kept: budget apply/revert, threshold edit + quick 60/70% buttons, more diagnostics, image flow.
- Verified at 1440x900: settings rows 2, pageH 522, no overflow / console errors; version 0.5.1.

# 0.5.0 — 2026-12-30

## macOS-style three-page dashboard

- New shell: macOS-style window with sidebar 首页 / 详情 / 设置. Project picker moved out of the 206px sidebar to a roomy top project bar (项目 [MCP ▾] D:\Project\...; select font 13px, height 30). Sidebar keeps brand/nav only.
- 首页: battery-style hero (163,251 / 63.2% / threshold mark / 剩余 / 距阈值 / ≈9 分钟 by last-15-min slope), TTFT and EngineWire online/latency chips in the hero head, 336px image-compression card (drag/click, 16张·3.97MB·偏大, Hook status, repeated-view counters), and a mini context-trend sparkline. The 上下文构成 card and full trend chart are gone from home.
- 详情: 上下文构成 as the top hero, 4 categories estimated from real session text volume (not official token attribution): 工具输出 226,462 (47.5%), 工具调用与代码 144,845 (30.4%), 指令与状态 96,182 (20.2%), 对话与推理 8,965 (1.9%); total 476,454 chars; images (16, 3.97MB) explicitly excluded; warnings (#alerts) moved here; status rows and top-3 sample jumps below.
- 设置: EngineWire budget card, threshold card with one-click 60/70% quick rows when unset, “rules in practice” explainer. All old dialogs kept: 更多诊断 via btnDetail, threshold edit dialog, new image-result dialog with copy/view-original/send-to-Codex. Mini widget + MCP App mode actions preserved.
- SessionTracker composition: character counts for toolOutput / toolCall / instructions (base + developer + world_state) / dialogue + reasoning summary; compaction resets body counters and counts the summary in dialogue. build_status now exposes `composition`; fields: estimated, basis=characters, totalChars, top, groups[{id,label,chars,share}], note, afterCompaction.
- Responsive: <=1100px sidebar becomes a top bar, cards stack; <=680px hero shrinks / metrics stack. Tested 1440/1000/760/560: no horizontal overflow; 1440 home page 598px; details 590; settings 475. No console errors.
- Interactions tested: project switch MCP↔MyProject4, nav pages, alert pill→详情, More dialog, threshold dialog, image upload → compression dialog (44KB→10KB, -76.5%), EngineWire budget state with MCP offline.
- Backups: old dashboard kept at workspace root `ue-context-monitor-dashboard-v0.4.0-backup.html`.

# 0.4.0 — 2026-12-30

## EngineWire context-budget button + tool

- New `ue_enginewire_budget` MCP tool: action `status` | `apply` | `revert`; project-scoped; refuses to overwrite a custom `NativeMCPInstructions`; revert removes only UE 续航's exact line (extra content -> manual).
- Dashboard: new row `EngineWire 上下文预算` under UE 工具连接. Shows 未启用 / 已写入·重启 UE 后生效 / 已写入·下次开 UE 生效 / 已生效 / 已有自定义说明，不覆盖. Button toggles 优化 ↔ 撤销.
- `probe_mcp` now records `instructionsChars` and `hasContextBudget` from initialize; status has mcp.hasContextBudget + top-level enginewireBudget. UI shows 已生效 only when the live EngineWire instructions contain the marker.
- build_status includes enginewireBudget; status_text adds a short budget line; SKILL mentions the tool; README/docs updated.
- Verified: real project applied/1181; temp fixture missing→apply→applied→revert; custom protection; no EngineWire section rejected; JS syntax OK.

# 0.3.3 — 2026-12-29

## EngineWire context-budget verification script

- Added server/verify_enginewire_context.py: reads project DefaultGame.ini, calls EngineWire initialize, checks instructions for the budget marker (and reports appended char count), lists gateway tools, optionally runs a tiny search (limit 4 / maxBytes 4096).
- Clear failure output when UE/EngineWire (port 3000) is not running.
- README: how to verify and expected PASS output.

# 0.3.2 — 2026-12-29

## EngineWire gateway context budget

- Read EngineWire 0.6.0 MCP instructions/source: one `unreal` gateway tool; search defaults limit 12 / up to 24,576 bytes, describe default 20 rows; search/describe/execute rows carry nextCall and signature+executeCall.
- Measured the current session's 126 enginewire.unreal calls: 736,272 chars ≈184k tokens. 86 executes = 558k chars; 4x inspect.query_object lookup=list limit100 ≈60k each; 4x control_actor.list limit100 ≈57k each; summary:true was 2,216 chars (~25x smaller). No search call used maxBytes.
- Wrote project-specific `NativeMCPInstructions` (1,181 chars) to D:\Project\UE5\MCP\Config\DefaultGame.ini (backup in workspace). Applies on next UE restart; source confirms it is appended after ServerInfo instructions.
- SKILL.md adds EngineWire gateway budget rules (limit/maxBytes, filters, skip describe when signature+executeCall, summary for actor lists, prefer actor-specific lookup, reuse results, no blind paging).
- Our initialize instructions also mention EngineWire limit/maxBytes/summary budget.
- Docs: docs/enginewire-context-budget.md contains data, rules, revert/other-project notes.

# 0.3.1 — 2026-12-29

## First-token hint + context hygiene rules

- TTFT tile subline now shows reasoning effort (current: 整轮 29.3 分钟 · xhigh).
- When last TTFT is ≥30s the ? tooltip explains the measured value + reasoning effort and suggests lowering reasoning effort for routine iteration or using a handoff + fresh conversation. (Current: 93.1s, xhigh.)
- SKILL adds context-hygiene rules: do not re-read unchanged files, use rg -n line windows, trust ue_digest_log, reuse established facts, mention reasoning/context when TTFT is large.

# 0.3.0 — 2026-12-29

## ue_digest_log — compress UE logs before they enter context

- New MCP tool `ue_digest_log(path, max_errors=6, include_warnings=false, max_chars=6000)`.
- Local read (≤64MB full; larger files read head 16MB + tail 48MB with a note), timestamp/frame/LogXxx/severity prefix stripping, unique error grouping (normalizes addresses/numbers), count, first/last line, first/last timestamp, example, stack context (4 lines max) and short tail.
- Sorting: fatal → error → warning, then count desc; omitted group/line counts reported. Text output capped by max_chars; structuredContent has groups/tail/counts.
- Warning-only lines are classified before compiler-code patterns (warning C4996 is warning, not error); zero-summary lines (0 errors / no errors) ignored.
- Prefilter uses cheap substring checks (70MB / 1.77M lines: 21.9s → 2.76s after two optimizations).
- Skill + initialize instructions now say: before reading a large UBT/Live Coding/Editor/crash log, call ue_digest_log first.
- README: usage and details for the tool.

# 0.2.23 — 2026-12-29

## Stop text-selection drag ghosts across the UI

- After the logo became pointer-events:none, dragging there fell through to the headline and started a text-selection drag (Edge's 松开鼠标以搜索文本 popup + translucent drag ghost).
- The page chrome is now non-selectable by default (html/body user-select:none). Inputs, .mono paths, .code values, .pathbox and .dialogbody explicitly restore user-select:text so copy workflows still work.
- Added a capture-phase document dragstart preventDefault as a safety net.
- Verified with real pointer drags on the logo and headline: selection empty, dragstart count 0; body/h1 user-select none, projectPath/dialog text.

# 0.2.22 — 2026-12-29

## App logo is no longer draggable

- Fix: HTML <img> is draggable by default, so grabbing the big UE logo produced a drag ghost. The appicon now has draggable="false" and CSS -webkit-user-drag:none / pointer-events:none / user-select:none.
- Verified with a real pointer drag: dragstart count 0, draggable false.

# 0.2.21 — 2026-12-29

## Hook health is now visible

- Added a Hook status indicator to the image-compression ledger line: green `Hook 已生效 · 已见 N 张` when the hook state has any seen/compressed/blocked activity.
- With embedded images but an empty ledger (current state: 16 images, seen=compressed=blocked=0), it shows amber `Hook 未见触发 · 可能未信任`. The ? explains both causes: no view_image call yet, or Hooks not trusted in Codex Settings → Hooks / /hooks.
- No images → neutral `Hook 尚无记录` (not an alarm).
- The same hint is appended to the ue_context_status text summary when images exist but hook activity is absent.

# 0.2.20 — 2026-12-29

## A quieter, less "AI-dashboard" look

- Removed the blue radial glow behind the page; background is now flat system gray.
- App icon blue glow → small neutral shadow.
- Cards: 26px → 18px radius, heavy 34px shadow → 1px border + tiny shadow; alert 18 → 14.
- Primary button: blue gradient pill → flat #007AFF rounded-10. Quick threshold pills → rounded-8. Version badge → plain muted text.
- Progress bar and chart area: solid colors / halved green area gradient; bar glow removed.
- Hero number 70 → 58px, percent 32 → 28px, stats tiles 16 → 12 radius, smaller pills and lighter icon shadow.

# 0.2.19 — 2026-12-29

## Move the 自动压缩 count beside the threshold line

- Removed the 自动压缩 stat tile from the right 2×2 grid; the count now sits inline beside 距自动压缩线 / 阈值: `自动压缩 0 次 · 尚未发生 ?`.
- The help ? tooltip moved with the count (same explanation text).
- Right stats now use a 2+1 layout: 实际工具调用 + 首 token 延迟 on row 1; UE 工具连接 spans the full row 2 (label left, value/status right).
- Responsive check at 1440/900/760: no horizontal overflow; underbar stays one 16px line at these widths.

# 0.2.18 — 2026-12-29

## 上下文详情 lives beside the context card

- Moved 上下文详情 out of the ⋯ menu to a blue "上下文详情 ›" link at the right of the 上下文走势 heading — immediately next to the data it explains.
- Removed both context-related items (上下文详情, 自动压缩阈值…) from the ⋯ menu. 修改阈值 / 设置阈值 already sits inline beside the usage bar; the menu is now about window/host actions only.
- In standalone mode the ⋯ button is hidden entirely (在右侧打开 / 独立窗口 don't apply). In MCP App mode it still contains 在右侧打开 (or 回到对话) and 独立窗口.
- Removed the now-unused menu separator.

# 0.2.17 — 2026-12-29

## Taskbar favicon: bare bold UE (small-size readability)

- Even the ring+UE 64px favicon still looked busy at 36px on the 150% Windows taskbar. The favicon is now a large bold UE on the blue squircle only — no ring, no inner gradient detail.
- Page header logo + title remain the full detailed artwork (reverted in 0.2.16). ICO small frames remain unchanged.
- Note: Windows draws taskbar buttons at ~36px on 150% scaling, so this is a small-size readability optimization rather than true hi-dpi detail. If a taskbar button still shows a previous favicon, F5 / reopen the app window.

# 0.2.16 — 2026-12-29

## Keep the big logo in the standalone page (revert 0.2.15)

- User preferred keeping the large app logo + 大标题 in the page; reverted the standalone compact toolbar experiment.
- The small icon in the Edge/Windows titlebar stays: it is native window chrome and shares the taskbar/Alt-Tab icon. A WM_SETICON(ICON_SMALL, NULL) experiment left the Edge titlebar icon visible, so removing only it would require an invasive borderless/custom-drawn titlebar.
- No functional change otherwise.

# 0.2.15 — 2026-12-29

## Remove duplicated branding in the standalone window

- Edge app windows already show the app icon + 名称 in the Windows titlebar. Standalone mode now hides the repeated 60px app icon and big UE 续航 heading inside the page.
- The standalone header is now a compact toolbar: project selector + path + session start + 只读 on the left, 实时 / mini icon / ⋯ / 生成交接摘要 on the right.
- Codex MCP App mode (no Windows titlebar) keeps the full brand header. The toggle is body.standalone, driven by the existing standalone detection.

# 0.2.14 — 2026-12-29

## Taskbar icon: Edge app windows use the favicon, so simplify that too

- The Edge standalone-app taskbar button uses the page favicon, not the 36px ICO frame. A 256px detailed favicon still becomes a fine-detail mush at 36–48px.
- Dashboard favicon now embeds a separate 64px small-size design (thick charge arc + bold UE, no shadow/inner bevel), sizes=64x64. Header appIcon stays 256px detailed.
- ICO keeps all 23 frames (incl. 30/36/42) for shortcuts and other Windows surfaces; Tk mini sets iconbitmap.
- Verified after F5: actual 36px taskbar capture matches the small favicon design (MAD 13.3 vs 18.5 for the old detailed 256 look).
- Note: taskbar buttons can keep their previous icon until the app window is refreshed/reopened; this is Edge/Explorer caching.

# 0.2.13 — 2026-12-29

## Crisp taskbar / Windows icon

- Rebuilt assets/icon.ico with 23 frames (16–256, including 20/24/28/30/32/36/40/42/44/48/52/56/60/64/72…), so 125%/150%/175% taskbar sizes get an exact frame instead of an upscaled neighbour.
- Small frames are purpose-drawn, not downscaled from 256: 16–24px use a bold UE-only mark; 28–60px use a thicker 280° charge arc + larger bold UE, without shadows or fine bevel lines. 64px+ keep the detailed master artwork.
- Dashboard favicon and header appIcon now embed the 256px PNG (was 128) and the favicon link states sizes=256x256.
- Tk mini window sets iconbitmap to icon.ico (previously it did not set a window icon).

# 0.2.12 — 2026-12-29

## Mini gets its own toolbar button

- 迷你模式 moved out of the ⋯ menu into its own 34px circular icon button in the top-right toolbar (small-window + mini-pill SVG, title/aria-label 迷你模式). Shown only in the standalone window.
- Standalone ⋯ menu is now just 上下文详情 and 自动压缩阈值… (the mode separator is hidden because there are no MCP-only items in that mode).
- The ⋯ menu still holds 在右侧打开 / 独立窗口 in the MCP App mode.

# 0.2.11 — 2026-12-29

## Header toolbar cleanup

- Top-right is now just: plain 实时 status, a circular ⋯ button, and the primary 生成交接摘要 button.
- Secondary actions moved into the ⋯ menu: 上下文详情, 自动压缩阈值…, and mode-specific 在右侧打开 / 独立窗口 / 迷你模式.
- Renamed the ambiguous 设置 → 自动压缩阈值 everywhere (menu, dialog title, and 修改阈值/设置阈值 button copy).
- Renamed 更多详情 → 上下文详情 to distinguish the dialog from the menu.
- Menu supports click item close, outside click close, Escape close + focus restore, window blur close, and ArrowUp/ArrowDown navigation; role/menuitem/aria-expanded set.

# 0.2.10 — 2026-12-29

## Interaction hardening

- Mini drag has a 5px click slop: tiny pointer jitter no longer swallows the single-click "恢复主窗口" action.
- Hover open/leave events are frozen during a drag, then reconciled from the real pointer position after drop. This prevents half-expanded / accidental collapse states caused by window movement.
- Drag height uses the hover target height, not a mid-animation frame; cursor becomes a move (fleur) cursor while dragging.
- Server `/api/mini` now waits for the mini window to actually appear (up to 3s) before minimizing the main window; avoids an empty desktop if startup is slow. `already` is based on a real mini window.

# 0.2.9 — 2026-12-29

## Crisp mini widget on high-DPI displays

- Mini widget is now DPI-aware (per-monitor v2, with Win10/older fallbacks) instead of being bitmap-scaled by Windows.
- All geometry, fonts, icon, hit areas and hover height scale from a 96-dpi base: 438×64 logical → 657×96 @150%, hover 657×252. Text is drawn at native pixels and looks sharp.
- mini-window.json now records scale; positions saved by older DPI-unaware versions are migrated automatically.
- Win10 rounded-corner fallback remains scaled correctly.

# 0.2.8 — 2026-12-29

## Layout cleanup

- Alert banner is now a single-line strip on wide screens (icon + title + message + action), saving ~20px and reducing visual weight.
- Removed the duplicated snapshot timestamp from the footer; it now says 每 2 秒刷新.
- Kept the snapshot time in the card header where it belongs.

# 0.2.7 — 2026-12-29

## Hover-expand mini widget

- Removed the 展开 button. Collapsed state is just the bar + a faint 悬停看详情 hint.
- Hovering the bar smoothly expands it (438×64 → 438×168) to show 已用/窗口 tokens、阈值、自动压缩、工具调用、首 token、UE 工具状态 and interaction hints. Leaving shrinks it back.
- Click anywhere except × restores the main window. Dragging still works and keeps the current hover height.
- × still only dismisses the mini; taskbar restore still auto-dismisses.

# 0.2.6 — 2026-12-29

## Mini widget polish

- White theme matching the main dashboard (white card, green percentage, orange/green progress, soft-gray pill buttons).
- Windows 11: DWM native anti-aliased rounded corners + subtle border. Windows 10: automatic Tk-painted rounded fallback (no square window).
- Intro fade + tiny rise, hover color animation on 展开/×, progress bar eases to the new value.
- Click any empty area to expand; dragging still works anywhere. Pressed pill/× clicks use the original handlers.

# 0.2.5 — 2026-12-29

## Performance

- MCP health checks are now stale-while-revalidate: expired entries return immediately and a background thread refreshes them (online 10s, offline 30s TTL). No more 1.7s blocking probe every 10 seconds.
- Added short TTL caches for recent projects (30s), thread errors (10s) and threshold config (5s, invalidated on writes).
- `list_recent_sessions` reuses the thread rows already fetched by `build_status`.
- `build_status` steady-state ~43ms → ~5.4ms; cold first call ~1.7s → ~0.11s. `ue_mcp_health(force=True)` stays synchronous.
- UI and status text now show 检测中… while the first background probe is running.

# 0.2.4 — 2026-12-29

## Mini floating widget

- New `迷你模式` button in the standalone dashboard; minimizing the app window natively also spawns the mini bar (visibilitychange, guarded by an actual-minimized check).
- Borderless, always-on-top, draggable Tk pill showing the app icon, project, percentage, remaining tokens, progress bar, 展开 and ×.
- Remembers its screen position (`~/.codex/ue-context-monitor/mini-window.json`).
- 展开 restores the main window (or reopens it if closed); restoring via the taskbar auto-dismisses the mini.
- New modules: `server/mini_widget.py`, `server/windowing.py`; new endpoint `POST /api/mini`.

# 0.2.3 — 2026-12-29

## Layout polish

- Empty image panel is now a single full-width drop strip; the result grid only expands after a compression.
- Added remaining token count under the percentage.
- UE connection stat tile gets a green tint when online.
- Alert banner has a round exclamation icon.
- Chart area fill is a soft green-to-transparent gradient.

# 0.2.2 — 2026-12-29

## Layout

- Header: removed the eyebrow line; project switcher now sits inline with the project path line (no more duplicated path) and the header is two lines instead of four.
- Main card: two-column hero. Left = token gauge, progress, threshold; right = 2×2 stat tiles. Chart remains full width with a light divider.
- Narrow (<1000px) gracefully collapses back to a single column; 700px right-panel view remains readable.

# 0.2.1 — 2026-12-29

## Visual refresh

- New UE 续航 app icon (blue squircle + UE mark + mint charge ring), used for dashboard header, favicon, plugin icon and desktop shortcut.
- More App-like dashboard: icon-led title area, eyebrow, pill toolbar buttons, larger-radius cards, soft tinted stat tiles, refined progress bar and typography.
- Reproducible icon source: `assets/make_icon.py` (also refreshes the inline dashboard icon).

# 0.2.0 — 2026-12-29

## Rename

- Visible name is now **UE 续航** everywhere (dashboard heading/window title, Codex plugin displayName, marketplace, installer, shortcuts, docs). Internal id stays `ue-context-monitor` so no reinstall is needed. Old prompt phrase “看下 UE 上下文” still works.

## P0 features

- **Threshold quick buttons**: when `model_auto_compact_token_limit` is unset, the dashboard shows one-click 60% / 70% buttons (computed from the session window) plus "自定义…". Writes only the current project's `.codex/config.toml`; takes effect on a new conversation.
- **Project switcher**: `ue_context_status` now returns `recentProjects` (recent Codex cwds containing `.uproject`). The dashboard header shows a project select; switching re-queries that project immediately.
- **Code-mode image compression**: verified that Codex code-mode's `tools.view_image(...)` still dispatches the `view_image` PreToolUse event. The previous `compressed=0` was caused by stale hook trust after editing a bundled hook script — re-review hooks after upgrading. Added the `exec` matcher too (for hosts that expose it) and an optional `UCM_HOOK_DEBUG` event log for diagnostics.

## Also included

- **看原图 / View original**: after compressing, a 「看原图」 button (MCP tool `ue_open_image`) opens the original image in the system viewer without adding it back to Codex context.
- **Right-side panel**: dashboard declares inline+fullscreen display modes and prefers fullscreen in Codex Desktop; header has 在右侧打开 / 回到对话; registered a thread entrypoint.
- **独立窗口** button: `ue_open_dashboard_window` spawns the standalone app window with the current project path; dashboard has 「独立窗口」.
- `ue_compress_image` text output now includes the original path and tells the model to use `ue_open_image` (not view_image) when the user wants the original.

## Upgrade note

After replacing plugin code, **open Codex Settings → Hooks (or the composer's Review hooks) and review/trust UE Context Monitor again**. Codex requires a fresh review whenever a bundled hook script changes; until then PreToolUse hooks can show `status=Failed` and images will not be compressed.
