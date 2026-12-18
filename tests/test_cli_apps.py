"""Comprehensive test suite for all 81 ported `cli_apps/*.py` utilities."""

from __future__ import annotations

import os
import py_compile
import re
import socket
import subprocess
import sys
import zlib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
CLI_APPS_DIR = REPO_ROOT / "cli_apps"

EXPECTED_CLI_STEMS = sorted(
    [
        "api_cli",
        "api_stress_bench",
        "api_studio_cli",
        "app_bundler_cli",
        "audiotag_cli",
        "brew_cli",
        "bundler_cli",
        "calc_cli",
        "calculator_cli",
        "codecaine_suite_cli",
        "color_cli",
        "convert_cli",
        "crypto_cli",
        "cut_cli",
        "database_cli",
        "dataconvert_cli",
        "devops_sentinel",
        "devtools_cli",
        "disk_cli",
        "dns_cli",
        "docker_cli",
        "doggo_cli",
        "dot_cli",
        "env_cli",
        "exif_cli",
        "fd_cli",
        "ffmpeg_cli",
        "find_cli",
        "gawk_cli",
        "gdu_cli",
        "git_cli",
        "graph_cli",
        "ifconfig_cli",
        "imagemagick_cli",
        "ipinfo_cli",
        "jq_cli",
        "json_cli",
        "jwt_cli",
        "kalker_cli",
        "launchd_cli",
        "launcher_cli",
        "markdown_cli",
        "media_studio_cli",
        "multirepo_git_pilot",
        "network_cli",
        "nmap_cli",
        "numbat_cli",
        "ocr_cli",
        "ouch_cli",
        "pandoc_cli",
        "port_kill_cli",
        "process_cli",
        "procs_cli",
        "qalc_cli",
        "rad_cli",
        "recon_cli",
        "redis_cli",
        "regex_cli",
        "rg_cli",
        "rip_cli",
        "say_cli",
        "sd_cli",
        "sed_cli",
        "speedtest_cli",
        "sqlite_cli",
        "statistics_cli",
        "subfinder_cli",
        "system_cli",
        "task_manager_cli",
        "terminal_recorder_studio",
        "text_editor_cli",
        "tokei_cli",
        "tr_cli",
        "transcribe_cli",
        "tts_cli",
        "vault_backup_manager",
        "vault_cli",
        "watcher_cli",
        "watchexec_cli",
        "wget2_cli",
        "yt_dlp_cli",
    ]
)


def _run_cli(script_rel: str, args: list[str] | None = None, *, env: dict[str, str] | None = None) -> tuple[int, str, str]:
    full = REPO_ROOT / script_rel
    merged_env = os.environ.copy()
    merged_env["NO_COLOR"] = "1"
    if env:
        merged_env.update(env)
    proc = subprocess.run(
        [sys.executable, str(full), *(args or [])],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=20,
        env=merged_env,
    )
    return proc.returncode, proc.stdout, proc.stderr


def _make_minimal_png(path: Path) -> None:
    import struct

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = _chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    idat = _chunk(b"IDAT", zlib.compress(b"\x00\x02\x84\xc7"))
    iend = _chunk(b"IEND", b"")
    path.write_bytes(sig + ihdr + idat + iend)


# ---------------------------------------------------------------------------
# 1. Inventory, Syntax & --help Smoke Tests (all 81 CLIs)
# ---------------------------------------------------------------------------


def test_cli_apps_exact_81_inventory_and_compile() -> None:
    assert len(EXPECTED_CLI_STEMS) == 81
    actual = sorted(p.stem for p in CLI_APPS_DIR.glob("*.py") if not p.name.startswith("_"))
    assert actual == EXPECTED_CLI_STEMS
    for stem in EXPECTED_CLI_STEMS:
        py_compile.compile(str(CLI_APPS_DIR / f"{stem}.py"), doraise=True)


@pytest.mark.parametrize("stem", EXPECTED_CLI_STEMS)
def test_cli_app_help_exits_zero(stem: str) -> None:
    code, out, err = _run_cli(f"cli_apps/{stem}.py", ["--help"])
    assert code == 0, f"{stem} --help failed (code={code}): {err}"
    assert (out + err).strip(), f"{stem} --help produced empty output"


# ---------------------------------------------------------------------------
# 2. Enterprise 16-Application CLI Suite Specification
# ---------------------------------------------------------------------------


def test_enterprise_01_database_cli() -> None:
    code, out, err = _run_cli("cli_apps/database_cli.py", ["--db", ":memory:", "--query", "SELECT 42 as answer"])
    assert code == 0
    assert "Database Studio CLI" in out + err
    assert "42" in out + err


def test_enterprise_02_system_cli() -> None:
    code, out, err = _run_cli("cli_apps/system_cli.py", ["--telemetry"])
    assert code == 0
    assert "System & Package Workstation CLI" in out + err
    assert "System Memory" in out + err


def test_enterprise_03_watcher_cli() -> None:
    code, out, err = _run_cli("cli_apps/watcher_cli.py", ["--once", "--exec", "echo 'watcher_test_ok'"])
    assert code == 0
    assert "Task Watcher CLI" in out + err
    assert "completed with exit code 0" in out + err


def test_enterprise_04_json_cli() -> None:
    code, out, err = _run_cli("cli_apps/json_cli.py", ["--query", ".users[0].name"])
    assert code == 0
    assert "Alice Smith" in out + err


def test_enterprise_05_devtools_cli() -> None:
    code, out, err = _run_cli("cli_apps/devtools_cli.py", ["--tool", "fd", "--pattern", "pyproject.toml", "--target", "./"])
    assert code == 0
    assert "DevTools Studio Pro CLI" in out + err
    assert "pyproject.toml" in out + err


def test_enterprise_06_process_cli() -> None:
    code, out, err = _run_cli("cli_apps/process_cli.py", ["--limit", "5"])
    assert code == 0
    assert "Process Monitor Studio CLI" in out + err
    assert "PID" in out + err


def test_enterprise_07_api_cli() -> None:
    code, out, err = _run_cli("cli_apps/api_cli.py", ["--url", "https://api.test/v1", "--curl"])
    assert code == 0
    assert "curl -X GET" in out
    assert "https://api.test/v1" in out


def test_enterprise_08_convert_cli() -> None:
    code, out, err = _run_cli("cli_apps/convert_cli.py", ["--from", "csv", "--to", "json"])
    assert code == 0
    assert '"name": "Sarah Jenkins"' in out


def test_enterprise_09_crypto_cli() -> None:
    code, out, err = _run_cli("cli_apps/crypto_cli.py", ["--text", "EnterpriseSecurity2026", "--algo", "sha256"])
    assert code == 0
    assert "Crypto & Hashing Studio CLI" in out + err
    assert "SHA256 Hash computed" in out + err

    u_code, u_out, u_err = _run_cli("cli_apps/crypto_cli.py", ["--uuid"])
    assert u_code == 0
    assert re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", u_out + u_err)


def test_enterprise_10_regex_cli() -> None:
    code, out, err = _run_cli("cli_apps/regex_cli.py", ["--pattern", r"([a-z]+)@([a-z.]+)", "--text", "admin@domain.com"])
    assert code == 0
    assert "Regex Studio Pro CLI" in out + err
    assert "admin@domain.com" in out + err


def test_enterprise_11_bundler_and_app_bundler(tmp_path: Path) -> None:
    b_code, b_out, b_err = _run_cli("cli_apps/bundler_cli.py", ["--entry", "./non_existent_file.py"])
    assert b_code == 1
    assert "Entry file not found" in b_out + b_err

    dummy_bin = tmp_path / "dummy-bin"
    dummy_bin.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
    icon_png = tmp_path / "icon.png"
    _make_minimal_png(icon_png)

    code, out, err = _run_cli(
        "cli_apps/app_bundler_cli.py",
        [
            "-b", str(dummy_bin),
            "-n", "SampleApp",
            "-i", "com.test.sample",
            "-v", "2.0.0",
            "-p", "all",
            "-c", str(icon_png),
            "-o", str(tmp_path),
        ],
    )
    assert code == 0, out + err
    assert (tmp_path / "SampleApp.app" / "Contents" / "Info.plist").exists()
    assert (tmp_path / "SampleApp-windows" / "SampleApp.exe").exists()
    assert (tmp_path / "SampleApp-windows" / "SampleApp.exe.manifest").exists()
    assert (tmp_path / "SampleApp-windows" / "SampleApp.ico").exists()
    assert (tmp_path / "SampleApp-windows" / "launch.cmd").exists()
    assert (tmp_path / "SampleApp-windows" / "install-shortcuts.ps1").exists()
    assert (tmp_path / "SampleApp.AppDir" / "AppRun").exists()
    assert (tmp_path / "SampleApp.AppDir" / "SampleApp.desktop").exists()
    assert (tmp_path / "SampleApp.AppDir" / "SampleApp.png").exists()
    assert (tmp_path / "SampleApp.AppDir" / "install.sh").exists()
    assert (tmp_path / "SampleApp.AppDir" / "usr" / "bin" / "SampleApp").exists()


def test_enterprise_12_network_cli() -> None:
    code, out, err = _run_cli("cli_apps/network_cli.py", ["--scan", "127.0.0.1", "--ports", "4567,9999", "--timeout", "100"])
    assert code == 0
    assert "Network Forensics Studio CLI" in out + err
    assert "127.0.0.1" in out + err


def test_enterprise_13_git_cli() -> None:
    code, out, err = _run_cli("cli_apps/git_cli.py", ["--status"])
    assert code == 0
    assert "Git Workbench CLI" in out + err
    assert "Branch" in out + err


def test_enterprise_14_markdown_cli() -> None:
    code, out, err = _run_cli("cli_apps/markdown_cli.py", ["--file", "./README.md", "--stats"])
    assert code == 0
    assert "Markdown Studio Pro CLI" in out + err
    assert "Words" in out + err
    assert "Reading Time" in out + err


def test_enterprise_15_color_cli() -> None:
    code, out, err = _run_cli("cli_apps/color_cli.py", ["--color", "#0284c7"])
    assert code == 0
    assert "Color & Design Token Studio CLI" in out + err
    assert "Contrast vs White" in out + err
    assert "50-950 Tonal Scale" in out + err


def test_enterprise_16_env_cli(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("APP_PORT=8080\nAPI_SECRET=super_secret_token_12345\n", encoding="utf-8")
    code, out, err = _run_cli("cli_apps/env_cli.py", ["--file", str(env_file)])
    assert code == 0
    assert "APP_PORT" in out + err


# ---------------------------------------------------------------------------
# 3. Sys Utils Modern CLI Suite Specification (11 specs)
# ---------------------------------------------------------------------------


def test_sysutils_01_tokei_cli() -> None:
    code, out, err = _run_cli("cli_apps/tokei_cli.py", ["py_simplegui"])
    assert code == 0
    assert "Python" in out + err


def test_sysutils_02_sd_cli() -> None:
    code, out, err = _run_cli("cli_apps/sd_cli.py", ["-c", "py_simplegui", "pyproject.toml"])
    assert code == 0
    assert re.search(r"match\(es\)", out + err)


def test_sysutils_03_gdu_cli() -> None:
    code, out, err = _run_cli("cli_apps/gdu_cli.py", ["-n", "-s", "py_simplegui"])
    assert code == 0
    assert "py_simplegui" in out + err


def test_sysutils_04_doggo_cli() -> None:
    h_code, h_out, _ = _run_cli("cli_apps/doggo_cli.py", ["--help"])
    assert h_code == 0
    assert "doggo" in h_out.lower()
    try:
        socket.gethostbyname("example.com")
    except OSError:
        pytest.skip("Offline environment; skipping live DNS query")
    code, out, _ = _run_cli("cli_apps/doggo_cli.py", ["example.com", "A", "--short"])
    assert code == 0
    assert re.search(r"\d+\.\d+\.\d+\.\d+", out)


def test_sysutils_05_ipinfo_cli() -> None:
    code, out, err = _run_cli("cli_apps/ipinfo_cli.py", ["192.168.1.0/24"])
    assert code == 0
    assert "192.168.1.0" in out + err
    assert "255.255.255.0" in out + err


def test_sysutils_06_subfinder_cli() -> None:
    code, out, err = _run_cli("cli_apps/subfinder_cli.py", ["--help"])
    assert code == 0
    assert "subfinder" in (out + err).lower()


def test_sysutils_07_procs_cli() -> None:
    code, out, err = _run_cli("cli_apps/procs_cli.py", ["-n", "5"])
    assert code == 0
    assert "PID" in out + err


def test_sysutils_08_watchexec_cli() -> None:
    code, out, err = _run_cli("cli_apps/watchexec_cli.py", ["--help"])
    assert code == 0
    assert "watchexec" in (out + err).lower()


def test_sysutils_09_fd_cli() -> None:
    code, out, err = _run_cli("cli_apps/fd_cli.py", ["pyproject.toml", "."])
    assert code == 0
    assert "pyproject.toml" in out + err


def test_sysutils_10_rip_cli(tmp_path: Path) -> None:
    code, _, _ = _run_cli("cli_apps/rip_cli.py", ["--graveyard", str(tmp_path / "grave"), "--seance"])
    assert code == 0


def test_sysutils_11_rad_cli() -> None:
    code, out, err = _run_cli("cli_apps/rad_cli.py", ["--list"])
    assert code == 0
    assert "44 Production-Grade Modules Catalog" in out + err
    assert "File & Storage" in out + err


# ---------------------------------------------------------------------------
# 4. Vault, Calculator, Ouch, TTS, Transcribe, Suite & Package CLI Integration
# ---------------------------------------------------------------------------


def test_vault_cli_roundtrip_and_wrong_password(tmp_path: Path) -> None:
    src = tmp_path / "secret.txt"
    src.write_text("Top secret payload 2026!", encoding="utf-8")
    enc_dir = tmp_path / "enc"
    dec_dir = tmp_path / "dec"
    env_pw = {"RADENC_PASSWORD": "correct-horse-battery"}

    # --password CLI flag must be rejected
    rej_code, _, _ = _run_cli("cli_apps/vault_cli.py", ["encrypt", str(src), "--password", "nope"])
    assert rej_code == 1

    e_code, e_out, e_err = _run_cli("cli_apps/vault_cli.py", ["encrypt", str(src), "--out", str(enc_dir)], env=env_pw)
    assert e_code == 0, e_out + e_err
    enc_file = enc_dir / "secret.txt.radenc"
    assert enc_file.exists()

    i_code, i_out, _ = _run_cli("cli_apps/vault_cli.py", ["info", str(enc_file)])
    assert i_code == 0
    assert "scrypt" in i_out.lower() or "radenc" in i_out.lower()

    w_code, _, _ = _run_cli(
        "cli_apps/vault_cli.py",
        ["decrypt", str(enc_file), "--out", str(dec_dir)],
        env={"RADENC_PASSWORD": "wrong-password"},
    )
    assert w_code == 2

    d_code, d_out, d_err = _run_cli("cli_apps/vault_cli.py", ["decrypt", str(enc_file), "--out", str(dec_dir)], env=env_pw)
    assert d_code == 0, d_out + d_err
    assert (dec_dir / "secret.txt").read_text(encoding="utf-8") == "Top secret payload 2026!"


def test_calculator_safe_math_and_ouch_roundtrip(tmp_path: Path) -> None:
    from cli_apps.calculator_cli import evaluate_safe_math

    assert evaluate_safe_math("2^8 + sqrt(16) * 3") == 268.0
    with pytest.raises(Exception):
        evaluate_safe_math("__import__('os').system('echo pwn')")

    src_file = tmp_path / "hello.txt"
    src_file.write_text("zip roundtrip content", encoding="utf-8")
    archive = tmp_path / "bundle.zip"
    c_code, _, c_err = _run_cli("cli_apps/ouch_cli.py", ["--compress", str(archive), "--input", str(src_file)])
    assert c_code == 0, c_err
    assert archive.exists()

    out_dir = tmp_path / "unzipped"
    d_code, _, d_err = _run_cli("cli_apps/ouch_cli.py", ["--decompress", str(archive), "--output", str(out_dir)])
    assert d_code == 0, d_err
    assert (out_dir / "hello.txt").read_text(encoding="utf-8") == "zip roundtrip content"


def test_tts_transcribe_suite_and_package_cli(tmp_path: Path) -> None:
    v_code, v_out, _ = _run_cli("cli_apps/tts_cli.py", ["voices", "--json"])
    assert v_code == 0
    assert "Zoey" in v_out

    f_code, f_out, _ = _run_cli("cli_apps/tts_cli.py", ["formats", "--json"])
    assert f_code == 0
    assert "wav" in f_out

    raw_doc = tmp_path / "sample.md"
    raw_doc.write_text("# Heading\n\nHello **world** from API!", encoding="utf-8")
    c_code, c_out, _ = _run_cli("cli_apps/tts_cli.py", ["clean", str(raw_doc)])
    assert c_code == 0
    assert "Hello" in c_out

    t_code, t_out, _ = _run_cli("cli_apps/transcribe_cli.py", ["--status", "--json"])
    assert t_code == 0
    assert "engines" in t_out.lower() or "whisper" in t_out.lower()

    s_code, s_out, _ = _run_cli("cli_apps/codecaine_suite_cli.py", ["--list", "--json"])
    assert s_code == 0
    assert "vault_cli" in s_out

    pkg_proc = subprocess.run(
        [sys.executable, "-m", "py_simplegui", "cli", "--list"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert pkg_proc.returncode == 0
    assert "81" in pkg_proc.stdout
    assert "api_cli" in pkg_proc.stdout
