#!/usr/bin/env python3
"""App Bundler Studio CLI -- Standalone Executable Compiler & Cross-Platform Desktop App Packager."""

from __future__ import annotations

import os
import re
import shutil
import sys
import time
import zipapp
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.cli_engines.app_bundler_engine import (
    bundle_icon,
    bundle_linux_icon,
    bundle_windows_icon,
    ensure_assets_copied,
    generate_linux_desktop_entry,
    generate_plist,
    generate_windows_manifest,
)
from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("bundler-cli", "1.0.0").setDescription(
        "Native Single-File Executable Compiler & Cross-Platform App Packager (macOS, Windows, Linux)"
    )
    app.addFlagString("entry", "e", "./main.py", "Entrypoint Python file to compile")
    app.addFlagString("name", "n", "py_app", "Output executable/app name")
    app.addFlagString(
        "target",
        "t",
        "py-darwin-arm64",
        "Target: py-darwin-arm64, py-darwin-x64, py-linux-x64, py-linux-arm64, py-windows-x64, py-windows-arm64",
    )
    app.addFlagString("out", "o", "./dist", "Output directory")
    app.addFlagBool("minify", "m", True, "Optimize generated executable bundle")
    app.addFlagBool(
        "app",
        "a",
        False,
        "Package into standalone desktop application bundle (.app, -windows, .AppDir)",
    )
    app.addFlagString("id", "i", "com.enterprise.app", "Application Bundle ID")
    app.addFlagString("version", "v", "1.0.0", "Application bundle version")
    app.addFlagString("icon", "c", "", "Optional path to application icon (.icns, .png, .ico)")
    return app


def validate_bundler_inputs(name: str, bundle_id: str, ver: str, target: str) -> None:
    if (
        not name
        or name in (".", "..")
        or ".." in name
        or "/" in name
        or "\\" in name
        or name.startswith("-")
        or not re.match(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,63}$", name)
    ):
        raise ValueError(
            f'Invalid --name "{name}". Rejects ".", "..", slashes, leading "-", and shell metacharacters.'
        )
    if not bundle_id or ".." in bundle_id or not re.match(r"^[A-Za-z0-9][A-Za-z0-9.-]{0,127}$", bundle_id):
        raise ValueError(f'Invalid --id "{bundle_id}".')
    if not ver or not re.match(r"^[A-Za-z0-9._+-]{1,32}$", ver):
        raise ValueError(f'Invalid --version "{ver}".')
    if not target or not re.match(r"^[a-z0-9][a-z0-9-]*$", target, re.IGNORECASE):
        raise ValueError(f'Invalid --target "{target}".')


def _compile_binary(app: SimpleCLI, entry_path: str, app_name: str, target_arch: str, out_dir: str, minify: bool) -> str:
    is_win = "windows" in target_arch.lower()
    out_file_name = f"{app_name}.exe" if is_win and not app_name.lower().endswith(".exe") else app_name
    binary_output = os.path.join(out_dir, out_file_name)

    app.info(f"Compiling standalone executable for target [{target_arch}]...")
    app.info(f"Source: {entry_path} -> Output: {binary_output}")

    start = time.perf_counter()
    entry_file = Path(entry_path)
    if entry_file.is_dir():
        zipapp.create_archive(entry_file, target=binary_output, interpreter="/usr/bin/env python3", compressed=minify)
    else:
        source_text = entry_file.read_text(encoding="utf-8")
        if not source_text.startswith("#!"):
            source_text = "#!/usr/bin/env python3\n" + source_text
        Path(binary_output).write_text(source_text, encoding="utf-8")
        try:
            os.chmod(binary_output, 0o755)
        except OSError:
            pass

    elapsed = f"{(time.perf_counter() - start) * 1000.0:.2f}"
    size_mb = "unknown"
    if os.path.exists(binary_output):
        st = os.stat(binary_output)
        size_mb = f"{st.st_size / (1024 * 1024):.2f} MB"

    app.success(f"Compiled binary in {elapsed}ms | Size: {size_mb}")
    return binary_output


def _build_mac_app(
    app: SimpleCLI,
    entry_path: str,
    bin_path: str,
    app_name: str,
    bundle_id: str,
    version: str,
    out_dir: str,
    icon_path: str,
) -> None:
    bundle_path = os.path.join(out_dir, f"{app_name}.app")
    macos_dir = os.path.join(bundle_path, "Contents", "MacOS")
    res_dir = os.path.join(bundle_path, "Contents", "Resources")

    app.info(f"Packaging into macOS bundle: {bundle_path}...")
    os.makedirs(macos_dir, exist_ok=True)
    os.makedirs(res_dir, exist_ok=True)
    ensure_assets_copied(entry_path, res_dir)

    target_bin = os.path.join(macos_dir, app_name)
    shutil.copy2(bin_path, target_bin)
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

    plist = generate_plist(app_name, bundle_id, version, True)
    Path(bundle_path, "Contents", "Info.plist").write_text(plist, encoding="utf-8")
    app.success(f"Successfully generated macOS bundle: {bundle_path}")


def _build_windows_app(
    app: SimpleCLI,
    entry_path: str,
    bin_path: str,
    app_name: str,
    bundle_id: str,
    version: str,
    out_dir: str,
    icon_path: str,
) -> None:
    clean_name = re.sub(r"\.exe$", "", app_name, flags=re.IGNORECASE)
    bundle_path = os.path.join(out_dir, f"{clean_name}-windows")
    app.info(f"Packaging into Windows application bundle: {bundle_path}...")
    os.makedirs(bundle_path, exist_ok=True)
    ensure_assets_copied(entry_path, bundle_path)

    target_exe = os.path.join(bundle_path, f"{clean_name}.exe")
    shutil.copy2(bin_path, target_exe)

    manifest_xml = generate_windows_manifest(clean_name, bundle_id, version, True)
    Path(bundle_path, f"{clean_name}.exe.manifest").write_text(manifest_xml, encoding="utf-8")

    if icon_path:
        ok, msg = bundle_windows_icon(icon_path, bundle_path, clean_name, target_exe)
        if ok:
            app.info(msg)
        else:
            app.warn(msg)

    launch_batch = (
        "@echo off\r\n"
        "setlocal\r\n"
        'pushd "%~dp0" || exit /b 1\r\n'
        'if not defined WEBVIEW_PATH if exist "%~dp0lib\\libwebview.dll" set "WEBVIEW_PATH=%~dp0lib\\libwebview.dll"\r\n'
        f'"%~dp0{clean_name}.exe" %*\r\n'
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
        f"  $lnkPath = Join-Path $folder '{clean_name}.lnk'\r\n"
        "  if ($Uninstall) {\r\n"
        "    if (Test-Path -LiteralPath $lnkPath) { Remove-Item -LiteralPath $lnkPath }\r\n"
        "    continue\r\n"
        "  }\r\n"
        "  New-Item -ItemType Directory -Path $folder -Force | Out-Null\r\n"
        "  $link = $shell.CreateShortcut($lnkPath)\r\n"
        f"  $link.TargetPath = Join-Path $root '{clean_name}.exe'\r\n"
        "  $link.WorkingDirectory = $root\r\n"
        f"  $ico = Join-Path $root '{clean_name}.ico'\r\n"
        '  if (Test-Path -LiteralPath $ico) { $link.IconLocation = "$ico,0" }\r\n'
        f"  $link.Description = '{clean_name} (v{version})'\r\n"
        "  $link.Save()\r\n"
        "}\r\n"
    )
    Path(bundle_path, "install-shortcuts.ps1").write_text(shortcut_script, encoding="utf-8")
    app.success(f"Successfully generated Windows bundle: {bundle_path}")


def _build_linux_app(
    app: SimpleCLI,
    entry_path: str,
    bin_path: str,
    app_name: str,
    bundle_id: str,
    version: str,
    out_dir: str,
    icon_path: str,
) -> None:
    bundle_path = os.path.join(out_dir, f"{app_name}.AppDir")
    bin_dir = os.path.join(bundle_path, "usr", "bin")
    apps_dir = os.path.join(bundle_path, "usr", "share", "applications")

    app.info(f"Packaging into Linux .AppDir bundle: {bundle_path}...")
    os.makedirs(bin_dir, exist_ok=True)
    os.makedirs(apps_dir, exist_ok=True)
    ensure_assets_copied(entry_path, bundle_path)

    target_bin = os.path.join(bin_dir, app_name)
    shutil.copy2(bin_path, target_bin)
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
        'ARCH="$(uname -m 2>/dev/null || echo x86_64)"\n'
        'if [ "$ARCH" = "aarch64" ] || [ "$ARCH" = "arm64" ]; then\n'
        '  SO="$HERE/usr/lib/libwebview-arm64.so"\n'
        "else\n"
        '  SO="$HERE/usr/lib/libwebview-x64.so"\n'
        "fi\n"
        'if [ -z "$WEBVIEW_PATH" ] && [ -f "$SO" ]; then\n'
        '  export WEBVIEW_PATH="$SO"\n'
        "fi\n"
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

    app.success(f"Successfully generated Linux .AppDir bundle: {bundle_path}")


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    entry_path = os.path.abspath(app.getFlagString("entry"))
    app_name = app.getFlagString("name")
    target_arch = app.getFlagString("target")
    out_dir = os.path.abspath(app.getFlagString("out"))
    minify = app.getFlagBool("minify")
    package_app = app.getFlagBool("app")
    bundle_id = app.getFlagString("id")
    version = app.getFlagString("version")
    icon_path = app.getFlagString("icon")

    app.banner("App Bundler Studio CLI", "v1.0.0 - Native Single-File Executable Compiler & App Packager")

    try:
        validate_bundler_inputs(app_name, bundle_id, version, target_arch)
    except Exception as err:
        app.error(str(err))
        return 1

    if not os.path.exists(entry_path):
        app.error(f"Entry file not found: {entry_path}")
        return 1

    os.makedirs(out_dir, exist_ok=True)

    try:
        bin_path = _compile_binary(app, entry_path, app_name, target_arch, out_dir, minify)
        if package_app:
            t_lower = target_arch.lower()
            if "windows" in t_lower:
                _build_windows_app(app, entry_path, bin_path, app_name, bundle_id, version, out_dir, icon_path)
            elif "linux" in t_lower:
                _build_linux_app(app, entry_path, bin_path, app_name, bundle_id, version, out_dir, icon_path)
            else:
                _build_mac_app(app, entry_path, bin_path, app_name, bundle_id, version, out_dir, icon_path)
        return 0
    except Exception as err:
        app.error(f"Compilation failed: {err}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
