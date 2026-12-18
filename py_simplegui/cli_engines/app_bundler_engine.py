"""Cross-platform application bundle helpers (`app_bundler_cli`, `bundler_cli`)."""

from __future__ import annotations

import os
import shutil
import struct
import xml.sax.saxutils as xml_utils
from pathlib import Path


def _escape_xml(s: str) -> str:
    return xml_utils.escape(str(s or ""), {'"': "&quot;", "'": "&apos;"})


def sanitize_bundle_name(raw: str, fallback: str = "MyApp") -> str:
    cleaned = "".join(ch for ch in str(raw or "").strip() if ch.isalnum() or ch in " _-.")
    return cleaned.strip() or fallback


def png_to_ico_bytes(png_bytes: bytes) -> bytes:
    """Wrap PNG bytes into a valid single-image ICO container (standard Vista+ PNG-in-ICO)."""
    width = 0
    height = 0
    if len(png_bytes) >= 24 and png_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", png_bytes[16:24])
        width = 0 if w >= 256 else w
        height = 0 if h >= 256 else h
    icon_dir = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", width, height, 0, 0, 1, 32, len(png_bytes), 22)
    return icon_dir + entry + png_bytes


def bundle_icon(icon_path: str, app_dir: str) -> tuple[bool, str]:
    if not icon_path or not icon_path.strip():
        return (True, "No icon specified (skipping icon bundle)")
    src = Path(icon_path).expanduser().resolve()
    if not src.exists() or not src.is_file():
        return (False, f"Icon file not found: {icon_path}")
    if src.stat().st_size > 20 * 1024 * 1024:
        return (False, "Icon file exceeds 20 MiB limit")
    res_dir = Path(app_dir) / "Contents" / "Resources"
    res_dir.mkdir(parents=True, exist_ok=True)
    dest_icns = res_dir / "AppIcon.icns"
    if src.suffix.lower() == ".icns":
        shutil.copy2(src, dest_icns)
        return (True, "Copied .icns icon directly to AppIcon.icns")
    shutil.copy2(src, res_dir / f"AppIcon{src.suffix.lower() or '.png'}")
    dest_icns.write_bytes(src.read_bytes())
    return (True, f"Bundled icon {src.name} into Contents/Resources")


def bundle_windows_icon(icon_path: str, win_dir: str, app_name: str, exe_path: str | None = None) -> tuple[bool, str]:
    out_dir = Path(win_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_bundle_name(app_name)
    ico_dest = out_dir / f"{safe_name}.ico"
    if not icon_path or not icon_path.strip():
        return (True, "No icon specified")
    src = Path(icon_path).expanduser().resolve()
    if not src.exists() or not src.is_file():
        return (False, f"Icon file not found: {icon_path}")
    if src.stat().st_size > 20 * 1024 * 1024:
        return (False, "Icon file exceeds 20 MiB limit")
    raw = src.read_bytes()
    if src.suffix.lower() == ".ico":
        ico_dest.write_bytes(raw)
    else:
        ico_dest.write_bytes(png_to_ico_bytes(raw))
    return (True, f"Created Windows icon {ico_dest.name}")


def bundle_linux_icon(icon_path: str, app_dir: str, app_name: str) -> tuple[bool, str]:
    out_dir = Path(app_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_bundle_name(app_name)
    png_dest = out_dir / f"{safe_name}.png"
    if not icon_path or not icon_path.strip():
        return (True, "No icon specified")
    src = Path(icon_path).expanduser().resolve()
    if not src.exists() or not src.is_file():
        return (False, f"Icon file not found: {icon_path}")
    shutil.copy2(src, png_dest)
    icon_theme_dir = out_dir / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"
    icon_theme_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, icon_theme_dir / f"{safe_name}.png")
    return (True, f"Bundled Linux icon {png_dest.name}")


def ensure_assets_copied(entry_path: str, target_dir: str) -> list[str]:
    copied: list[str] = []
    entry_dir = Path(entry_path).resolve().parent
    for folder in ("assets", "resources", "icons"):
        src = entry_dir / folder
        if src.is_dir():
            dst = Path(target_dir) / folder
            shutil.copytree(src, dst, dirs_exist_ok=True)
            copied.append(str(dst))
    return copied


def generate_plist(name: str, bundle_id: str, version: str, retina: bool = True) -> str:
    sn = _escape_xml(name)
    si = _escape_xml(bundle_id)
    sv = _escape_xml(version)
    ret_tag = "true" if retina else "false"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n'
        "<dict>\n"
        f"  <key>CFBundleExecutable</key>\n  <string>{sn}</string>\n"
        "  <key>CFBundleIconFile</key>\n  <string>AppIcon</string>\n"
        f"  <key>CFBundleIdentifier</key>\n  <string>{si}</string>\n"
        f"  <key>CFBundleName</key>\n  <string>{sn}</string>\n"
        "  <key>CFBundlePackageType</key>\n  <string>APPL</string>\n"
        f"  <key>CFBundleShortVersionString</key>\n  <string>{sv}</string>\n"
        f"  <key>CFBundleVersion</key>\n  <string>{sv}</string>\n"
        f"  <key>NSHighResolutionCapable</key>\n  <{ret_tag}/>\n"
        "  <key>NSRequiresAquaSystemAppearance</key>\n  <false/>\n"
        "</dict>\n"
        "</plist>\n"
    )


def generate_windows_manifest(name: str, bundle_id: str, version: str, high_dpi: bool = True) -> str:
    parts = [int(p) if p.isdigit() else 0 for p in str(version or "1.0.0").split(".")]
    while len(parts) < 4:
        parts.append(0)
    four_ver = ".".join(str(p) for p in parts[:4])
    sn = _escape_xml(name)
    si = _escape_xml(bundle_id)
    dpi_block = (
        '\n  <application xmlns="urn:schemas-microsoft-com:asm.v3">\n'
        "    <windowsSettings>\n"
        '      <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true/pm</dpiAware>\n'
        '      <dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2, PerMonitor</dpiAwareness>\n'
        "    </windowsSettings>\n"
        "  </application>"
        if high_dpi
        else ""
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">\n'
        f'  <assemblyIdentity version="{four_ver}" processorArchitecture="*" name="{si}" type="win32"/>\n'
        f"  <description>{sn}</description>{dpi_block}\n"
        '  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3">\n'
        "    <security>\n"
        "      <requestedPrivileges>\n"
        '        <requestedExecutionLevel level="asInvoker" uiAccess="false"/>\n'
        "      </requestedPrivileges>\n"
        "    </security>\n"
        "  </trustInfo>\n"
        "</assembly>\n"
    )


def generate_linux_desktop_entry(name: str, bundle_id: str, version: str) -> str:
    clean = lambda s: str(s or "").replace("\r", " ").replace("\n", " ").strip()
    sn, si, sv = clean(name), clean(bundle_id), clean(version)
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Version={sv}\n"
        f"Name={sn}\n"
        f"GenericName={sn}\n"
        f"Comment={sn} ({si})\n"
        f"Exec={sn} %F\n"
        f"Icon={sn}\n"
        "Terminal=false\n"
        "Categories=Development;Utility;\n"
        "StartupNotify=true\n"
        f"StartupWMClass={sn}\n"
    )
