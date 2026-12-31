# UE 续航

**给 Unreal Engine 开发用的本地上下文 / 图片预算监控桌面 App。**

![version](https://img.shields.io/badge/version-0.8.10-blue.svg)
![license](https://img.shields.io/badge/license-MIT-green.svg)
![platform](https://img.shields.io/badge/platform-Windows%2010%2F11-lightgrey.svg)
![UI](https://img.shields.io/badge/UI-Qt%20Widgets%20%2F%20PySide6-41CD52.svg)

> 0.7.0 起，独立 App 是 **Qt Widgets 原生桌面程序**：不使用 WebView、Electron 或浏览器 `--app` 窗口。
> 数据目前来自本机 Codex 会话日志（Codex-first）；Claude Code / DeepSeek 等数据源后续接入。
> Codex Desktop 集成仍作为可选插件保留。

![首页](docs/screenshots/native-home.png)

## 轻量、原生、好维护

- **真正原生**：Qt Widgets 窗口、菜单、托盘、对话框、自绘走势图；没有 WebView、没有 Chromium。
- **轻量**：Windows x64 便携包约 **35 MB**（压缩包），解压约 **82 MB**；不需要 Python、Node、浏览器或 WebView2 Runtime。
- **好维护 / 好移植**：Python + Qt 同一套语言；UI 复用现有 `server/ue_context_monitor.py` 的数据逻辑，不复制解析代码。Qt 本身支持 Windows / macOS / Linux。
- **开源**：MIT；PySide6/Qt 采用 LGPLv3，发布包附带许可证与第三方说明。
- **本地优先**：会话、阈值、图片、项目数据都在本机处理；仅额外访问本机 `127.0.0.1` 的 UE MCP 做健康检查。

## 功能

- **首页**：上下文 tokens、已用百分比、自动压缩线、剩余 tokens、距压缩线、按最近增长速率估算的 ETA、首 token 延迟、EngineWire 连接状态。
- **原生 token 走势图**：阈值线、压缩标记、时间刻度；无图表库依赖。
- **详情**：上下文构成估算（基础指令 / 工具输出 / 工具调用 / 对话；压缩后重置临时消息，Codex 内部状态元数据不计入）、会话与工具统计、压缩信息、警告与异常。
- **设置**：自动压缩阈值读写、EngineWire 上下文预算应用/撤销、开机自启。
- **项目 / 会话**：项目菜单 + 原生文件夹选择；手动项目标记与移除；当前项目最近会话菜单；可「跟随最新会话」；按项目记住上次会话。
- **图片压缩**：文件选择、窗口拖入、`Ctrl+V` 粘贴剪贴板截图；压成 1024px JPG 副本，原图不动；结果对话框支持复制路径、用系统看图打开原图。
- **交接摘要**：生成交接提示词并一键复制（不会替用户向 Codex 发消息）。
- **原生外壳**：系统托盘、关闭进托盘、全局 `Ctrl+Alt+U`、始终置顶 Mini 悬浮条、单实例唤醒、窗口位置/大小记忆、开机自启（Windows HKCU Run）。显示 Mini 时主窗口自动最小化；恢复主窗口时 Mini 自动收起。
- **Mini 下拉详情**：鼠标移入后，顶部状态条保持不动，详情在 170ms 内向下拉出；显示自动压缩线、距压缩线、自动压缩次数、工具调用、首 token、UE 工具状态。详情区与顶部共用外卡片，但带细分界线、折页阴影和浅灰蓝底；靠近屏幕底部时会固定顶部条并改为向上展开。Logo 使用 1024px 原图按当前 DPI 重采样，150% / 200% 缩放不发虚。
- **无需手动保存**：窗口可见时每 2 秒刷新；隐藏到托盘后自动降到 15 秒一次，空闲更省电。

![详情](docs/screenshots/native-details.png)

## 下载安装（Windows）

### 安装版（Setup EXE）

1. 在 GitHub 的 **Releases** 下载 `UE-Context-Monitor-0.8.10-Setup.exe`。
2. 双击安装。默认安装到 `%LOCALAPPDATA%\Programs\UE-Context-Monitor`，不需要管理员权限。
3. 安装器会创建开始菜单快捷方式、可选桌面快捷方式，以及 Windows“设置 → 应用”的卸载入口。Codex 插件是可选任务，需要 Python 3.11+ 和 Codex Desktop/CLI；原生 App 本身不需要 Python。
4. 卸载：打开 Windows“设置 → 应用 → UE 续航 → 卸载”，或开始菜单里的“卸载 UE 续航”。它会删除原生 App、快捷方式和 Windows 安装登记，并清理本安装拥有的 Codex 插件与 `local-tools` marketplace；本地历史与图片默认保留。

> 如果 Setup EXE 在创建 `%TEMP%\is-*.tmp` 时提示“错误 5：拒绝访问”，通常是安全软件拦截了未签名的 Inno Setup 安装器（已在火绒 6.0.12 上复现，退出托盘也不一定解除）。请改用下面的 MSI 安装版。

### 兼容安装版（MSI）

1. 在 GitHub 的 **Releases** 下载 `UE-Context-Monitor-0.8.10.msi`。
2. 双击后由 Windows Installer 引导安装，同样按用户安装到 `%LOCALAPPDATA%\Programs\UE-Context-Monitor`，不需要管理员权限。
3. 它创建开始菜单（应用、安装或修复 Codex 插件、卸载）、桌面快捷方式和 Windows“设置 → 应用”的卸载入口，卸载时同样清理由本安装管理的 Codex 集成并保留本地数据。
4. MSI 不会在安装过程中自动运行 Codex 插件安装；需要用 Codex 插件时，安装完成后从开始菜单运行 **安装或修复 Codex 插件**，再重启 Codex。原生 App 本身不需要 Python。

### 便携版

1. 在 GitHub 的 **Releases** 下载 `UE-Context-Monitor-0.8.10-windows-x64.zip`。
2. 解压到普通目录，双击 `UE-Context-Monitor.exe`。
3. 便携版不需要安装 Python、Node、浏览器或 WebView2 运行时。

> Setup EXE 和 MSI 是同一应用的两种安装方式，**二选一**，不要同时安装。如果此前从源码目录运行过 `install.cmd`，安装版会保留由该目录管理的 Codex 插件，不会覆盖或重装它们。若要改由安装版管理插件，先在源码目录运行 `uninstall.cmd`，再运行安装版。

首次启动后：

- 关闭主窗口 = 最小化到托盘；托盘菜单可 **显示仪表盘 / 显示 Mini / 开机自启 / 退出**。
- 按 `Ctrl+Alt+U` 显示 Mini 悬浮条，主窗口会自动最小化（Windows；其他平台的全局热键适配待补）。
- 最小化主窗口也会自动显示 Mini；单击 Mini 恢复完整窗口；从任务栏恢复主窗口时 Mini 自动收起。
- 鼠标移入 Mini 会向下拉出详情，移出自动收起；顶部状态条不会跟着跳动。
- 没有 Codex 项目时，可在项目菜单点 **添加已有项目…** 选择包含 `.uproject` 的目录。

> 安装器（Setup EXE、MSI）和便携版可执行文件都没有代码签名，Windows SmartScreen 可能提示“未知发布者”；可以选择“更多信息 → 仍要运行”，或按下面的方式从源码构建。没有签名的原因是开源项目没有购买代码签名证书。本项目不会绕过 Windows 的安全提示。

![设置](docs/screenshots/native-settings.png)

Mini 向下拉出后的详情（细分界线 + 折页阴影，不拆成两块）：

![Mini 悬停详情](docs/screenshots/native-mini.png)

## 从源码运行

需要 Windows 10/11 + Python 3.11+（建议 3.12）：

```powershell
python -m pip install -r native/requirements.txt
python native/run.py
```

`native/requirements.txt` 只包含原生 UI 需要的 `PySide6-Essentials`，以及核心逻辑用到的 Pillow / requests / tomlkit；不安装 WebEngine、QML 等大模块。发布构建还会排除 numpy、cryptography、tkinter、Qt QML/Quick/Pdf/OpenGL 与未使用的 Qt 插件。

常用开发命令：

```powershell
python native/run.py --version
python native/run.py --minimized              # 启动到托盘
python -m unittest discover -s native/tests -v
python native/build.py                         # 生成 dist/ 下的便携版和 zip
python build_installer.py                      # 生成 Windows Setup EXE（需要 Inno Setup 6）
python build_msi.py                            # 生成 Windows Installer MSI（需要 WiX 3.14.1）
```

打包依赖见 [`native/requirements-build.txt`](native/requirements-build.txt)。PyInstaller 构建时会排除 numpy、cryptography、tkinter、Qt QML/Quick/Pdf/OpenGL 等未使用依赖，并清理不用的 Qt 插件。
Setup 构建需要 [Inno Setup 6](https://jrsoftware.org/isinfo.php)；MSI 构建需要 [WiX Toolset 3.14.1](https://github.com/wixtoolset/wix3/releases/tag/wix3141rtm)，下载二进制包并解压后把 `WIX_BIN` 指向含 `candle.exe` 的目录。GitHub Actions 会自动准备固定版本的编译器。详细说明见 [installer/README.md](installer/README.md)。

## 项目结构

```text
native/
  ue_survival/
    main.py           Qt 入口、单实例、启动参数
    main_window.py    原生主窗、项目/会话菜单、动作、快捷键协调
    pages.py          首页 / 详情 / 设置
    widgets.py        原生卡片、用量条、走势图、构成条等控件
    theme.py          颜色、全局 QSS、SVG 图标
    backend.py        串行后台线程 + 直接复用 Python 核心
    shell.py          托盘、开机自启、Win32 全局热键线程
    mini_window.py    原生 Mini 悬浮条（QPainter，向下拉出详情）
    dialogs.py        交接提示词 / 图片压缩结果对话框
    paths.py          源码与打包模式的资源/数据路径
  build.py             PyInstaller 便携版构建 + 裁剪 + zip
  requirements.txt     运行依赖
  requirements-build.txt
  tests/               原生 App + Codex 插件拆分测试

server/ue_context_monitor.py   共享数据核心 + Codex MCP server
server/image_core.py           图片压缩 / hook 账本（原生 App 与两个插件共用）
server/dashboard.html          Codex MCP App（旧浏览器仪表盘，仍供插件使用）
server/dashboard_server.py     Codex 插件的本地 HTTP / 独立窗口（可选）
plugins/ue-context-monitor/    独立「UE 续航」Codex 插件（MCP + skill）
plugins/image-compressor/      独立「图片压缩」Codex 插件（MCP + hook + skill）
.agents/plugins/marketplace.json  本地 marketplace（同时列出两个插件）
install.ps1 / install.cmd      源码安装、升级、快捷方式
uninstall.ps1 / uninstall.cmd  清理 Codex 集成、快捷方式、开机自启；-RemoveUserData 可删数据
installer/                     Inno Setup 脚本、中文语言文件、codex_state.py 和安装器说明
build_installer.py             Setup EXE 构建入口
build_msi.py                   MSI 构建入口（WiX 3.14.1）
docs/codex-plugin.md           Codex 插件完整说明
licenses/                      LGPL-3.0 / GPL-3.0 / Python 许可证全文
```

数据流：

```text
Codex 会话日志 / SQLite / 项目配置
            │
   server/ue_context_monitor.py（共享核心）
            │  直接调用
   native/ue_survival/BackendRunner（单线程串行队列）
            │  Qt Signal
    主窗 / Mini / 托盘（Qt 主线程）
```

原生版没有本地 HTTP 桥。它的项目/会话读取、图片压缩、阈值和 EngineWire 预算都直接调用共享核心；只有 Codex 插件那条可选路径仍使用 HTTP / MCP App。

## 快捷键与行为

| 操作 | 行为 |
|---|---|
| `Ctrl+Alt+U` | 显示 / 聚焦 Mini，并把主窗口最小化（当前 Windows 实现） |
| 单击 Mini | 恢复完整窗口并隐藏 Mini |
| 右键 Mini | 打开完整窗口 / 隐藏悬浮条 |
| 从任务栏恢复主窗口 | 自动隐藏 Mini |
| 鼠标移入 Mini | 展开详情：压缩线、压缩次数、工具调用、首 token、UE 工具、距压缩线 |
| 关闭主窗口 | 隐藏到托盘，后台刷新降频；托盘「退出」才真正退出 |
| 再次启动 exe | 单实例：只唤醒已经运行的窗口 |
| `Ctrl+V`（主窗口内） | 剪贴板是图片时直接压图；文本框里仍按文本粘贴 |
| 拖入图片 | 触发同一套压缩流程 |
| 开机自启 | 托盘或设置页开关；HKCU Run，无需管理员 |

## 数据与隐私

- 读取：`~/.codex/sessions`、`~/.codex/state_5.sqlite`、`~/.codex/logs_2.sqlite`、`~/.codex/config.toml`。
- 写入：`~/.codex/ue-context-monitor/`（图片缓存、hook 状态、原生日志、设置）以及用户明确操作的当前项目 `.codex/config.toml`。
- 原生窗口几何、上次项目、会话 pin 保存在 Qt `QSettings`；开机自启只写当前用户注册表。
- 除本机 UE MCP 健康检查外不发网络请求；不上传任何会话或图片。

## Codex 插件（可选）

原生 App 不依赖 Codex 插件。Codex Desktop 对话内的集成已经拆成两个可以独立开关的插件，都登记在 marketplace `local-tools` 下：

| 插件 | 内部 ID | 负责 |
|---|---|---|
| **图片压缩** | `image-compressor` | `compress_image`、`open_image_original`、自动优化 `view_image`、拦截同内容重复读图 |
| **UE 续航** | `ue-context-monitor` | `ue_context_status`、UE 仪表盘、阈值、日志摘要、EngineWire 预算、交接摘要 |

Codex 侧边栏是 iPhone 风格的紧凑摘要卡：大号 token 数、阈值进度条、分组指标、图片压缩和操作入口。走势图和其他视图留在完整窗口中；原生桌面 App 保持 macOS 风格，两者共用图标、蓝绿配色和交互语义。

![Codex 侧边栏](docs/screenshots/mcp-sidebar.png)

插件里的图片 hook 现在只属于「图片压缩」。安装两个插件：

```powershell
# 仓库根目录
.\install.cmd
```

然后完全重启 Codex，在桌面版打开 **设置 → 钩子（Hooks）**，或在输入框下方打开 **Review hooks**，审核并信任 **图片压缩** 的 hook（CLI 才使用 `/hooks`）。两个插件在 Codex 插件页是两个独立条目，可以分别启用/禁用。

> 0.8.4 起 marketplace 名从 `ue-context-monitor` 改为 `local-tools`；安装器会尝试清理旧登记。已有项目级配置请将插件的 `@ue-context-monitor` 后缀改为 `@local-tools`。

如果希望 **UE 续航** 只在 UE 项目中出现，可以在 Codex 用户配置里把它设为 `enabled = false`，再在 UE 项目的 `.codex/config.toml` 里写：

```toml
[plugins."ue-context-monitor@local-tools"]
enabled = true
```

项目需要已信任，项目级设置才会覆盖用户级设置。图片压缩插件保持全局启用即可。详细说明见 [docs/codex-plugin.md](docs/codex-plugin.md)。

## 路线图

- macOS / Linux 打包与全局热键适配（Qt 源码已按平台隔离）。
- Claude Code / DeepSeek 等来源 adapter（核心状态协议已按字段设计，其余来源以后再接）。
- 代码签名与自动更新（没有证书前不发布伪造的签名）。

## 开发 / 打包

- 原生界面源码在 `native/ue_survival/`，不依赖 `dashboard.html`。
- 改数据/解析逻辑改 `server/ue_context_monitor.py`，原生 App 和 Codex 插件同时受益。
- Codex 的 UE 插件必须自包含，所以 `plugins/ue-context-monitor/server/` 镜像 `server/` 中的 Python 文件与 `dashboard.html`；修改共享代码后同步镜像，`build_release.py` 和测试都会检查两份一致。
- 构建：`python native/build.py`。输出：
  - `dist/UE-Context-Monitor/UE-Context-Monitor.exe`（便携文件夹，直接运行）
- `dist/UE-Context-Monitor-0.8.10-windows-x64.zip`
- `dist/installer/UE-Context-Monitor-0.8.10-Setup.exe`
- `dist/installer/UE-Context-Monitor-0.8.10.msi`
- GitHub Actions：`.github/workflows/windows-build.yml` 会在 push / PR 构建并冒烟测试两种安装器；打 `v*` tag 时自动创建 Release 并上传 Setup EXE、MSI 与便携 ZIP。
- 需要 Qt 原生界面、窗口行为与打包的更多细节，见 [native/README.md](native/README.md)。

## License

本项目代码采用 **MIT**，见 [LICENSE](LICENSE)。

Qt / PySide6 采用 LGPLv3（也可按 GPLv3 / 商业许可使用）；便携包动态链接 Qt DLL，并附带 LGPLv3 / GPLv3 文本。Pillow、requests、tomlkit、Python 等第三方组件许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
