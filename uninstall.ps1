#requires -Version 5.1
[CmdletBinding()]
param(
    [switch]$RemoveUserData,
    [switch]$FromSetup,
    [switch]$Quiet
)

# Native commands may write to stderr; keep Continue and inspect $LASTEXITCODE.
$ErrorActionPreference = 'Continue'
$PluginRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Marketplace = 'local-tools'
$PluginIds = @('ue-context-monitor', 'image-compressor')
$LegacyMarketplace = 'ue-context-monitor'

function Step([string]$Text) {
    if (-not $Quiet) { Write-Host "`n==> $Text" -ForegroundColor Cyan }
}
function Note([string]$Text, [string]$Color = 'Gray') {
    if (-not $Quiet) { Write-Host $Text -ForegroundColor $Color }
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
function Find-CodexCli {
    if ($env:CODEX_EXE -and (Test-Path -LiteralPath $env:CODEX_EXE)) { return $env:CODEX_EXE }
    $cmd = Get-Command codex -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $candidates = @(
        (Join-Path $env:APPDATA 'npm\node_modules\@agentclientprotocol\codex-acp\node_modules\@openai\codex-win32-x64\vendor\x86_64-pc-windows-msvc\bin\codex.exe'),
        (Join-Path $env:APPDATA 'npm\node_modules\@openai\codex\vendor\x86_64-pc-windows-msvc\bin\codex.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\codex\codex.exe')
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { return $candidate }
    }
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

function Remove-OwnedShortcut {
    param([string]$ShortcutPath)
    if (-not (Test-Path -LiteralPath $ShortcutPath)) { return }
    try {
        $ws = New-Object -ComObject WScript.Shell
        $shortcut = $ws.CreateShortcut($ShortcutPath)
        $target = [string]$shortcut.TargetPath
        $arguments = [string]$shortcut.Arguments
        $root = Get-NormalizedPath $PluginRoot
        $owned = $false
        if ($target) {
            $targetPath = Get-NormalizedPath $target
            if ($targetPath -eq $root -or $targetPath.StartsWith($root + '\')) { $owned = $true }
        }
        if (-not $owned -and $arguments -and $arguments.ToLowerInvariant().Contains($root)) { $owned = $true }
        if ($owned) {
            Remove-Item -LiteralPath $ShortcutPath -Force
            Note "已移除快捷方式：$ShortcutPath"
        }
    } catch {
        Note "无法检查快捷方式（跳过）：$ShortcutPath" Yellow
    }
}

Write-Host '========================================' -ForegroundColor DarkGray
Write-Host ' UE 续航 - 卸载器' -ForegroundColor White
Write-Host '========================================' -ForegroundColor DarkGray

# ---------------------------------------------------------------------------
# 1. Remove shortcuts created by install.cmd (Inno Setup removes its own)

if (-not $FromSetup) {
    Step '清理快捷方式'
    $desktop = [Environment]::GetFolderPath('Desktop')
    Remove-OwnedShortcut (Join-Path $desktop 'UE 续航.lnk')

    $startMenu = Join-Path ([Environment]::GetFolderPath('Programs')) 'UE 续航'
    Remove-OwnedShortcut (Join-Path $startMenu 'UE 续航.lnk')
    Remove-OwnedShortcut (Join-Path $startMenu '卸载 UE 续航.lnk')
    if ((Test-Path -LiteralPath $startMenu) -and -not (Get-ChildItem -LiteralPath $startMenu -Force -ErrorAction SilentlyContinue)) {
        Remove-Item -LiteralPath $startMenu -Force -ErrorAction SilentlyContinue
    }
}

# ---------------------------------------------------------------------------
# 2. Disable automatic start

Step '清理开机启动'
try {
    $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $autostart = Get-ItemProperty -Path $runKey -Name 'UEContextMonitor' -ErrorAction SilentlyContinue
    if ($autostart) {
        Remove-ItemProperty -Path $runKey -Name 'UEContextMonitor' -ErrorAction Stop
        Note '已移除开机启动项：UEContextMonitor'
    }
} catch {
    Note "移除开机启动项失败：$($_.Exception.Message)" Yellow
}

# ---------------------------------------------------------------------------
# 3. Remove Codex plugins and marketplace only when they belong to this root

$cleanupFailed = $false
$source = Get-MarketplaceSource $Marketplace
$ownedSource = (-not $source) -or ((Get-NormalizedPath $source) -eq (Get-NormalizedPath $PluginRoot))

if (-not $ownedSource) {
    Step '保留其他安装的 Codex 集成'
    Note "local-tools marketplace 指向另一个位置：$source" Yellow
    Note '为避免破坏另一份安装，本卸载器不会删除它的插件或 marketplace。' Yellow
} else {
    Step '移除 Codex 插件与本地 marketplace'
    $codex = Find-CodexCli
    if (-not $codex) {
        Note '未找到 Codex CLI，跳过插件清理。' Yellow
    } else {
        Note "Codex: $codex"
        foreach ($pluginId in $PluginIds) {
            & $codex plugin remove "$pluginId@$Marketplace" --json 2>$null | Out-Null
        }
        & $codex plugin marketplace remove $Marketplace --json 2>$null | Out-Null

        # Legacy marketplace names from versions before 0.8.4.
        foreach ($pluginId in $PluginIds) {
            & $codex plugin remove "$pluginId@$LegacyMarketplace" --json 2>$null | Out-Null
        }
        & $codex plugin marketplace remove $LegacyMarketplace --json 2>$null | Out-Null

        try {
            $listOut = & $codex plugin list --json 2>$null | Out-String
            if ($LASTEXITCODE -eq 0 -and $listOut.Trim()) {
                $listObj = $listOut | ConvertFrom-Json
                $remaining = @($listObj.installed) | Where-Object {
                    $_.installed -and ($_.pluginId -in @('ue-context-monitor@local-tools', 'image-compressor@local-tools'))
                }
                if (@($remaining).Count -gt 0) {
                    $cleanupFailed = $true
                    Note '仍有 Codex 插件未移除。请完全退出 Codex 后重新运行卸载器。' Yellow
                }
            }
        } catch {}
        if (Get-MarketplaceSource $Marketplace) {
            $cleanupFailed = $true
            Note 'local-tools marketplace 仍存在于 Codex 配置中。请完全退出 Codex 后重新运行卸载器。' Yellow
        }
    }
}

# ---------------------------------------------------------------------------
# 4. Optional data removal

$dataHome = if ($env:UE_CONTEXT_MONITOR_DATA) { $env:UE_CONTEXT_MONITOR_DATA } else { Join-Path $HOME '.codex\ue-context-monitor' }
if ($RemoveUserData) {
    Step '删除本地数据'
    if (Test-Path -LiteralPath $dataHome) {
        Remove-Item -LiteralPath $dataHome -Recurse -Force -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath $dataHome) {
            $cleanupFailed = $true
            Note "无法完整删除本地数据：$dataHome" Yellow
        } else {
            Note "已删除：$dataHome"
        }
    }
    try { Remove-Item -Path 'HKCU:\Software\UE Context Monitor\ue-survival' -Recurse -Force -ErrorAction SilentlyContinue } catch {}
} elseif (-not $FromSetup) {
    Note ''
    Note "本地历史与图片缓存保留在：$dataHome" DarkGray
    Note '如需一并删除，请运行：uninstall.cmd -RemoveUserData' DarkGray
}

# ---------------------------------------------------------------------------

if ($cleanupFailed) {
    Note ''
    Note '卸载完成，但 Codex 集成没有完全移除。请完全退出 Codex 后重新运行本卸载器。' Yellow
    exit 1
}
Note ''
Note '卸载完成。' Green
if (-not $FromSetup) {
    Note '源码/便携目录不会被自动删除，请按需自行删除。' DarkGray
}
exit 0
