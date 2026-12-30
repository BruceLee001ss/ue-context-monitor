# Windows 安装器

`UE-Context-Monitor.iss` 使用 Inno Setup 6 生成 Setup EXE；`build_msi.py` 使用 WiX Toolset 3.14.1 生成 MSI 兼容安装器。两种安装器使用相同的安装目录和文件布局，**二选一**，不要同时安装。构建命令：

```powershell
python native/build.py
python build_installer.py
python build_msi.py
```

MSI 构建需要 WiX 3.14.1：下载 [wix314-binaries.zip](https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip) 并解压，然后把 `WIX_BIN` 指向含 `candle.exe` 的目录。该压缩包的 SHA-256 为 `6ac824e1642d6f7277d0ed7ea09411a508f6116ba6fae0aa5f2c7daa2ff43d31`。

安装器安装到 `%LOCALAPPDATA%\Programs\UE-Context-Monitor`（按用户安装，不需要管理员权限），
并创建开始菜单快捷方式、可选桌面快捷方式，以及 Windows“设置 → 应用”里的卸载入口。

## Codex 插件处理

- 安装器运行 `install.ps1` 安装或更新两个 Codex 插件。
- 如果 `local-tools` marketplace 已由其他位置（例如源码目录）管理，安装器会保留它，不覆盖、不重装。
- 升级前会保存用户级 `enabled` 开关，安装完成后恢复。因此“UE 续航只在 UE 项目启用”不会在升级时变成全局启用。
- 已安装且版本相同的插件会跳过重装。图片压缩插件当前仍为 0.8.4，升级其他部分不会改变它的缓存或 hook 信任。

## 卸载逻辑

Setup 自带的卸载器负责删除安装目录、开始菜单/桌面快捷方式和 Windows 安装登记。卸载时还会调用
`uninstall.ps1`：

- 只在 `local-tools` marketplace 指向本安装目录时移除 Codex 插件和 marketplace。
- 移除原生 App 的开机启动项（`UEContextMonitor`）。
- 默认保留 `%USERPROFILE%\.codex\ue-context-monitor` 中的历史、图片和窗口状态。命令行可加
  `-RemoveUserData` 一并删除。
- 源码/便携安装可使用仓库根目录的 `uninstall.cmd`，它不会删除源码目录。

## MSI 兼容安装器

`build_msi.py` 生成的 `UE-Context-Monitor-<version>.msi` 由 Windows Installer（`msiexec.exe`）执行：

- 使用 WixUI 官方简体中文界面，按当前用户安装到 `%LOCALAPPDATA%\Programs\UE-Context-Monitor`，不需要管理员权限。
- 创建开始菜单（应用、安装或修复 Codex 插件、卸载）、桌面快捷方式和 Windows“设置 → 应用”的卸载登记。
- 与 Setup EXE 不同，MSI 不在安装向导中自动运行 `install.ps1`；需要 Codex 插件时，从开始菜单运行“安装或修复 Codex 插件”。
- 卸载时调用安装目录里的 `uninstall.ps1 -FromSetup -Quiet`，只清理本安装目录拥有的 Codex 集成和 marketplace，并移除开机启动项；其他目录管理的集成与用户数据保留。
- MSI 同样没有代码签名。

已在火绒安全软件 6.0.12.0 运行的环境中验证：Inno Setup 的未签名加载器在创建 `%TEMP%\is-*.tmp` 时连续返回“错误 5：拒绝访问”，而同一台机器上 MSI 可以完成静默安装、创建快捷方式和卸载登记，并能完整卸载。火绒的 HIPS 服务与内核驱动在“退出”托盘后仍可能继续拦截，加入普通信任区也不一定能放行未签名的 Setup EXE；遇到该错误时请改用 MSI，或由用户本人选择临时卸载/调整火绒。

## 未签名提示

Setup EXE、MSI 和便携版一样没有代码签名。Windows SmartScreen 或企业安全策略可能要求用户确认。
本项目不会绕过系统安全提示；代码签名需要在发布环境配置证书。

## 翻译文件

`ChineseSimplified.isl` 来自 Inno Setup 官方仓库的 `is-6_7_3` 标签：
<https://github.com/jrsoftware/issrc/blob/is-6_7_3/Files/Languages/Unofficial/ChineseSimplified.isl>。
文件保留原始维护者信息。
