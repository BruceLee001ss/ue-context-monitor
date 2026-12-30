#requires -Version 5.1
[CmdletBinding()]
param(
    [switch]$SkipDependencies,
    [switch]$NoShortcut
)

# Native commands (codex.exe / pip) write warnings to stderr. Windows
# PowerShell turns redirected stderr into terminating errors when this is
# Stop, so use Continue and check $LASTEXITCODE explicitly instead.
$ErrorActionPreference = 'Continue'
$PluginRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Marketplace = 'local-tools'
$PluginIds = @('ue-context-monitor', 'image-compressor')
$CodexStateHelper = Join-Path $PluginRoot 'installer\codex_state.py'
$UninstallCmd = Join-Path $PluginRoot 'uninstall.cmd'

function Step([string]$Text) { Write-Host "`n==> $Text" -ForegroundColor Cyan }
function Fail([string]$Text) {
    Write-Host "`n[错误] $Text" -ForegroundColor Red
    exit 1
}

function Get-ConfigPath {
    if ($env:CODEX_HOME) { return (Join-Path $env:CODEX_HOME 'config.toml') }
    return (Join-Path $HOME '.codex\config.toml')
}

function Get-TomlSectionBody {
    param([string]$Text, [string]$Header)
    $pattern = '(?ms)^' + [regex]::Escape($Header) + '[ \t]*\r?\n(.*?)(?=^\[|\z)'
    $match = [regex]::Match($Text, $pattern)
    if (-not $match.Success) { return $null }
    return $match.Groups[1].Value
}

function Get-MarketplaceSource {
    param([string]$Name)
    $config = Get-ConfigPath
    if (-not (Test-Path -LiteralPath $config)) { return $null }
    try {
        $text = [IO.File]::ReadAllText($config, [Text.Encoding]::UTF8)
    } catch {
        return $null
    }
    $body = Get-TomlSectionBody -Text $text -Header "[marketplaces.$Name]"
    if ($null -eq $body) { return $null }
    $match = [regex]::Match($body, '(?m)^\s*source\s*=\s*(?:"([^"]*)"|''([^'']*)'')')
    if (-not $match.Success) { return $null }
    if ($match.Groups[1].Success) { return $match.Groups[1].Value }
    return $match.Groups[2].Value
}

function Get-NormalizedPath {
    param([string]$Path)
    if (-not $Path) { return '' }
    $value = $Path.Trim()
    if ($value.StartsWith('\\?\')) { $value = $value.Substring(4) }
    try { $value = [IO.Path]::GetFullPath($value) } catch {}
    return $value.TrimEnd('\', '/').ToLowerInvariant()
}

Write-Host '========================================' -ForegroundColor DarkGray
Write-Host ' UE 续航 - Codex 插件安装器' -ForegroundColor White
Write-Host '========================================' -ForegroundColor DarkGray
Write-Host "插件目录: $PluginRoot"

# ---------------------------------------------------------------------------
# 1. Python 3.11+ (needs tomllib for TOML reading)

Step '检查 Python 3.11+'

function Test-PythonCandidate {
    param([string]$Exe, [string[]]$Prefix = @())
    if (-not $Exe -or -not (Test-Path -LiteralPath $Exe)) { return $null }
    try {
        $probe = 'import sys; print(sys.executable); print(sys.version_info[0] * 100 + sys.version_info[1])'
        $out = & $Exe @Prefix -c $probe 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
        $lines = @($out)
        $ver = [int]$lines[-1]
        if ($ver -lt 311) { return $null }
        return @{ Exe = $Exe; Prefix = $Prefix; SystemExe = [string]$lines[0]; Version = $ver }
    } catch {
        return $null
    }
}

$py = $null
if ($env:UE_CONTEXT_MONITOR_PYTHON) {
    $py = Test-PythonCandidate -Exe $env:UE_CONTEXT_MONITOR_PYTHON
}
if (-not $py) {
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($pyLauncher) { $py = Test-PythonCandidate -Exe $pyLauncher.Source -Prefix @('-3') }
}
if (-not $py) {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pyCmd) { $py = Test-PythonCandidate -Exe $pyCmd.Source }
}

if (-not $py) {
    Fail @'
未找到 Python 3.11+。
请先安装 Python 3.12（安装时勾选 "Add python.exe to PATH"）：
  https://www.python.org/downloads/windows/
安装后重新双击 install.cmd。
（也可以在环境变量 UE_CONTEXT_MONITOR_PYTHON 中指定 python.exe 的完整路径。）
'@
}
$pyPrefix = @($py.Prefix)
Write-Host "Python: $($py.SystemExe) (版本号 $($py.Version))" -ForegroundColor Green

# ---------------------------------------------------------------------------
# 2. Python dependencies

if (-not $SkipDependencies) {
    Step '安装 Python 依赖 (Pillow / requests / tomlkit / pystray)'
    & $py.Exe @pyPrefix -m pip install --user --disable-pip-version-check --quiet pillow requests tomlkit pystray
    if ($LASTEXITCODE -ne 0) {
        Fail 'pip 安装依赖失败。请检查网络或 Python 的 pip，然后重试。'
    }
}
& $py.Exe @pyPrefix -c 'import PIL, requests, tomlkit, pystray' 2>$null
if ($LASTEXITCODE -ne 0) {
    Fail '依赖没有安装完整。请先手动运行：python -m pip install --user pillow requests tomlkit pystray'
}
Write-Host 'Pillow / requests / tomlkit / pystray: OK' -ForegroundColor Green

# ---------------------------------------------------------------------------
# 3. Find Codex CLI (PATH, npm codex-acp bundle, or Codex Desktop's bundled exe)

Step '查找 Codex CLI'

function Find-CodexCli {
    if ($env:CODEX_EXE -and (Test-Path -LiteralPath $env:CODEX_EXE)) { return $env:CODEX_EXE }
    $cmd = Get-Command codex -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $candidates = @(
        (Join-Path $env:APPDATA 'npm\node_modules\@agentclientprotocol\codex-acp\node_modules\@openai\codex-win32-x64\vendor\x86_64-pc-windows-msvc\bin\codex.exe'),
        (Join-Path $env:APPDATA 'npm\node_modules\@openai\codex\vendor\x86_64-pc-windows-msvc\bin\codex.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\codex\codex.exe')
    )
    foreach ($c in $candidates) {
        if ($c -and (Test-Path -LiteralPath $c)) { return $c }
    }

    # Codex Desktop (MSIX) bundles the CLI under app\resources\codex.exe.
    $winApps = Join-Path $env:ProgramFiles 'WindowsApps'
    if (Test-Path -LiteralPath $winApps) {
        $pkgs = Get-ChildItem -LiteralPath $winApps -Directory -Filter 'OpenAI.Codex_*_x64__*' -ErrorAction SilentlyContinue |
            Sort-Object LastWriteTime -Descending
        foreach ($pkg in $pkgs) {
            $exe = Join-Path $pkg.FullName 'app\resources\codex.exe'
            if (Test-Path -LiteralPath $exe) { return $exe }
        }
    }
    return $null
}

$codex = Find-CodexCli
if (-not $codex) {
    Fail @'
未找到 Codex CLI。
请安装 Codex 桌面版或 Codex CLI（npm install -g @openai/codex），
或者设置环境变量 CODEX_EXE 指向 codex.exe 的完整路径，然后重新运行 install.cmd。
'@
}
Write-Host "Codex: $codex" -ForegroundColor Green

$running = Get-Process -Name codex -ErrorAction SilentlyContinue
if ($running) {
    Write-Host "`n[提示] 检测到 Codex 正在运行。安装/更新插件后需要完全退出并重新打开 Codex 桌面版；" -ForegroundColor Yellow
    Write-Host "       如果安装时报告缓存被占用，请先彻底退出 Codex，再重新双击 install.cmd。" -ForegroundColor Yellow
}

# ---------------------------------------------------------------------------
# 4. Register the local marketplace and install/update the plugins

$expectedRoot = Get-NormalizedPath $PluginRoot
$existingSource = Get-MarketplaceSource $Marketplace
$marketplaceState = 'missing'
if ($existingSource) {
    if ((Get-NormalizedPath $existingSource) -eq $expectedRoot) { $marketplaceState = 'match' }
    else { $marketplaceState = 'foreign' }
}

if ($marketplaceState -eq 'foreign') {
    Step 'Codex 插件由其他目录管理'
    Write-Host '检测到 local-tools marketplace 指向另一个位置：' -ForegroundColor Yellow
    Write-Host "  $existingSource" -ForegroundColor DarkGray
    Write-Host '本次安装保留现有 Codex 插件，不覆盖、不重装，也不影响当前插件缓存和 hook 信任。' -ForegroundColor Yellow
    Write-Host '如需由本次安装接管插件，请先在原位置卸载 Codex 插件，再重新运行本安装器。' -ForegroundColor DarkGray
} else {
    if (-not (Test-Path -LiteralPath $CodexStateHelper)) {
        Fail "缺少安装器辅助文件：$CodexStateHelper"
    }
    $scopeState = Join-Path ([IO.Path]::GetTempPath()) ('ucm-plugin-scope-' + [guid]::NewGuid().ToString('N') + '.json')
    & $py.Exe @pyPrefix $CodexStateHelper snapshot $scopeState @PluginIds
    if ($LASTEXITCODE -ne 0) {
        Fail '无法记录 Codex 插件当前的开关状态。请检查 config.toml 是否可读，然后重试。'
    }

    function Restore-PluginScope {
        & $py.Exe @pyPrefix $CodexStateHelper restore $scopeState 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Host '[提示] 未能在插件更新后恢复原有全局开关；项目级启用配置不受影响。' -ForegroundColor Yellow
        }
    }

    if ($marketplaceState -eq 'missing') {
        Step '注册本地插件市场'
        $marketplaceOut = & $codex plugin marketplace add $PluginRoot --json 2>&1 | Out-String
        if ($LASTEXITCODE -ne 0) {
            # Re-running the installer on an already-added marketplace is expected to fail.
            Write-Host $marketplaceOut.Trim() -ForegroundColor DarkGray
            Write-Host '（如果该 marketplace 已存在，会忽略这个错误并继续）' -ForegroundColor DarkGray
        }
    } else {
        Step '本地插件市场已指向当前安装位置'
        Write-Host "local-tools -> $PluginRoot" -ForegroundColor Green
    }

    # 0.8.4 renamed the marketplace from ue-context-monitor to local-tools. Remove
    # legacy plugin registrations/cache entries when possible; if Codex is holding
    # the old cache, the caller is already warned to quit and retry.
    Step '清理旧版 marketplace 登记（如有）'
    $legacyMarketplace = 'ue-context-monitor'
    foreach ($legacyId in @('ue-context-monitor', 'image-compressor')) {
        & $codex plugin remove "$legacyId@$legacyMarketplace" --json 2>$null | Out-Null
    }
    & $codex plugin marketplace remove $legacyMarketplace --json 2>$null | Out-Null

    function Get-InstalledPluginRecord {
        param([string]$Id)
        try {
            $listOut = & $codex plugin list --json 2>$null | Out-String
            if ($LASTEXITCODE -ne 0 -or -not $listOut.Trim()) { return $null }
            $listObj = $listOut | ConvertFrom-Json
            return @($listObj.installed) | Where-Object { $_.pluginId -eq "$Id@$Marketplace" -and $_.installed } | Select-Object -First 1
        } catch {
            return $null
        }
    }

    function Install-CodexPlugin {
        param([string]$Id)
        Step "检查 $Id 插件"
        $manifest = Join-Path $PluginRoot "plugins\$Id\.codex-plugin\plugin.json"
        $wantedVersion = [string](Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json).version
        $current = Get-InstalledPluginRecord -Id $Id
        if ($current -and [string]$current.version -eq $wantedVersion) {
            Write-Host "插件 $Id 已是 $wantedVersion，跳过重装（保留当前缓存和 hook 信任）。" -ForegroundColor Green
            Restore-PluginScope
            return
        }

        $addOut = & $codex plugin add "$Id@$Marketplace" --json 2>&1 | Out-String
        $addCode = $LASTEXITCODE
        Restore-PluginScope
        if ($addOut) { Write-Host $addOut.Trim() -ForegroundColor DarkGray }

        if ($addCode -ne 0) {
            # If Codex is running and an old copy is already installed, the cache can
            # be locked. Report accurately and ask for a full restart.
            $installed = $false
            $match = Get-InstalledPluginRecord -Id $Id
            if ($match) { $installed = $true }

            if ($installed) {
                Write-Host "`n插件 $Id 已存在于 Codex 中，但这次更新没有写入缓存（通常是 Codex 正在占用）。" -ForegroundColor Yellow
                Write-Host '请完全退出 Codex 桌面版后，再次双击 install.cmd。' -ForegroundColor Yellow
            } else {
                Fail "安装 $Id 失败。请把上面的错误信息发给插件作者；常见原因是 Codex 正在运行导致插件缓存被占用，退出 Codex 后重试。"
            }
        } else {
            Write-Host "插件 $Id 安装命令已成功。" -ForegroundColor Green
        }
    }

    Step '安装或更新 UE 续航 与 图片压缩 插件'
    foreach ($pluginId in $PluginIds) {
        Install-CodexPlugin -Id $pluginId
    }
    Restore-PluginScope
    Remove-Item -LiteralPath $scopeState -Force -ErrorAction SilentlyContinue
}

# ---------------------------------------------------------------------------
# 5. Desktop / Start Menu shortcuts

if (-not $NoShortcut) {
    Step '创建快捷方式'
    $nativeExe = Join-Path $PluginRoot 'dist\UE-Context-Monitor\UE-Context-Monitor.exe'
    $pythonw = Join-Path (Split-Path -Parent $py.SystemExe) 'pythonw.exe'
    $server = Join-Path $PluginRoot 'server\dashboard_server.py'
    $icon = Join-Path $PluginRoot 'assets\icon.ico'
    if ((Test-Path -LiteralPath $nativeExe) -or ((Test-Path -LiteralPath $pythonw) -and (Test-Path -LiteralPath $server))) {
        try {
            $target = $null
            $arguments = ''
            $workingDirectory = $PluginRoot
            $shortcutIcon = $icon
            $description = 'UE 续航 - standalone dashboard'
            if (Test-Path -LiteralPath $nativeExe) {
                $target = $nativeExe
                $workingDirectory = Split-Path -Parent $nativeExe
                $shortcutIcon = $nativeExe
                $description = 'UE 续航 - 原生桌面 App'
            } else {
                $target = $pythonw
                $arguments = '"' + $server + '" --tray'
            }

            $desktop = [Environment]::GetFolderPath('Desktop')
            $startMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'UE 续航'
            $ws = New-Object -ComObject WScript.Shell
            New-Item -ItemType Directory -Force -Path $startMenu | Out-Null

            foreach ($shortcutPath in @((Join-Path $desktop 'UE 续航.lnk'), (Join-Path $startMenu 'UE 续航.lnk'))) {
                $shortcut = $ws.CreateShortcut($shortcutPath)
                $shortcut.TargetPath = $target
                $shortcut.Arguments = $arguments
                $shortcut.WorkingDirectory = $workingDirectory
                $shortcut.IconLocation = "$shortcutIcon,0"
                $shortcut.Description = $description
                $shortcut.Save()
            }

            if (Test-Path -LiteralPath $UninstallCmd) {
                $uninstall = $ws.CreateShortcut((Join-Path $startMenu '卸载 UE 续航.lnk'))
                $uninstall.TargetPath = $UninstallCmd
                $uninstall.Arguments = ''
                $uninstall.WorkingDirectory = $PluginRoot
                $uninstall.IconLocation = "$shortcutIcon,0"
                $uninstall.Description = '卸载 UE 续航并清理 Codex 集成'
                $uninstall.Save()
            }
            Write-Host '桌面与开始菜单快捷方式已创建：UE 续航' -ForegroundColor Green
        } catch {
            Write-Host "创建快捷方式失败（不影响插件）：$($_.Exception.Message)" -ForegroundColor Yellow
        }
    } else {
        Write-Host '没有找到原生 App 或旧版 pythonw.exe，跳过桌面快捷方式。' -ForegroundColor Yellow
    }
}

# ---------------------------------------------------------------------------
Write-Host "`n========================================" -ForegroundColor DarkGray
Write-Host ' 安装完成' -ForegroundColor Green
Write-Host '========================================' -ForegroundColor DarkGray
Write-Host '接下来：'
Write-Host '  1. 完全退出并重新打开 Codex 桌面版'
Write-Host '  2. 在 Codex 桌面版打开 设置 → 钩子（Hooks），审核并信任 图片压缩（CLI 才用 /hooks）'
Write-Host '     （图片压缩与 UE 续航 现在是两个独立插件，可在插件页分别开关）'
Write-Host '  3. 新开对话，输入：看下 UE 续航'
Write-Host '     （返回短文字摘要；要打开完整界面，说：打开 UE 仪表盘）'
Write-Host '  4. 压图测试：这张图太大，先压一下再看'
Write-Host '  5. 从桌面或开始菜单打开 UE 续航 原生 App'
Write-Host ''
Write-Host '设置自动压缩阈值：先打开仪表盘或独立窗口 → 设置 → 保存；新对话生效。'
Write-Host ''
