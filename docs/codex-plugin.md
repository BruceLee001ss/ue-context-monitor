# Codex 插件文档（0.7.1）

> 这是 Codex Desktop / Codex CLI 的集成说明。原生桌面 App 的介绍、下载和开发请看仓库根目录的 [README](../README.md)。

# UE 续航

> 可见名称：**UE 续航**。内部 plugin id / 包名仍是 `ue-context-monitor`（保持兼容，无需重装）。
> 旧口令“看下 UE 上下文”仍然能用。

一个本地的 **Codex Desktop 插件**，给 Unreal Engine 项目用的上下文/图片预算监控：

- 上下文 tokens、距离自动压缩线、压缩历史、首 token 延迟、MCP 连接
- macOS 风格三页界面：首页（续航 + 图片压缩 + 迷你走势）、详情（上下文构成）、设置；顶部项目栏切换项目
- 首页状态 chips：首 token 延迟 / EngineWire 在线与延迟
- 上下文构成按会话原文长度估算（非官方 token 归因），并标注图片另计
- 自动解释：`413` / `content_blocked` / 假 tool_call / MCP 掉线
- 一键设置自动压缩阈值（只写当前项目）
- 图片压成 1024px JPG 副本 + 发给 Codex
- `PreToolUse` hook：自动压 `view_image`、同内容第二次拒绝
- 图片压缩区显示 Hook 状态：已生效（绿色）/ 未见触发·可能未信任（琥珀）/ 尚无记录
- 点 `EngineWire 未连接` / MCP chip 可重新做一次 UE 工具健康检查
- `ue_digest_log`：大 UBT / Editor / 崩溃日志先在本地去重摘要（错误类别、次数、行号、调用栈），原文不进上下文
- 会话切换：顶栏「会话 · 标题 ▾」/ 侧边栏副标题可点，列当前项目最近 8 个 Codex 会话（标题、模型、更新时间）；按项目记住选过的会话
- **EngineWire 上下文预算**：`优化` 按钮一键写入项目 `NativeMCPInstructions`（可撤销），配合 SKILL 规则限制 `unreal` gateway 的 search/list 返回量
- 阈值未设置时一键选 60% / 70%（新对话生效）
- 顶部项目栏切换（最近含 `.uproject` 的 Codex 会话）
- 顶栏项目菜单：自定义下拉（✓ 当前、名称 + 路径、手动标签）；「添加已有项目…」可点「选择文件夹…」系统选择或粘贴路径，`.uproject` 校验后保存；可移除手动添加的项目
- 压缩结果旁 **看原图**（系统看图打开，不占上下文）
- 交接摘要提示
- 对话内 MCP App 卡片（只有明确要求时才会弹大面板），或**独立窗口**（桌面快捷方式）
- **迷你悬浮条**：点右上角的**迷你图标按钮** 或直接最小化主窗后，悬浮在桌面任意位置
- **独立 App 外壳（Windows）**：桌面快捷方式/`UE 续航.cmd` 带 `--tray` 启动系统托盘：显示仪表盘 / 显示 Mini（全局热键 Ctrl+Alt+U）/ 开机自启（HKCU Run）/ 退出；自动记住窗口位置和大小

全部读取本机，不发网络请求（除了本机 `127.0.0.1` 的 UE MCP 健康检查）。

## 一键安装（Windows）

需要：Windows 10/11、Python 3.11+（带 Windows `py` 启动器）、Codex 桌面版或 Codex CLI。

1. 下载或 clone 这个目录（保留整个文件夹）
2. 双击 **`install.cmd`**
3. 安装器会自动：
   - 找 Python 3.11+，安装 `pillow requests tomlkit pystray`
   - 找 Codex CLI（PATH / npm / Codex Desktop 自带）
   - 注册本地 marketplace 并执行 `codex plugin add`
   - 在桌面创建 `UE 续航` 快捷方式
4. 完全退出并重新打开 Codex 桌面版
5. 在 Codex 里打开 `/hooks`，审核并信任 **UE 续航**
   - **更新插件后如果改了 hook 脚本，Codex 会再次要求审核：Settings → Hooks / Review hooks → 信任**。不信任时 hook 会 `status=Failed`，图片不会被自动压。
6. 新对话里说 `看下 UE 上下文`（返回**短文字摘要**）
   - 要完整面板：说 `打开 UE 仪表盘`，或双击桌面 **UE 续航** 独立窗口

> 如果安装时 Codex 正在运行，插件缓存可能被占用。请完全退出 Codex 后再双击一次 `install.cmd`。

### 从 GitHub 安装

把仓库推送到 GitHub（保持根目录结构）后，别的用户也可以不用 clone：

```powershell
codex plugin marketplace add <你的GitHub用户名>/<仓库名>
codex plugin add ue-context-monitor@ue-context-monitor
```

## 手动安装

```powershell
python -m pip install --user pillow requests tomlkit pystray
codex plugin marketplace add <这个目录的完整路径>
codex plugin add ue-context-monitor@ue-context-monitor
```

若 `codex` 不在 PATH 里，可用 Codex Desktop 自带的 `codex.exe` 或设置环境变量 `CODEX_EXE`。

## 独立窗口

- 桌面快捷方式 **UE 续航**：无地址栏的 Edge/Chrome `--app` 窗口
- MCP App 默认打开到 Codex 的**右侧面板**（fullscreen 显示模式）：右上角 **「在右侧打开 / 回到对话」** 可切换，**「独立窗口」** 一键弹 Edge app 窗口；或对 Codex 说 `打开独立窗口`
- 服务只监听 `http://127.0.0.1:8877/`（被占用会换下一个端口）
- 窗口里「发给 Codex」「生成交接摘要」会自动复制到剪贴板，去 Codex 里 `Ctrl+V`
- 关闭窗口后本地服务仍在；再次双击会重新打开窗口
- 彻底停止：任务管理器结束命令行带 `dashboard_server.py` 的 `pythonw.exe`

## 迷你悬浮条

- 在独立窗口点 **迷你模式**，或直接点 Windows 的**最小化**（页面隐藏时自动触发），主窗最小化并出现无边框、始终置顶的悬浮条
- 收起态只显示：图标、`UE 续航 · 项目`、百分比、剩余 tokens、进度条、×，右侧有淡灰的「悬停看详情」提示
- **鼠标移入整条会平滑变高**，展开明细：已用 / 窗口 tokens、阈值、自动压缩次数、工具调用、首 token、UE 工具状态；**鼠标移开自动收回**
- **单击整条（× 除外）恢复主窗口**；`×` 只收起悬浮条，主窗仍在任务栏；从任务栏恢复主窗时悬浮条会自动退出
- **鼠标按住空白处可拖到任意位置**；位置保存在 `~/.codex/ue-context-monitor/mini-window.json`，下次在原位出现
- 白底配色与主界面一致；Win11 用 DWM 原生抗锯齿圆角，Win10 自动回退自绘圆角
- 高分屏：进程 DPI-aware，按真实像素绘制（150% 下为 657×96，hover 时 657×252），不再被 Windows 拉伸发虚；125% / 200% 同理自动缩放
- 出现有淡入 + 轻微上滑；× hover 渐变；进度条数值变化平滑过渡
- 仅 Windows；由 `server/mini_widget.py` + `server/windowing.py` 实现（Tk，无额外依赖）

## 用法

| 你说 / 做什么 | 结果 |
|---|---|
| `看下 UE 上下文` | 调用 `ue_context_status`，返回简短文字摘要（不再在对话里弹大面板） |
| `打开 UE 仪表盘` | 调用 `ue_show_dashboard`，显示 MCP App 仪表盘 |
| 拖图到仪表盘 / 说“先把这张图压一下再看” | `ue_compress_image` 生成副本并返回路径 |
| 说“先 digest 这个日志：C:\...\Saved\Logs\MCP.log” | 调用 `ue_digest_log`，只把去重后的错误摘要交给 Codex，不读原文 |
| 点 `修改阈值` 或说“把自动压缩阈值设为 150000” | 写当前项目 `.codex/config.toml`，新对话生效 |
| `生成交接摘要` | 给 Codex 一段提示，让它写交接摘要 |

**多项目注意：** 工具要求 `project_path`（当前项目目录，通常就是 cwd），skill 会让 Codex 传入。独立窗口没有传项目时，会优先取最近一个含 `.uproject` 的 Codex 会话；没有再退到最近会话。

## 新版界面（v0.5）

界面按 macOS 小工具构图重做：

- 左侧 sidebar：**首页 / 详情 / 设置**；顶部是自定义项目菜单（✓ 当前项目、名称 + 路径、`＋ 添加已有项目…` 输入路径校验 .uproject 后记住）
- **首页**：上下文续航大卡（tokens、百分比、阈值线、剩余、距阈值、约 x 分钟估算）；标题右侧有 `首 token 延迟` 和 `EngineWire 在线 · 延迟` 两枚芯片；下方左边是 336px 图片压缩窄卡（拖入/点击、偏大、Hook 状态），右边是迷你上下文走势
- **详情**：上下文构成（按会话原文长度估算：工具输出 / 工具调用与代码 / 指令与状态 / 对话与推理）、告警、首 token/工具/压缩/MCP 状态、采样点跳变。图片另计、不换算 token；明确标注“非官方 token 归因”
- **设置**：EngineWire 上下文预算、自动压缩阈值、规则说明
- 完整走势大图不再重复，首页迷你走势已足够；旧的「上下文详情」弹窗保留在详情页的「更多诊断 ›」
- 现有拖图压缩结果弹窗、阈值设置（60/70% 快捷+自定义）、迷你悬浮条、EngineWire 优化/撤销、MCP App「右侧打开/独立窗口」都保留
- **Codex MCP App 侧边栏用紧凑模式**：只留一屏续航卡（tokens/百分比/进度条/剩余/ETA、首 token 与 MCP chips、告警一行、图片一行 + 生成交接摘要 / 打开完整窗口）。独立窗口仍是完整三页；侧边栏不显示 tabs、项目选择器、拖图、走势、设置。
  - 侧边栏图片行带「压图…」小入口，也支持把图片拖进卡片或 Ctrl+V 粘贴（沿用完整窗口的压缩流程）；副标题显示已压缩次数；ETA 自动用分钟/小时/天显示

## 大日志摘要（ue_digest_log）

看大日志前，对 Codex 说 `先 digest 这个日志：<日志路径>`（或把编译失败贴给它，并给出日志文件路径），Codex 应调用 `ue_digest_log`，不要整篇读日志。返回：

- 唯一 error/fatal 组、每组次数、首末行号/时间、示例、调用栈上下文
- 末尾 3 行摘要 / 总行数 / 文件大小
- 默认限制 6000 字符（`max_chars` 1500–12000）；`max_errors` 1–20；warning 需传 `include_warnings: true`
- 文件 >64MB 时只读头尾 64MB 并注明；原日志不会进入上下文

## EngineWire gateway 上下文预算

EngineWire 0.6 对外只有 1 个 `unreal` gateway 工具（`search`/`describe`/`execute`/`configure`），但实测本会话 126 次调用返回了 **约 18.4 万 tokens** 的文本。主要来源不是 search，而是：

- 4 次 `inspect.query_object` `lookup:"list", limit:100` ≈ 6 万字符/次
- 4 次 `control_actor.list limit:100` ≈ 5.7 万字符/次（`summary:true` 只要 2,216 字符）
- search 默认 12 行 / 最大 24KB；describe 默认 20 行

我们已在当前项目 `D:\Project\UE5\MCP\Config\DefaultGame.ini` 的
`[/Script/EngineWire.EngineWireSettings]` 写入 `NativeMCPInstructions`：每次 initialize 追加一段预算规则（search 带 limit 4–6 + maxBytes 4096；能跳 describe 就跳；list 先 summary；限制 execute 大输出）。同时 SKILL.md 也写了同样规则。更多细节/实测见 [docs/enginewire-context-budget.md](enginewire-context-budget.md)。

**重启 UE 编辑器后生效**；撤销方式/其他项目复用见 docs。

### 怎么验证

重启 UE 编辑器后，在终端运行：

```powershell
py -3 "C:\Users\pzf\Documents\deepseek-harness\default-workspace\ue-context-monitor\server\verify_enginewire_context.py"
```

它会读取项目配置 → 调 EngineWire `initialize` → 调 `tools/list` → 发一次 `search limit4 maxBytes4096`。看到：

```text
budget marker inside the config line: True
context-budget marker present: True
appended budget chars: 1181
gateway tools: ['unreal']
RESULT: PASS - budget instructions are live
```

就说明重启后的 EngineWire 把 `NativeMCPInstructions` 附进 MCP instructions 了。

### 仪表盘「优化」按钮

「UE 工具连接」下面多了一行 **EngineWire 上下文预算**：

- `未启用` → 点 **优化**：写当前项目的 `Config/DefaultGame.ini` → `NativeMCPInstructions`，提示重启 UE
- 已写入但 UE 还没重启 → `已写入 · 重启 UE 后生效`（UE 没开：`已写入 · 下次开 UE 生效`）
- UE 已重启且 initialize instructions 里检测到预算文本 → `已生效`；按钮变 **撤销**
- 项目已有自定义 `NativeMCPInstructions` → `已有自定义说明，不覆盖`，没有按钮
- 撤销只删掉 UE 续航写入的那一行，不动其他设置

状态实时来自 `build_status.enginewireBudget`；`mcp.hasContextBudget` 表示当前在跑的 EngineWire instructions 是否已经带预算文本。对应工具：`ue_enginewire_budget`（action = status / apply / revert）。

## 依赖与权限

- Python 3.11+，`Pillow`、`requests`、`tomlkit`、`pystray`；Windows 上用 `py -3` 启动
- 只读取：`~/.codex/sessions`、`~/.codex/state_5.sqlite`、`~/.codex/logs_2.sqlite`、`~/.codex/config.toml`
- 只写：
  - `<project>/.codex/config.toml`（设置阈值时）
  - `~/.codex/config.toml` 的 `projects`（把当前项目登记 trusted，Codex 才会读项目配置）
  - `~/.codex/ue-context-monitor/`（压缩缓存、hook 状态、独立窗口压图输出）
  - 桌面快捷方式（安装器）
- `PreToolUse` hook 需要用户在 Codex `/hooks` 里信任一次；只拦截模型主动的 `view_image`，不会拦你用 `/image` 或拖入的图片

## 目录

```
.codex-plugin/plugin.json     Codex 插件 manifest
.mcp.json                     本地 stdio MCP server
server/ue_context_monitor.py  MCP server（数据读取、工具）
server/dashboard.html         仪表盘 UI（MCP App + 独立窗口共用）
server/dashboard_server.py    独立窗口本地 HTTP server
hooks/hooks.json              PreToolUse / PostCompact
hooks/image_guard.py          压图与重复 view_image 拦截
skills/ue-context-monitor/    Codex skill
assets/                       图标
install.ps1 / install.cmd     一键安装
.agents/plugins/marketplace.json  本地 marketplace（可被 GitHub marketplace 使用）
```

## 已在本机验证（Codex 0.180.0）

- `codex exec --ephemeral` 新线程能发现并调用 `ue_context_status`
- 真实 code mode 的 `view_image`：第一次被 hook 改写为压缩副本；同内容第二次被 `PreToolUse` 拒绝
- 图片路径 / base64 压缩、不覆盖原图
- 阈值写入/清除/项目 trusted（临时项目）
- 独立窗口本地 HTTP 状态、压图、设置弹窗；MCP App 模拟宿主
- 安装器在临时 `CODEX_HOME` 里安装成功并 `enabled=true`

未在本机覆盖：macOS/Linux（这版按 Windows 优先做）、真实 MCP App 宿主里 `ui/message` 的发送（失败会自动退化为复制到剪贴板）。

## 本地开发 / 改界面

不是在每次改动后都要重新打包。

- **改界面**：直接改 `server/dashboard.html`。独立窗口按 `F5` 刷新即可看到（独立窗口服务从当前源码目录启动）；Codex 里的 MCP App 下次打开时会读新 HTML。
- **看原图**：压缩结果旁点 **「看原图」**，或用 `ue_open_image` 让系统看图打开原图；只开窗口，不再把原图读入 Codex 上下文。
- **改 Python 逻辑 / skill / hook**：先关掉独立窗口服务（任务管理器里结束 `dashboard_server.py` 的 `pythonw`），再双击桌面快捷方式。要更新 Codex 里的版本：**完全退出 Codex → 重新运行 `install.cmd` → 重新打开 Codex**。
- **不用重装即可测试数据层**：直接 `py -3 server/dashboard_server.py --no-browser`，浏览器访问 `http://127.0.0.1:8877/`；或运行 `py -3 server/ue_context_monitor.py` 做 stdio JSON-RPC 测试。
- **发布**：改 `.codex-plugin/plugin.json` 和 `.agents/plugins/marketplace.json` 的 version → 运行 `py -3 build_release.py`，生成 `../ue-context-monitor-<version>.zip`。

界面/安装包不是构建产物，都是直接可读的 HTML/CSS/Python；没有 React/Electron 构建步骤。

## License

MIT — 见 [LICENSE](../LICENSE)
