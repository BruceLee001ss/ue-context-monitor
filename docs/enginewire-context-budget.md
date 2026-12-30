# EngineWire gateway 上下文优化

这条优化针对当前项目启用的 **EngineWire 0.6.0**（Unreal Engine 5.8，native HTTP `http://127.0.0.1:3000/mcp`）。

## 它的 MCP 说明（读源码/ServerInfo.json 得到）

- 对外只有 **1 个工具 `unreal`**，4 个操作：`search` / `describe` / `execute` / `configure`。
- `initialize` 的 instructions 2,918 字符；gateway description 1,491 字符；inputSchema 文字约 2,100 字符。
- `search` 默认 `limit=12`，响应预算是 **24,576 字节**（可传 `maxBytes` 512–262144 缩小）。
- `describe` 默认 20 条 action row；可以传 `capability` / `tool`+`action` / `param` 定点查。
- 搜索行若带 `signature` + `executeCall` 可以跳过 describe。

## 当前会话的实测（126 次 enginewire.unreal 调用）

- 返回文本累计 **736,272 字符 ≈ 18.4 万 tokens**（execute 86 次 = 55.8 万字符）
- 最大的是：4 次 `inspect.query_object` `lookup:"list", limit:100` ≈ 6 万字符/次
- 4 次 `control_actor.list limit:100` ≈ 5.7 万字符/次
- `control_actor.list` 用 `params.summary=true` 只要 **2,216 字符** —— 约 25 倍差距
- describe 最大 14,722 字符；search 最大 6,620（都传了 limit 5–10，但一次都没传 maxBytes）

## 已落地的规则

### 1. 写进项目的 EngineWire Server Instructions

`D:\Project\UE5\MCP\Config\DefaultGame.ini` 的
`[/Script/EngineWire.EngineWireSettings]` 下新增了 `NativeMCPInstructions="..."`。
重启 UE 编辑器后，它会被追加到每次 MCP initialize 的 instructions 里。

规则要点：

- search 带 `limit` 4–6、`maxBytes` 4096；query 2–4 词 + domain/tool/effect 过滤
- 有 `signature` + `executeCall` 就跳过 describe
- list 读取先用 `summary:true`；否则过滤 + limit ≤ 20
- `inspect.query_object` 的 `lookup:"list"` 是同一份完整 actor 列表 → 用 actor 级 metadata / bounding_box / export
- 复用已有结果，不重复 search/describe/execute；读 warnings

备份：`DefaultGame.ini.before-enginewire-context-budget.bak`（workspace 根目录）。
要撤销：恢复备份或删掉 `NativeMCPInstructions` 一行，然后重启 UE。

### 2. SKILL.md

`plugins/ue-context-monitor/skills/ue-context-monitor/SKILL.md` 增加了同样的 **EngineWire `unreal` gateway context budget** 规则。

### 3. 自己的 MCP initialize instructions

UE 续航的 initialize instructions 也附了一句 EngineWire 的 limit/maxBytes/summary 提示。

## 给其他 UE 项目的写法

把 `DefaultGame.ini` 的 EngineWire section 加上：

```ini
[/Script/EngineWire.EngineWireSettings]
bEnableNativeMCP=True
NativeMCPInstructions="UE Context Monitor budget for the unreal gateway: ..."
```

完整字符串见本机 `D:\Project\UE5\MCP\Config\DefaultGame.ini`；或直接把本文件里的规则要点交给 Codex/MCP 使用。

**重启 UE 编辑器后生效。**

## 0.4.0：仪表盘按钮

「UE 工具连接」下方新增 **EngineWire 上下文预算** 行：

- `未启用` → 点「优化」写 `NativeMCPInstructions`（只写一行，自动跳过已有自定义值）
- `已写入 · 重启 UE 后生效` / `下次开 UE 生效` / `已生效`
- `已生效` 时按钮为「撤销」：只删除 UE 续航写入的那一行；有额外内容或自定义值时不自动动
- 后端工具 `ue_enginewire_budget`（status / apply / revert）与 UI 共用同一套逻辑

状态来自 `build_status.enginewireBudget` 与 `mcp.hasContextBudget`（probe_mcp 现在会从 initialize 的 instructions 读取长度和 marker）。
