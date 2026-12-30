# Codex 插件文档

> 原生桌面 App 是主产品，介绍、下载和开发见仓库根目录的 [README](../README.md)。本页只说明可选的 Codex Desktop / Codex CLI 集成。

## 两个独立插件

Codex 集成已经拆成两个可以分别启用的插件，它们都登记在同一个本地 marketplace **`local-tools`** 中：

| 显示名 | plugin id | 职责 |
|---|---|---|
| **图片压缩** | `image-compressor` | 1024px JPG 副本、原图查看、自动优化 `view_image`、同内容重复读图拦截 |
| **UE 续航** | `ue-context-monitor` | UE 上下文状态、仪表盘、自动压缩阈值、日志摘要、EngineWire 预算、交接摘要 |

- 「图片压缩」与引擎/项目无关，适合全局启用。
- 「UE 续航」只服务 Unreal Engine 项目，可以按 UE 项目启用。
- 两者可以单独更新版本；共享的图片实现只有一个源头 `server/image_core.py`，打包到图片插件中的副本由测试保证一致。
- UE 插件不再声明图片 hook，也不再把 `ue_compress_image` / `ue_open_image` 暴露给模型。旧 MCP App 仪表盘的图片按钮仍通过服务器内部入口工作，避免破坏已有界面。

## 安装（Windows）

需要 Windows 10/11、Python 3.11+（带 Windows `py` 启动器）、Codex 桌面版或 Codex CLI。

> 推荐使用 GitHub Release 里的 Windows Setup EXE。安装向导中的 Codex 集成任务会调用 `install.ps1`；如果 Setup 在创建 `%TEMP%\is-*.tmp` 时报“错误 5：拒绝访问”（例如火绒 6 会拦截未签名 Inno 安装器），改用同版本的 MSI 安装版。MSI 不自动运行 Codex 插件任务，安装后从开始菜单运行“安装或修复 Codex 插件”即可。两种安装版的卸载入口都在 Windows“设置 → 应用 → UE 续航”。下面是从源码目录安装/手动安装的步骤。

1. 下载或 clone 整个仓库
2. 双击 **`install.cmd`**
3. 安装器会：
   - 检查 Python 并安装 `pillow requests tomlkit pystray`
   - 查找 Codex CLI（PATH / npm / Codex Desktop 自带）
   - 注册本地 marketplace，安装 `ue-context-monitor` 和 `image-compressor` 两个插件
   - 创建 `UE 续航` 桌面快捷方式（优先指向原生 App）
4. 完全退出并重新打开 Codex 桌面版
5. Desktop 版打开 **设置 → 钩子（Hooks）**，或在输入框下方点击 **Review hooks**，审核并信任 **图片压缩** 的 hook；仅 CLI 使用 `/hooks`
   - 更新 hook 脚本后 Codex 会再次要求审核；不信任时图片不会被自动压缩，也不会拦截重复读图
   - 拆分前的 hook 属于旧 UE 插件，拆分后以新的「图片压缩」为准
6. 新对话里试：
   - `看下 UE 续航`
   - `打开 UE 仪表盘`
   - `这张图太大，先压一下再看`

> 安装时如果 Codex 正在运行，插件缓存可能被占用。完全退出 Codex 后重新运行 `install.cmd`。

> **从 0.8.3 或更早版本升级：** marketplace 名已从 `ue-context-monitor` 改为 `local-tools`。安装器会尝试移除旧插件登记；如果旧缓存被运行中的 Codex 占用，先完全退出 Codex 再运行一次。已有的项目级插件配置也应把 `ue-context-monitor@ue-context-monitor` 改成 `ue-context-monitor@local-tools`。

> **0.8.8 起的升级行为：** 安装器会保存每个插件显式的用户级 `enabled` 开关，并在 `codex plugin add` 之后恢复，所以“UE 续航全局关闭、只在 UE 项目启用”不会被升级重置。已安装且版本相同的插件会跳过重装，避免无谓改写缓存；例如升级 UE 插件时，图片压缩 0.8.4 及其 hook 信任保持不变。安装器也不会抢占已由其他目录管理的 `local-tools` marketplace。

### 卸载

- **安装版（Setup EXE / MSI）：** 在 Windows“设置 → 应用 → UE 续航”里卸载。安装器会删除原生 App、快捷方式和“应用和功能”登记；同时清理由该安装目录管理的 Codex 插件、`local-tools` marketplace、开机启动项。历史、图片和窗口状态默认保留。
- **源码目录安装：** 运行 `uninstall.cmd`。它清理 Codex 插件、`local-tools` marketplace、由本次安装创建的快捷方式和开机启动项，但不会删除源码目录。附加 `-RemoveUserData` 可删除 `%USERPROFILE%\.codex\ue-context-monitor` 以及 App 的 Qt 窗口设置。

### 手动安装

```powershell
python -m pip install --user pillow requests tomlkit pystray
codex plugin marketplace add <这个仓库的完整路径>
codex plugin add ue-context-monitor@local-tools
codex plugin add image-compressor@local-tools
```

`codex` 不在 PATH 时可以使用 Codex 桌面自带的 `codex.exe`。

### 让 UE 插件只在 UE 项目中出现

Codex 支持项目级插件开关（项目必须已信任）。如果不想让 UE 工具出现在普通对话中：

1. 在 `~/.codex/config.toml` 里关闭全局 UE 插件（或在 Codex 插件页关掉它）：
   ```toml
   [plugins."ue-context-monitor@local-tools"]
   enabled = false
   ```
2. 在 UE 项目根目录的 `.codex/config.toml` 里启用：
   ```toml
   [plugins."ue-context-monitor@local-tools"]
   enabled = true
   ```
3. 「图片压缩」继续全局启用即可：
   ```toml
   [plugins."image-compressor@local-tools"]
   enabled = true
   ```

## 工具

### 图片压缩（`image-compressor`）

| 工具 | 作用 |
|---|---|
| `compress_image` | 把本地图片压成不超过 1024px 的 JPG 副本，原图不动；返回新路径 |
| `open_image_original` | 用系统看图打开原图，不把原图读入上下文 |

插件带 `PreToolUse` / `PostCompact` hook：第一次看某个本地图片前自动压到 `~/.codex/ue-context-monitor/view-cache/`；同一上下文周期内再次读取相同内容会被拒绝；压缩后重复状态重置。图片压缩结果同时计入 UE 仪表盘的图片账本。

### UE 续航（`ue-context-monitor`）

| 工具 | 作用 |
|---|---|
| `ue_context_status` | 当前 UE 项目的 tokens、阈值、自动压缩、工具调用、异常、图片账本；返回短文字摘要 |
| `ue_show_dashboard` | 打开 UE 续航 MCP App 仪表盘 |
| `ue_open_dashboard_window` | 打开旧版独立浏览器窗口（可选） |
| `ue_add_project` / `ue_pick_project_folder` / `ue_remove_project` | 管理项目菜单 |
| `ue_mcp_health` | 检查本机 UE MCP 端点 |
| `ue_enginewire_budget` | 查看/优化/撤销 EngineWire `NativeMCPInstructions` |
| `ue_set_auto_compact_threshold` | 写当前项目的自动压缩阈值（新对话生效） |
| `ue_digest_log` | 大 UBT / Editor / 崩溃日志本地去重摘要 |
| `ue_handoff_prompt` | 生成交接摘要提示词 |

`ue_compress_image` / `ue_open_image` 只保留在 UE 服务器的内部处理路径中，供旧 MCP App 的卡片按钮调用，不出现在模型看到的工具列表里。

## 权限与数据

- 插件需要 Python 3.11+、`Pillow`、`requests`、`tomlkit`、`pystray`。
- 读取：`~/.codex/sessions`、`~/.codex/state_5.sqlite`、`~/.codex/logs_2.sqlite`、`~/.codex/config.toml`。
- 写入：
  - 当前项目的 `.codex/config.toml`（设置阈值或项目级插件开关时）
  - `~/.codex/ue-context-monitor/`（图片副本、hook 状态、缓存、日志）
  - 用户明确操作时的项目 EngineWire 配置
- 除了访问本机 `127.0.0.1` 的 UE MCP 健康检查，不发送网络请求。
- hook 是本地脚本，必须在 Codex 桌面版的 **设置 → 钩子（Hooks）** / **Review hooks** 里由用户审核并信任（CLI 使用 `/hooks`）。

## 目录

```text
plugins/ue-context-monitor/             独立 UE 插件
  .codex-plugin/plugin.json
  .mcp.json                              UE stdio MCP server（SURFACE=ue）
  skills/ue-context-monitor/SKILL.md
  server/ue_context_monitor.py          自包含的 UE MCP server / 核心副本
  server/image_core.py                  图片实现的副本
  server/dashboard.html                 旧 MCP App 仪表盘
  server/dashboard_server.py            旧独立浏览器窗口服务
  server/windowing.py / mini_widget.py / tray_app.py / startup.py
plugins/image-compressor/               独立图片插件
  .codex-plugin/plugin.json
  .mcp.json
  server/image_core.py                  共享图片实现的副本
  server/image_server.py                图片 MCP server
  hooks/hooks.json                      PreToolUse / PostCompact
  hooks/image_guard.py                  压图与重复 view_image 拦截
  skills/image-compressor/SKILL.md
.agents/plugins/marketplace.json        同时列出两个插件的本地 marketplace
server/                                 原生 App 使用的共享核心与脚本
native/                                 原生桌面 App（不依赖插件）
```

## 界面

- **原生 App（推荐）**：Qt Widgets 三页界面、托盘、Mini 下拉详情、全局 `Ctrl+Alt+U`、开机自启。见 [native/README.md](../native/README.md)。
- **Codex MCP App**：在对话里说「打开 UE 仪表盘」打开；仍保留旧浏览器界面。
- **旧独立浏览器窗口**：`ue_open_dashboard_window` 或 `server/dashboard_server.py --tray`。原生 App 已取代它成为主要使用方式。

图片压缩在 Codex 中现在有两个入口：模型工具属于「图片压缩」插件；旧 MCP App 仪表盘里的压图卡片仍由 UE 服务器内部兜底。

## 开发与验证

- 修改图片逻辑：编辑 `server/image_core.py`，然后同步到 `plugins/ue-context-monitor/server/` 和 `plugins/image-compressor/server/`；测试会检查三份一致。
- 修改 UE 工具或 dashboard：编辑根 `server/`，然后把改动同步到 `plugins/ue-context-monitor/server/`；`build_release.py` 和测试会检查 UE 插件的整个 server 镜像一致。
- 两个插件的 `source.path` 都指向各自的 `plugins/<name>/`，Codex 安装缓存只包含插件需要的文件，不会带入原生 `dist/`、`.git` 或文档。
- 修改 skill / hook：直接改对应文件；重启 Codex 或在 Codex 里重新加载插件后生效。
- 运行测试：
  ```powershell
  python -m unittest discover -s native/tests -v
  python -m compileall -q native server plugins
  python build_release.py
  ```
- 本机用 `codex-cli 0.167.0-alpha.4.1` 验证过：一个 marketplace 安装两个插件、分别写入 `enabled`、项目级配置能覆盖用户级设置、图片 MCP 工具调用、图片 hook 的压图/拦截/压缩后重置、UE 工具面只列出 UE 工具。
- 真实 Codex 对话里首次使用图片 hook 仍需要在桌面版 **设置 → 钩子（Hooks）** / **Review hooks** 里人工信任；这是 Codex 的宿主权限流程，不由安装器绕过。

## License

MIT — 见 [LICENSE](../LICENSE)
