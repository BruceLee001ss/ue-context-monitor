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

function Step([string]$Text) { Write-Host "`n==> $Text" -ForegroundColor Cyan }
function Fail([string]$Text) {
    Write-Host "`n[错误] $Text" -ForegroundColor Red
    exit 1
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
# 4. Register the local marketplace and install the plugin

Step '注册本地插件市场'
$marketplaceOut = & $codex plugin marketplace add $PluginRoot --json 2>&1 | Out-String
$marketplaceCode = $LASTEXITCODE
if ($marketplaceCode -ne 0) {
    # Re-running the installer on an already-added marketplace is expected to fail.
    Write-Host $marketplaceOut.Trim() -ForegroundColor DarkGray
    Write-Host '（如果该 marketplace 已存在，会忽略这个错误并继续）' -ForegroundColor DarkGray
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

function Install-CodexPlugin {
    param([string]$Id)
    Step "安装 $Id 插件"
    $addOut = & $codex plugin add "$Id@$Marketplace" --json 2>&1 | Out-String
    $addCode = $LASTEXITCODE
    if ($addOut) { Write-Host $addOut.Trim() -ForegroundColor DarkGray }

    if ($addCode -ne 0) {
        # If Codex is running and an old copy is already installed, the cache can
        # be locked. Report accurately and ask for a full restart.
        $installed = $false
        try {
            $listOut = & $codex plugin list --json 2>$null | Out-String
            $listObj = $listOut | ConvertFrom-Json
            $match = @($listObj.installed) | Where-Object { $_.name -eq $Id -and $_.installed } | Select-Object -First 1
            if ($match) { $installed = $true }
        } catch {}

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

Step '安装 UE 续航 与 图片压缩 插件'
foreach ($pluginId in $PluginIds) {
    Install-CodexPlugin -Id $pluginId
}

# ---------------------------------------------------------------------------
# 5. Desktop shortcut for the standalone window

if (-not $NoShortcut) {
    Step '创建桌面快捷方式'
    $nativeExe = Join-Path $PluginRoot 'dist\UE-Context-Monitor\UE-Context-Monitor.exe'
    $pythonw = Join-Path (Split-Path -Parent $py.SystemExe) 'pythonw.exe'
    $server = Join-Path $PluginRoot 'server\dashboard_server.py'
    $icon = Join-Path $PluginRoot 'assets\icon.ico'
    if ((Test-Path -LiteralPath $nativeExe) -or ((Test-Path -LiteralPath $pythonw) -and (Test-Path -LiteralPath $server))) {
        try {
            $desktop = [Environment]::GetFolderPath('Desktop')
            $ws = New-Object -ComObject WScript.Shell
            $shortcut = $ws.CreateShortcut((Join-Path $desktop 'UE 续航.lnk'))
            if (Test-Path -LiteralPath $nativeExe) {
                $shortcut.TargetPath = $nativeExe
                $shortcut.Arguments = ''
                $shortcut.WorkingDirectory = Split-Path -Parent $nativeExe
                $shortcut.IconLocation = "$nativeExe,0"
                $shortcut.Description = 'UE 续航 - 原生桌面 App'
            } else {
                $shortcut.TargetPath = $pythonw
                $shortcut.Arguments = '"' + $server + '" --tray'
                $shortcut.WorkingDirectory = $PluginRoot
                if (Test-Path -LiteralPath $icon) { $shortcut.IconLocation = "$icon,0" }
                $shortcut.Description = 'UE 续航 - standalone dashboard'
            }
            $shortcut.Save()
            Write-Host "桌面快捷方式已创建：UE 续航" -ForegroundColor Green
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
Write-Host '  5. 双击桌面 UE 续航 可打开原生 App'
Write-Host ''
Write-Host '设置自动压缩阈值：先打开仪表盘或独立窗口 → 设置 → 保存；新对话生效。'
Write-Host ''
