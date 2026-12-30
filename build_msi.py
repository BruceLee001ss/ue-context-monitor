#!/usr/bin/env python3
"""Build the Windows Installer (.msi) package with WiX Toolset 3.14.1.

The MSI is an alternative to the Inno Setup EXE.  It installs the same files
for the current user and is executed by the signed Windows Installer service,
which also makes it usable on machines where third-party HIPS products block
unsigned Inno Setup installers from extracting into %TEMP%.

Usage:
    python native/build.py
    python build_msi.py

WiX is not installed by this project.  Download wix314-binaries.zip from:
    https://github.com/wixtoolset/wix3/releases/tag/wix3141rtm
and set WIX_BIN to the directory containing candle.exe and light.exe.

Output:
    dist/installer/UE-Context-Monitor-<version>.msi
    ../UE-Context-Monitor-<version>.msi
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parent

WIX_VERSION = "3.14.1"
WIX_URL = "https://github.com/wixtoolset/wix3/releases/download/wix3141rtm/wix314-binaries.zip"
WIX_SHA256 = "6ac824e1642d6f7277d0ed7ea09411a508f6116ba6fae0aa5f2c7daa2ff43d31"

# Keep this constant across releases: Windows Installer uses it to find and
# replace older MSI installations even though each release has a new ProductCode.
UPGRADE_CODE = "{969007A7-BFFB-4A2B-9C7B-E019D863E904}"
PLUGIN_IDS = ("ue-context-monitor", "image-compressor")
IGNORED_NAMES = {"__pycache__", ".DS_Store", "Thumbs.db"}
IGNORED_SUFFIXES = {".pyc", ".pyo"}

COPY_FILES = (
    ("install.ps1", "install.ps1"),
    ("install.cmd", "install.cmd"),
    ("uninstall.ps1", "uninstall.ps1"),
    ("uninstall.cmd", "uninstall.cmd"),
    ("installer/codex_state.py", "installer/codex_state.py"),
    ("assets/icon.ico", "assets/icon.ico"),
    ("LICENSE", "LICENSE"),
    ("THIRD_PARTY_NOTICES.md", "THIRD_PARTY_NOTICES.md"),
    (".agents/plugins/marketplace.json", ".agents/plugins/marketplace.json"),
)

LICENSE_NOTICE = """UE 续航 安装程序

本安装程序用于安装 UE 续航 原生桌面 App、本地 Codex 集成脚本和相关文件。

UE 续航 按 MIT License 发布。完整条款见安装目录中的 LICENSE。

本软件按“原样”提供，不附带任何明示或暗示的担保。
"""


def find_wix_bin() -> Path | None:
    candidates: list[Path] = []
    if os.environ.get("WIX_BIN"):
        candidates.append(Path(os.environ["WIX_BIN"]))
    if os.environ.get("WIX"):
        candidates.append(Path(os.environ["WIX"]))
    for command in ("candle.exe", "candle"):
        found = shutil.which(command)
        if found:
            candidates.append(Path(found).resolve().parent)
    for candidate in candidates:
        if (candidate / "candle.exe").is_file() and (candidate / "light.exe").is_file():
            return candidate
    return None


def numeric_version(version: str) -> str:
    parts = []
    for part in version.split("."):
        match = re.match(r"^(\d+)", part)
        if match:
            parts.append(match.group(1))
    if len(parts) < 2:
        raise ValueError(f"无效版本号：{version}")
    parts.extend(["0"] * (3 - len(parts)))
    return ".".join(parts[:3])


def _ignored(_directory: str, names: list[str]) -> set[str]:
    return {
        name
        for name in names
        if name in IGNORED_NAMES or Path(name).suffix.lower() in IGNORED_SUFFIXES
    }


def stage_payload() -> Path:
    """Mirror the files installed by the Inno Setup EXE into a build directory."""
    build_dir = ROOT / "build" / "msi"
    payload = build_dir / "payload"
    if payload.exists():
        shutil.rmtree(payload)
    payload.mkdir(parents=True)

    native_source = ROOT / "dist" / "UE-Context-Monitor"
    if not (native_source / "UE-Context-Monitor.exe").is_file():
        raise FileNotFoundError("native app build is missing; run: python native/build.py")

    detached = {native_source: payload / "dist" / "UE-Context-Monitor"}
    for plugin_id in PLUGIN_IDS:
        detached[ROOT / "plugins" / plugin_id] = payload / "plugins" / plugin_id

    for source, target in detached.items():
        if not source.is_dir():
            raise FileNotFoundError(f"missing installer payload directory: {source.relative_to(ROOT)}")
        shutil.copytree(source, target, ignore=_ignored)

    for source_relative, target_relative in COPY_FILES:
        source = ROOT / source_relative
        if not source.is_file():
            raise FileNotFoundError(f"missing installer input: {source_relative}")
        target = payload / target_relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    return payload


def rtf_escape(text: str) -> str:
    pieces: list[str] = []
    for char in text:
        code = ord(char)
        if char in "\\{}":
            pieces.append("\\" + char)
        elif char == "\n":
            pieces.append("\\par\n")
        elif char == "\r":
            continue
        elif 32 <= code < 127:
            pieces.append(char)
        else:
            units = int.from_bytes(char.encode("utf-16-le"), "little")
            values = [units & 0xFFFF] if units <= 0xFFFF else []
            if not values:
                data = char.encode("utf-16-le")
                values = [int.from_bytes(data[index : index + 2], "little") for index in range(0, len(data), 2)]
            for value in values:
                if value > 32767:
                    value -= 65536
                pieces.append(f"\\u{value}?")
    return "".join(pieces)


def render_license_rtf() -> str:
    return (
        "{\\rtf1\\ansi\\ansicpg936\\deff0{\\fonttbl{\\f0\\fnil\\fcharset134 Microsoft YaHei;}}"
        "\\viewkind4\\uc1\\pard\\fs28 " + rtf_escape(LICENSE_NOTICE) + "}"
    )


class DirectoryNode:
    def __init__(self, directory_id: str, name: str):
        self.id = directory_id
        self.name = name
        self.children: dict[str, DirectoryNode] = {}
        self.files: list[tuple[str, str]] = []


def build_directory_tree(files: list[str]) -> DirectoryNode:
    root = DirectoryNode("INSTALLFOLDER", "UE-Context-Monitor")
    counter = 0
    for relative in files:
        parts = relative.split("/")
        node = root
        for part in parts[:-1]:
            child = node.children.get(part)
            if child is None:
                counter += 1
                child = DirectoryNode(f"Dir{counter:04d}", part)
                node.children[part] = child
            node = child
        node.files.append((parts[-1], relative))
    return root


def _directory_xml(node: DirectoryNode, indent: str) -> list[str]:
    lines = [f"{indent}<Directory Id={quoteattr(node.id)} Name={quoteattr(node.name)}>"]
    for child in sorted(node.children.values(), key=lambda item: item.name):
        lines.extend(_directory_xml(child, indent + "  "))
    lines.append(f"{indent}</Directory>")
    return lines


def _component_guid(relative: str) -> str:
    value = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/BruceLee001ss/ue-context-monitor/msi/" + relative)
    return "{" + str(value).upper() + "}"


def _component_xml(payload: DirectoryNode, source_prefix: str) -> list[str]:
    lines: list[str] = []
    file_number = 0

    def emit(node: DirectoryNode) -> None:
        nonlocal file_number
        for name, relative in sorted(node.files, key=lambda item: item[1]):
            file_number += 1
            component_id = f"Cmp{file_number:04d}"
            file_id = f"Fil{file_number:04d}"
            source = source_prefix + relative.replace("/", "\\")
            lines.extend(
                [
                    f'    <Component Id="{component_id}" Directory="{node.id}" Guid="{_component_guid(relative)}">',
                    f"      <File Id=\"{file_id}\" Source={quoteattr(source)} KeyPath=\"yes\" />",
                    "    </Component>",
                ]
            )
        for child in sorted(node.children.values(), key=lambda item: item.name):
            emit(child)

    emit(payload)
    return lines


def build_wxs(files: list[str], version: str) -> str:
    numeric = numeric_version(version)
    payload = build_directory_tree(files)
    directories = "\n".join(_directory_xml(payload, "            "))
    components = "\n".join(_component_xml(payload, "payload\\"))

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">
  <Product Id="*" Name="UE 续航" Language="2052" Codepage="936" Version="{numeric}" Manufacturer="UE Context Monitor" UpgradeCode="{UPGRADE_CODE}">
    <Package InstallerVersion="500" Compressed="yes" InstallScope="perUser" InstallPrivileges="limited" Platform="x64" />
    <MediaTemplate EmbedCab="yes" />
    <MajorUpgrade AllowSameVersionUpgrades="yes" Schedule="afterInstallValidate" DowngradeErrorMessage="已安装更高版本的 UE 续航，无法降级。" />
    <Icon Id="AppIcon" SourceFile="payload\\assets\\icon.ico" />
    <Property Id="ARPPRODUCTICON" Value="AppIcon" />
    <Property Id="ARPNOREPAIR" Value="1" />
    <Property Id="ARPCOMMENTS" Value="UE 续航 — Unreal Engine 上下文仪表盘与 Codex 集成" />
    <Property Id="ARPURLINFOABOUT" Value="https://github.com/BruceLee001ss/ue-context-monitor" />
    <Property Id="WIXUI_EXITDIALOGOPTIONALTEXT" Value="如需 Codex 集成，请从开始菜单运行“安装或修复 Codex 插件”，然后重启 Codex。" />
    <UIRef Id="WixUI_Minimal" />
    <WixVariable Id="WixUILicenseRtf" Value="license.rtf" />

    <Directory Id="TARGETDIR" Name="SourceDir">
      <Directory Id="LocalAppDataFolder">
        <Directory Id="ProgramsFolder" Name="Programs">
{directories}
        </Directory>
      </Directory>
      <Directory Id="ProgramMenuFolder">
        <Directory Id="ApplicationProgramsFolder" Name="UE 续航" />
      </Directory>
      <Directory Id="DesktopFolder" />
    </Directory>

    <Component Id="StartMenuShortcuts" Directory="ApplicationProgramsFolder" Guid="{{8B7F6FF0-1D77-4D2B-9D6A-0F2D0A6A8C11}}">
      <Shortcut Id="StartMenuApp" Name="UE 续航" Description="UE 续航 - 原生桌面 App" Target="[INSTALLFOLDER]dist\\UE-Context-Monitor\\UE-Context-Monitor.exe" WorkingDirectory="INSTALLFOLDER" Icon="AppIcon" />
      <Shortcut Id="StartMenuCodex" Name="安装或修复 Codex 插件" Description="安装或更新 UE 续航 与图片压缩 Codex 插件" Target="[INSTALLFOLDER]install.cmd" Arguments="-NoShortcut" WorkingDirectory="INSTALLFOLDER" Icon="AppIcon" />
      <Shortcut Id="StartMenuUninstall" Name="卸载 UE 续航" Description="卸载 UE 续航并清理由本安装管理的 Codex 集成" Target="[System64Folder]msiexec.exe" Arguments="/x [ProductCode]" Icon="AppIcon" />
      <RemoveFolder Id="RemoveApplicationProgramsFolder" On="uninstall" />
      <RegistryValue Root="HKCU" Key="Software\\UE Context Monitor\\MsiComponents" Name="StartMenu" Type="integer" Value="1" KeyPath="yes" />
    </Component>

    <Component Id="DesktopShortcut" Directory="DesktopFolder" Guid="{{2E1B0B6F-9A3C-4E47-81A6-6C0B2F4E1D22}}">
      <Shortcut Id="DesktopApp" Name="UE 续航" Description="UE 续航 - 原生桌面 App" Target="[INSTALLFOLDER]dist\\UE-Context-Monitor\\UE-Context-Monitor.exe" WorkingDirectory="INSTALLFOLDER" Icon="AppIcon" />
      <RegistryValue Root="HKCU" Key="Software\\UE Context Monitor\\MsiComponents" Name="Desktop" Type="integer" Value="1" KeyPath="yes" />
    </Component>

    <CustomAction Id="RemoveCodexIntegration" Directory="INSTALLFOLDER" ExeCommand="&quot;[SystemFolder]WindowsPowerShell\\v1.0\\powershell.exe&quot; -NoProfile -ExecutionPolicy Bypass -File &quot;[INSTALLFOLDER]uninstall.ps1&quot; -FromSetup -Quiet" Execute="immediate" Return="ignore" />
    <InstallExecuteSequence>
      <Custom Action="RemoveCodexIntegration" Before="RemoveFiles">REMOVE="ALL" AND NOT UPGRADINGPRODUCTCODE</Custom>
    </InstallExecuteSequence>

    <Feature Id="ProductFeature" Title="UE 续航" Description="原生桌面 App、开始菜单快捷方式与 Codex 集成脚本" Level="1">
      <ComponentGroupRef Id="PayloadFiles" />
      <ComponentRef Id="StartMenuShortcuts" />
      <ComponentRef Id="DesktopShortcut" />
    </Feature>
  </Product>

  <Fragment>
    <ComponentGroup Id="PayloadFiles">
{components}
    </ComponentGroup>
  </Fragment>
</Wix>
"""


def _run(command: list[str], cwd: Path, env: dict[str, str], timeout: int) -> int:
    completed = subprocess.run(command, cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
    if completed.stdout.strip():
        print(completed.stdout.strip())
    if completed.stderr.strip():
        print(completed.stderr.strip(), file=sys.stderr)
    return completed.returncode


def main() -> int:
    manifest = json.loads(
        (ROOT / "plugins" / "ue-context-monitor" / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    version = str(manifest.get("version") or "0.0.0")
    try:
        numeric_version(version)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1

    wix = find_wix_bin()
    if not wix:
        print(
            "WiX Toolset 3.14 not found. Extract wix314-binaries.zip from "
            f"{WIX_URL} and set WIX_BIN to the directory with candle.exe and light.exe. "
            f"SHA256: {WIX_SHA256}",
            file=sys.stderr,
        )
        return 1

    try:
        payload = stage_payload()
    except (FileNotFoundError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1

    files = sorted(
        path.relative_to(payload).as_posix() for path in payload.rglob("*") if path.is_file()
    )
    build_dir = ROOT / "build" / "msi"
    wxs = build_dir / "UE-Context-Monitor.wxs"
    license_rtf = build_dir / "license.rtf"
    wxs.write_text(build_wxs(files, version), encoding="utf-8")
    license_rtf.write_text(render_license_rtf(), encoding="ascii")

    # Keep WiX compiler intermediates inside build/.  Besides reproducibility,
    # this avoids third-party HIPS rules that block unsigned build tools from
    # creating files in the users' shared %TEMP%.
    tool_temp = build_dir / "temp"
    tool_temp.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["TEMP"] = str(tool_temp)
    env["TMP"] = str(tool_temp)

    wixobj = build_dir / "UE-Context-Monitor.wixobj"
    print(f"Compiling {wxs.name} with {wix / 'candle.exe'} ...")
    code = _run(
        [str(wix / "candle.exe"), "-nologo", "-arch", "x64", "-out", str(wixobj), str(wxs)],
        build_dir,
        env,
        300,
    )
    if code != 0:
        print("WiX candle compilation failed.", file=sys.stderr)
        return code

    msi = ROOT / "dist" / "installer" / f"UE-Context-Monitor-{version}.msi"
    msi.parent.mkdir(parents=True, exist_ok=True)
    print(f"Linking {msi.name} with {wix / 'light.exe'} ...")
    code = _run(
        [
            str(wix / "light.exe"),
            "-nologo",
            "-sval",
            "-ext",
            str(wix / "WixUIExtension.dll"),
            "-cultures:zh-CN",
            "-out",
            str(msi),
            str(wixobj),
        ],
        build_dir,
        env,
        600,
    )
    if code != 0:
        print("WiX light linking failed.", file=sys.stderr)
        return code
    if not msi.is_file():
        print(f"MSI output not found: {msi}", file=sys.stderr)
        return 1

    deliverable = ROOT.parent / msi.name
    shutil.copy2(msi, deliverable)
    print(f"wrote {deliverable} ({deliverable.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
