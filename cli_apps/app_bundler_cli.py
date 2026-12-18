#!/usr/bin/env python3
"""Cross-Platform Desktop Application Bundle Packager CLI (macOS .app, Windows, Linux .AppDir)."""

from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.cli_engines.app_bundler_engine import (
    bundle_icon,
    bundle_linux_icon,
    bundle_windows_icon,
    generate_linux_desktop_entry,
    generate_plist,
    generate_windows_manifest,
)
from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("appbundler-cli", "1.0.0").setDescription(
        "Cross-Platform Desktop Application Bundle Packager CLI (macOS .app, Windows, Linux .AppDir)"
    )
    app.addFlagString("bin", "b", "", "Path to compiled executable binary")
    app.addFlagString("name", "n", "MyApp", "Application bundle display name")
    app.addFlagString("id", "i", "com.simplcli.app", "Bundle identifier (e.g. com.company.app)")
    app.addFlagString("version", "v", "1.0.0", "Bundle version")
    app.addFlagString("platform", "p", "macos", "Target platform bundle: macos, windows, linux, or all")
    app.addFlagString("icon", "c", "", "Optional path to application icon (.icns, .png, .ico)")
    app.addFlagString("out", "o", ".", "Output destination directory for application bundle")
    app.addFlagBool("interactive", "x", False, "Launch interactive app bundler wizard")
    return app


def assert_safe_bundle_inputs(app_name: str, bundle_id: str, version: str) -> None:
    if (
        not app_name
        or app_name in (".", "..")
        or ".." in app_name
        or "/" in app_name
        or "\\" in app_name
        or app_name.startswith("-")
        or not re.match(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,63}$", app_name)
    ):
        raise ValueError(
            f'Invalid bundle name "{app_name}". Must be 1-64 alphanumeric/space/dot/underscore/hyphen characters with no path traversal.'
        )
    if not bundle_id or ".." in bundle_id or not re.match(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,127}$", bundle_id):
        raise ValueError(
            f'Invalid bundle identifier "{bundle_id}". Expected reverse-DNS format (e.g. com.company.app).'
        )
    if not version or not re.match(r"^[A-Za-z0-9._+-]{1,32}$", version):
        raise ValueError(f'Invalid bundle version "{version}".')


def _package_mac_bundle(
    app: SimpleCLI,
    full_bin: str,
    app_name: str,
    bundle_id: str,
    version: str,
    out_dir: str,
    icon_path: str,
) -> None:
    bundle_path = os.path.abspath(os.path.join(out_dir, f"{app_name}.app"))
    macos_dir = os.path.join(bundle_path, "Contents", "MacOS")
    res_dir = os.path.join(bundle_path, "Contents", "Resources")

    app.info(f"Creating macOS bundle directories: {bundle_path}...")
    os.makedirs(macos_dir, exist_ok=True)
    os.makedirs(res_dir, exist_ok=True)

    target_bin = os.path.join(macos_dir, app_name)
    shutil.copy2(full_bin, target_bin)
    try:
        os.chmod(target_bin, 0o755)
    except OSError:
        pass

    if icon_path:
        ok, msg = bundle_icon(icon_path, bundle_path)
        if ok:
            app.info(msg)
        else:
            app.warn(msg)

    plist_content = generate_plist(app_name, bundle_id, version, True)
    Path(bundle_path, "Contents", "Info.plist").write_text(plist_content, encoding="utf-8")
    app.success(f"Successfully generated macOS .app bundle at: {bundle_path}")


def _package_windows_bundle(
    app: SimpleCLI,
    full_bin: str,
    app_name: str,
    bundle_id: str,
    version: str,
    out_dir: str,
    icon_path: str,
) -> None:
    bundle_path = os.path.abspath(os.path.join(out_dir, f"{app_name}-windows"))
    app.info(f"Creating Windows bundle directory: {bundle_path}...")
    os.makedirs(bundle_path, exist_ok=True)

    target_exe = os.path.join(bundle_path, f"{app_name}.exe")
    shutil.copy2(full_bin, target_exe)

    manifest_xml = generate_windows_manifest(app_name, bundle_id, version, True)
    Path(bundle_path, f"{app_name}.exe.manifest").write_text(manifest_xml, encoding="utf-8")

    if icon_path:
        ok, msg = bundle_windows_icon(icon_path, bundle_path, app_name, target_exe)
        if ok:
            app.info(msg)
        else:
            app.warn(msg)

    launch_batch = (
        "@echo off\r\n"
        "setlocal\r\n"
        'pushd "%~dp0" || exit /b 1\r\n'
        'if not defined WEBVIEW_PATH if exist "%~dp0lib\\libwebview.dll" set "WEBVIEW_PATH=%~dp0lib\\libwebview.dll"\r\n'
        f'"%~dp0{app_name}.exe" %*\r\n'
        'set "EXIT_CODE=%errorlevel%"\r\n'
        "popd\r\n"
        "exit /b %EXIT_CODE%\r\n"
    )
    Path(bundle_path, "launch.cmd").write_text(launch_batch, encoding="utf-8")

    shortcut_script = (
        "param([switch]$Uninstall, [switch]$Desktop)\r\n"
        "$ErrorActionPreference = 'Stop'\r\n"
        "$root = $PSScriptRoot\r\n"
        "$folders = @([Environment]::GetFolderPath('Programs'))\r\n"
        "if ($Desktop) { $folders += [Environment]::GetFolderPath('Desktop') }\r\n"
        "$shell = New-Object -ComObject WScript.Shell\r\n"
        "foreach ($folder in $folders) {\r\n"
        f"  $lnkPath = Join-Path $folder '{app_name}.lnk'\r\n"
        "  if ($Uninstall) {\r\n"
        "    if (Test-Path -LiteralPath $lnkPath) { Remove-Item -LiteralPath $lnkPath }\r\n"
        "    continue\r\n"
        "  }\r\n"
        "  New-Item -ItemType Directory -Path $folder -Force | Out-Null\r\n"
        "  $link = $shell.CreateShortcut($lnkPath)\r\n"
        f"  $link.TargetPath = Join-Path $root '{app_name}.exe'\r\n"
        "  $link.WorkingDirectory = $root\r\n"
        f"  $ico = Join-Path $root '{app_name}.ico'\r\n"
        '  if (Test-Path -LiteralPath $ico) { $link.IconLocation = "$ico,0" }\r\n'
        f"  $link.Description = '{app_name} (v{version})'\r\n"
        "  $link.Save()\r\n"
        "}\r\n"
    )
    Path(bundle_path, "install-shortcuts.ps1").write_text(shortcut_script, encoding="utf-8")
    app.success(f"Successfully generated Windows application bundle at: {bundle_path}")


def _package_linux_bundle(
    app: SimpleCLI,
    full_bin: str,
    app_name: str,
    bundle_id: str,
    version: str,
    out_dir: str,
    icon_path: str,
) -> None:
    bundle_path = os.path.abspath(os.path.join(out_dir, f"{app_name}.AppDir"))
    bin_dir = os.path.join(bundle_path, "usr", "bin")
    apps_dir = os.path.join(bundle_path, "usr", "share", "applications")

    app.info(f"Creating Linux .AppDir bundle directories: {bundle_path}...")
    os.makedirs(bin_dir, exist_ok=True)
    os.makedirs(apps_dir, exist_ok=True)

    target_bin = os.path.join(bin_dir, app_name)
    shutil.copy2(full_bin, target_bin)
    try:
        os.chmod(target_bin, 0o755)
    except OSError:
        pass

    if icon_path:
        ok, msg = bundle_linux_icon(icon_path, bundle_path, app_name)
        if ok:
            app.info(msg)
        else:
            app.warn(msg)

    desktop_entry = generate_linux_desktop_entry(app_name, bundle_id, version)
    Path(bundle_path, f"{app_name}.desktop").write_text(desktop_entry, encoding="utf-8")
    Path(apps_dir, f"{app_name}.desktop").write_text(desktop_entry, encoding="utf-8")

    app_run_script = (
        "#!/bin/sh\n"
        'HERE="$(cd "$(dirname "$0")" && pwd -P)"\n'
        f'exec "$HERE/usr/bin/{app_name}" "$@"\n'
    )
    app_run_path = Path(bundle_path, "AppRun")
    app_run_path.write_text(app_run_script, encoding="utf-8")
    try:
        os.chmod(app_run_path, 0o755)
    except OSError:
        pass

    install_sh = (
        "#!/bin/sh\n"
        "set -e\n"
        'HERE="$(cd "$(dirname "$0")" && pwd -P)"\n'
        'BIN_DIR="${HOME}/.local/bin"\n'
        'APPS_DIR="${HOME}/.local/share/applications"\n'
        'ICON_DIR="${HOME}/.local/share/icons/hicolor/256x256/apps"\n'
        'if [ "${1:-}" = "--uninstall" ]; then\n'
        f'  rm -f "$BIN_DIR/{app_name}" "$APPS_DIR/{app_name}.desktop" "$ICON_DIR/{app_name}.png"\n'
        f'  echo "Uninstalled {app_name}."\n'
        "  exit 0\n"
        "fi\n"
        'mkdir -p "$BIN_DIR" "$APPS_DIR" "$ICON_DIR"\n'
        f'chmod +x "$HERE/AppRun" "$HERE/usr/bin/{app_name}"\n'
        f'ln -sf "$HERE/AppRun" "$BIN_DIR/{app_name}"\n'
        f'if [ -f "$HERE/{app_name}.png" ]; then\n'
        f'  cp "$HERE/{app_name}.png" "$ICON_DIR/{app_name}.png"\n'
        "fi\n"
        f'sed "s|^Exec=.*|Exec=\\"$HERE/AppRun\\" %F|; s|^Icon=.*|Icon=$HERE/{app_name}.png|" '
        f'"$HERE/{app_name}.desktop" > "$APPS_DIR/{app_name}.desktop"\n'
        f'echo "Installed {app_name} to $APPS_DIR/{app_name}.desktop and $BIN_DIR/{app_name}."\n'
    )
    install_sh_path = Path(bundle_path, "install.sh")
    install_sh_path.write_text(install_sh, encoding="utf-8")
    try:
        os.chmod(install_sh_path, 0o755)
    except OSError:
        pass

    app.success(f"Successfully generated Linux .AppDir bundle at: {bundle_path}")


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    app.banner("App Bundler Studio CLI", "v1.0.0 - Cross-Platform Desktop App Packager")

    bin_path = app.getFlagString("bin")
    app_name = app.getFlagString("name")
    bundle_id = app.getFlagString("id")
    version = app.getFlagString("version")
    platform_name = app.getFlagString("platform").lower()
    icon_path = app.getFlagString("icon")
    out_dir = app.getFlagString("out")

    if app.getFlagBool("interactive"):
        app.panel(
            "App Bundler Wizard",
            "Package your compiled binary into a macOS, Windows, or Linux application bundle.",
        )
        bin_path = app.prompt("Path to binary executable", "main.py")
        app_name = app.prompt("Application Name", "MyAwesomeApp")
        bundle_id = app.prompt("Bundle ID", "com.mycompany.myapp")
        version = app.prompt("Version", "1.0.0")
        platform_name = app.prompt("Target Platform (macos, windows, linux, all)", "macos").lower()
        icon_path = app.prompt("Icon Path (optional)", "")
        out_dir = app.prompt("Output directory", ".")

    if not bin_path:
        app.warn("No binary specified. Pass -b <binary> or -x for interactive wizard.")
        return 0

    try:
        assert_safe_bundle_inputs(app_name, bundle_id, version)
    except Exception as err:
        app.error(str(err))
        return 1

    full_bin = os.path.abspath(bin_path)
    if not os.path.exists(full_bin):
        app.error(f"Binary file not found: {bin_path} ({full_bin})")
        return 1

    if platform_name in ("macos", "darwin", "all"):
        _package_mac_bundle(app, full_bin, app_name, bundle_id, version, out_dir, icon_path)
    if platform_name in ("windows", "win32", "win", "all"):
        _package_windows_bundle(app, full_bin, app_name, bundle_id, version, out_dir, icon_path)
    if platform_name in ("linux", "appdir", "all"):
        _package_linux_bundle(app, full_bin, app_name, bundle_id, version, out_dir, icon_path)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
