"""Security and performance regression tests across core GUI, FileManager, CLI engines, SimpleCLI, and CLI apps."""

from __future__ import annotations

import gzip
import os
import secrets
import socket
import sqlite3
import stat
import struct
import time
import zipfile
from pathlib import Path

import pytest

from py_simplegui import create_window
from py_simplegui.controls import invoke_callback
from py_simplegui.designer import generate_python_code
from py_simplegui.dx_helpers import build_auto_form, compile_query_sql
from py_simplegui.system import _clean_app_id, _validate_safe_filename

from py_simplegui.filemanager.fm_code_dev_info import _validate_download_url
from py_simplegui.filemanager.fm_core import (
    FmError,
    absolute_path,
    assert_modifiable_target,
    create_context,
    safe_save_text,
)
from py_simplegui.filemanager.fm_crypto_vault_secrets import (
    CRYPTO_VAULT_SECRETS_OPERATIONS,
    aes256_gcm_decrypt,
    aes256_gcm_encrypt,
)
from py_simplegui.filemanager.fm_db_studio import _op_db_macros_run
from py_simplegui.filemanager.fm_net_ip_serve import _describe_cidr
from py_simplegui.filemanager.fm_paths import is_same_or_inside, protected_reason
from py_simplegui.filemanager.fm_terminal import terminal_supported, ws_read_frame
from py_simplegui.filemanager.fm_zip import _safe_rel_path, extract_zip

from py_simplegui.cli_engines.jq_engine import evaluate_json_query
from py_simplegui.cli_engines.math_engine import evaluate_safe_math
from py_simplegui.cli_engines.vault_engine import decrypt_file, encrypt_item
from py_simplegui.simplecli.redis_client import NamespacedRedis
from py_simplegui.simplecli.stdlib import Stdlib

from cli_apps.api_cli import main as api_cli_main
from cli_apps.ouch_cli import _decompress_bounded, assert_safe_archive_entry_path


# ---------------------------------------------------------------------------
# 1. Core GUI Security & Bug Regressions
# ---------------------------------------------------------------------------


def test_core_gui_xss_escaping_and_iframe_sandbox() -> None:
    win = create_window("XSS Test", 800, 600, auto_save_state=False)
    evil_id = "bad');alert(1)//"
    win.add_text_input("Val", id=evil_id)
    win.add_browser_view("javascript:alert(1)")
    win.add_star_rating("sr');alert(2)//", 3, 5)
    html = win.generate_html(hosted_mode=True)
    assert "window.sgEmit('sr');alert(2)" not in html
    assert r"sr\x27);alert(2)//" in html
    assert 'src="javascript:' not in html
    assert "allow-same-origin" not in html


def test_designer_codegen_and_system_path_sanitization() -> None:
    spec = {
        "title": "Demo",
        "width": 600,
        "height": 400,
        "theme": "apple_dark",
        "controls": [{"control_type": "button", "id": "b1');os.system('id')#", "text": "Click"}],
    }
    code = generate_python_code(spec)
    compile(code, "<designer_codegen>", "exec")
    assert "w.toast(" in code

    assert _clean_app_id("..") == "simplegui_app"
    assert "/" not in _clean_app_id("../../etc")
    assert ".." not in _clean_app_id(".._.._foo")
    with pytest.raises(ValueError):
        _validate_safe_filename("../secret.json")
    assert _validate_safe_filename("settings.json") == "settings.json"


def test_invoke_callback_single_call_and_dx_helpers_fixes() -> None:
    calls: list[int] = []

    def boom(_win: object) -> None:
        calls.append(1)
        raise ValueError("user bug")

    with pytest.raises(ValueError, match="user bug"):
        invoke_callback(boom, object())
    assert calls == [1]

    sql_res = compile_query_sql(
        {"combinator": "AND", "rules": [{"field": "a", "op": "=", "value": 1}, {"field": "b", "op": "in", "value": ["x", "y"]}]},
        dialect="postgres",
    )
    assert "$1" in sql_res["sql"] and "$2" in sql_res["sql"] and "$3" in sql_res["sql"]
    assert sql_res["params"] == [1, "x", "y"]

    w = create_window("Form", 600, 400, auto_save_state=False)
    build_auto_form(w, {"zero_slider": {"type": "slider", "min": 0, "max": 10, "default": 0}})
    assert w.get_value("zero_slider") == 0


# ---------------------------------------------------------------------------
# 2. FileManager Security & Performance Regressions
# ---------------------------------------------------------------------------


def test_fm_paths_and_sandbox_containment(tmp_path: Path) -> None:
    assert not is_same_or_inside("/tmp/..foo", "/tmp/dir", "linux")
    assert protected_reason("/System", platform="darwin", home="/Users/demo") is not None
    assert protected_reason("/system", platform="darwin", home="/Users/demo") is not None

    sandbox = tmp_path / "sandbox"
    outside = tmp_path / "outside"
    sandbox.mkdir()
    outside.mkdir()
    secret = outside / "secret.txt"
    secret.write_text("top-secret", encoding="utf-8")

    esc_link = sandbox / "escape.txt"
    esc_link.symlink_to(secret)

    ctx = create_context(home=str(sandbox), data_dir=str(sandbox / ".data"), sandbox_root=str(sandbox))
    with pytest.raises(FmError) as exc_info:
        absolute_path(ctx, str(esc_link))
    assert exc_info.value.code == "PROTECTED"

    with pytest.raises(FmError):
        assert_modifiable_target(ctx, str(esc_link))

    out_ok = safe_save_text(ctx, str(sandbox / "safe.txt"), "hello")
    assert Path(out_ok).read_text(encoding="utf-8") == "hello"


def test_fm_crypto_gcm_vault_traversal_and_secrets_rekey(tmp_path: Path) -> None:
    key = secrets.token_bytes(32)
    iv, ct, tag = aes256_gcm_encrypt(key, b"payload", b"aad")
    assert aes256_gcm_decrypt(key, iv, ct, tag, b"aad") == b"payload"

    with pytest.raises(FmError):
        aes256_gcm_decrypt(key, iv[:4], ct, tag, b"aad")
    with pytest.raises(FmError):
        aes256_gcm_decrypt(key, iv, ct, tag[:8], b"aad")

    ctx = create_context(home=str(tmp_path), data_dir=str(tmp_path / ".data"))
    evil_src = tmp_path / "good.txt"
    evil_src.write_bytes(b"secret-body")
    enc = CRYPTO_VAULT_SECRETS_OPERATIONS["vault/encrypt"](ctx, {"path": str(evil_src), "passphrase": "pw-strong-1"})
    # Craft vault with path-traversal name in header (matching AAD with bad name)
    salt = secrets.token_bytes(16)
    from py_simplegui.filemanager.fm_crypto_vault_secrets import _derive_key
    k2 = _derive_key("pw-strong-1", salt)
    bad_name = "../../pwned.txt"
    iv2, ct2, tag2 = aes256_gcm_encrypt(k2, b"ok", bad_name.encode("utf-8"))
    import json as _json
    hdr = _json.dumps({"magic": "FMVAULT1", "name": bad_name, "salt": salt.hex(), "iv": iv2.hex(), "tag": tag2.hex()}).encode("utf-8")
    crafted = Path(enc["path"])
    crafted.write_bytes(struct.pack("!I", len(hdr)) + hdr + ct2)
    dec = CRYPTO_VAULT_SECRETS_OPERATIONS["vault/decrypt"](ctx, {"path": str(crafted), "passphrase": "pw-strong-1"})
    assert Path(dec["path"]).parent == tmp_path.resolve()
    assert Path(dec["path"]).name == "pwned.txt"

    # secrets/change-password preserves saved items
    CRYPTO_VAULT_SECRETS_OPERATIONS["secrets/create"](ctx, {"password": "oldpass123"})
    CRYPTO_VAULT_SECRETS_OPERATIONS["secrets/save"](ctx, {"title": "Prod DB", "password": "s3cr3t"})
    CRYPTO_VAULT_SECRETS_OPERATIONS["secrets/change-password"](ctx, {"password": "newpass456", "currentPassword": "oldpass123"})
    CRYPTO_VAULT_SECRETS_OPERATIONS["secrets/lock"](ctx, {})
    CRYPTO_VAULT_SECRETS_OPERATIONS["secrets/unlock"](ctx, {"password": "newpass456"})
    listed = CRYPTO_VAULT_SECRETS_OPERATIONS["secrets/list"](ctx, {})
    assert len(listed["items"]) == 1
    assert listed["items"][0]["title"] == "Prod DB"
    assert "password" not in listed["items"][0]


def test_fm_zip_ssrf_db_terminal_and_cidr(tmp_path: Path) -> None:
    assert _safe_rel_path("../etc/passwd") is None
    assert _safe_rel_path("foo\x00bar.txt") is None

    zpath = tmp_path / "slip.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("../evil.txt", "nope")
        zf.writestr("good.txt", "yes")
    ctx = create_context(home=str(tmp_path), data_dir=str(tmp_path / ".data"))
    res = extract_zip(ctx, str(zpath))
    assert res["files"] == 1 and res["skipped"] == 1
    assert not (tmp_path / "evil.txt").exists()

    for bad_url in ("http://127.0.0.1/x", "http://[::1]/x", "http://169.254.169.254/latest", "http://10.0.0.5/x"):
        with pytest.raises(FmError) as e:
            _validate_download_url(ctx, bad_url)
        assert e.value.code == "FORBIDDEN_HOST"

    db_file = tmp_path / "ro.sqlite"
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO items (name) VALUES ('ok')")
    conn.commit()
    conn.close()
    assert _op_db_macros_run(ctx, {"path": str(db_file), "sql": "SELECT name FROM items"})["rows"] == [["ok"]]
    with pytest.raises(FmError):
        _op_db_macros_run(ctx, {"path": str(db_file), "sql": "PRAGMA writable_schema = ON"})
    with pytest.raises(FmError):
        _op_db_macros_run(ctx, {"path": str(db_file), "sql": "SELECT 1; DROP TABLE items"})

    assert terminal_supported("win32") is False

    # Oversized / unmasked WebSocket frame rejected before payload allocation
    s1, s2 = socket.socketpair()
    try:
        # FIN=1 text, MASK=0 (unmasked)
        s1.sendall(b"\x81\x02hi")
        with pytest.raises(ValueError, match="masked"):
            ws_read_frame(s2, max_len=1024, require_mask=True)
    finally:
        s1.close()
        s2.close()

    s3, s4 = socket.socketpair()
    try:
        # FIN=1 text, MASK=1, length=1000 > max_len=64
        s3.sendall(bytes([0x81, 0xFE]) + struct.pack("!H", 1000) + b"\x00\x00\x00\x00")
        with pytest.raises(ValueError, match="too large"):
            ws_read_frame(s4, max_len=64, require_mask=True)
    finally:
        s3.close()
        s4.close()

    # O(1) CIDR /8 fast calculation
    t0 = time.perf_counter()
    cidr = _describe_cidr("10.0.0.1/8")
    assert time.perf_counter() - t0 < 0.2
    assert cidr["firstHost"] == "10.0.0.1"
    assert cidr["lastHost"] == "10.255.255.254"


# ---------------------------------------------------------------------------
# 3. CLI Engines & SimpleCLI Regressions
# ---------------------------------------------------------------------------


def test_cli_engines_and_simplecli_guards(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        evaluate_safe_math("2 ** 10000")
    with pytest.raises(ValueError):
        evaluate_safe_math("fact(5000)")
    with pytest.raises(ValueError):
        evaluate_safe_math("__import__('os')")

    nested: Any = {"x": 1}
    for _ in range(40):
        nested = [nested]
    deep_q = "map(" * 40 + ".x" + ")" * 40
    with pytest.raises(ValueError, match="depth"):
        evaluate_json_query(nested, deep_q)

    with pytest.raises(ValueError, match="http"):
        Stdlib.httpRequest("GET", "file:///etc/passwd")

    r = NamespacedRedis(in_memory=True)
    assert r.ping() == "PONG"
    with pytest.raises(ValueError):
        r._send_raw("SET\r\nFLUSHALL", "k", "v")

    src = tmp_path / "secret.txt"
    src.write_bytes(b"vault-engine-data")
    enc = encrypt_item({"path": str(src), "password": "VeryStrongPassword!99"})
    enc_mode = stat.S_IMODE(os.stat(enc["outputPath"]).st_mode)
    assert enc_mode == 0o600
    src.unlink()
    dec = decrypt_file({"path": enc["outputPath"], "password": "VeryStrongPassword!99"})
    assert Path(dec["outputPath"]).read_bytes() == b"vault-engine-data"


# ---------------------------------------------------------------------------
# 4. CLI Apps Regressions
# ---------------------------------------------------------------------------


def test_cli_apps_ouch_and_api_guards(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Zip-slip"):
        assert_safe_archive_entry_path("../outside.txt", str(tmp_path))
    with pytest.raises(ValueError, match="Unsafe archive"):
        assert_safe_archive_entry_path("bad\x00name.txt", str(tmp_path))

    # Gzip bounded decompression succeeds cleanly on valid small stream
    gz_raw = gzip.compress(b"hello bounded")
    assert _decompress_bounded(gz_raw, "gz") == b"hello bounded"

    # api_cli rejects non-http/https schemes and preserves --curl output
    rc_bad = api_cli_main(["-u", "file:///etc/passwd"])
    assert rc_bad == 1
    rc_curl = api_cli_main(["-u", "https://api.test/v1", "-m", "GET", "--curl"])
    assert rc_curl == 0
    captured = capsys.readouterr().out
    assert "curl -X GET" in captured
    assert "https://api.test/v1" in captured
