# Windows 安装器

`UE-Context-Monitor.iss` 使用 Inno Setup 6 生成正式 Setup EXE，构建命令：

```powershell
python native/build.py
python build_installer.py
```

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

## 未签名提示

Setup EXE 和便携版一样没有代码签名。Windows SmartScreen 或企业安全策略可能要求用户确认。
本项目不会绕过系统安全提示；代码签名需要在发布环境配置证书。

## 翻译文件

`ChineseSimplified.isl` 来自 Inno Setup 官方仓库的 `is-6_7_3` 标签：
<https://github.com/jrsoftware/issrc/blob/is-6_7_3/Files/Languages/Unofficial/ChineseSimplified.isl>。
文件保留原始维护者信息。
