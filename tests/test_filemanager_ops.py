"""End-to-end filesystem, trash, archive, SQLite, crypto, and secrets tests."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest

from py_simplegui.filemanager import API_OPERATIONS_MAP, FmError, create_context


def test_core_file_lifecycle_trash_and_zip(tmp_path):
    home = tmp_path / "home"
    work = home / "Work"
    dest = home / "Dest"
    work.mkdir(parents=True)
    dest.mkdir(parents=True)
    ctx = create_context(home=str(home), data_dir=str(tmp_path / "data"))

    # mkdir & newfile & rename (including case-only)
    mk = API_OPERATIONS_MAP["mkdir"](ctx, {"parent": str(work), "name": "alpha"})
    assert os.path.isdir(mk["path"])
    nf = API_OPERATIONS_MAP["newfile"](ctx, {"parent": mk["path"], "name": "hello.txt", "content": "world"})
    assert Path(nf["path"]).read_text("utf-8") == "world"

    ren = API_OPERATIONS_MAP["rename"](ctx, {"path": nf["path"], "name": "Hello.txt"})
    assert os.path.isfile(ren["to"])

    # list & search & props & preview
    lst = API_OPERATIONS_MAP["list"](ctx, {"path": mk["path"]})
    assert lst["total"] == 1
    srch = API_OPERATIONS_MAP["search"](ctx, {"path": str(work), "query": "Hello*"})
    assert len(srch["entries"]) == 1
    prev = API_OPERATIONS_MAP["preview"](ctx, {"path": ren["to"]})
    assert prev["preview"]["type"] == "text" and "world" in prev["preview"]["text"]

    # bulk rename
    f2 = API_OPERATIONS_MAP["newfile"](ctx, {"parent": mk["path"], "name": "note_two.txt", "content": "2"})["path"]
    br = API_OPERATIONS_MAP["bulkrename"](ctx, {
        "folder": mk["path"],
        "names": ["Hello.txt", "note_two.txt"],
        "spec": {"mode": "number", "pattern": "doc_{n}", "padding": 2},
        "apply": True,
    })
    assert br["applied"] is True
    assert os.path.isfile(os.path.join(mk["path"], "doc_01.txt"))
    assert os.path.isfile(os.path.join(mk["path"], "doc_02.txt"))

    # zip & extract
    zp = API_OPERATIONS_MAP["zip"](ctx, {"paths": [mk["path"]], "name": "bundle"})
    assert zp["files"] == 2 and os.path.isfile(zp["zipPath"])
    ex = API_OPERATIONS_MAP["unzip"](ctx, {"path": zp["zipPath"]})
    assert ex["files"] == 2 and os.path.isdir(ex["folder"])

    # copy & move replace sends old target to Recycle Bin
    doc1 = os.path.join(mk["path"], "doc_01.txt")
    copied = API_OPERATIONS_MAP["copy"](ctx, {"sources": [doc1], "dest": str(dest)})
    assert copied["results"][0]["ok"] is True

    # trash & restore
    tr = API_OPERATIONS_MAP["trash"](ctx, {"paths": [doc1]})
    assert tr["results"][0]["ok"] is True
    tid = tr["results"][0]["value"]["id"]
    assert not os.path.exists(doc1)
    assert len(API_OPERATIONS_MAP["trash/list"](ctx, {})["items"]) == 1

    rst = API_OPERATIONS_MAP["trash/restore"](ctx, {"ids": [tid]})
    assert rst["results"][0]["ok"] is True
    assert os.path.exists(rst["results"][0]["value"]["restoredTo"])

    # delete permanently requires confirm: True
    with pytest.raises(FmError) as ei:
        API_OPERATIONS_MAP["delete"](ctx, {"paths": [doc1]})
    assert ei.value.code == "NEEDS_CONFIRM"


def test_sqlite_creation_and_db_studio(tmp_path):
    work = tmp_path / "home" / "Data"
    work.mkdir(parents=True)
    ctx = create_context(home=str(tmp_path / "home"), data_dir=str(tmp_path / "data"))

    created = API_OPERATIONS_MAP["newsqlite"](ctx, {"parent": str(work), "name": "app", "template": "starter"})
    db_path = created["path"]
    assert db_path.endswith(".sqlite")

    chk = API_OPERATIONS_MAP["db/sqlite/check"](ctx, {"path": db_path})
    assert chk["valid"] is True
    assert any(t["name"] == "users" for t in chk["tables"])
    chk_batch = API_OPERATIONS_MAP["db/sqlite/check"](ctx, {"paths": [db_path]})
    assert chk_batch["results"] == [{"path": db_path, "sqlite": True}]

    prev = API_OPERATIONS_MAP["preview"](ctx, {"path": db_path})
    assert prev["preview"]["rich"]["kind"] == "sqlite"

    q = API_OPERATIONS_MAP["db/macros/run"](ctx, {"path": db_path, "sql": "SELECT name FROM users ORDER BY id"})
    assert q["columns"] == ["name"]
    assert q["rows"][0] == ["Ada Lovelace"]


def test_crypto_vault_secrets_and_sd(tmp_path):
    work = tmp_path / "home" / "Src"
    work.mkdir(parents=True)
    f = work / "hello.txt"
    f.write_text("foo_bar and foo_baz", encoding="utf-8")

    ctx = create_context(home=str(tmp_path / "home"), data_dir=str(tmp_path / "data"))

    # Crypto roundtrip
    enc = API_OPERATIONS_MAP["crypto/encrypt"](ctx, {"text": "secret-payload", "password": "correct-horse-battery"})
    dec = API_OPERATIONS_MAP["crypto/decrypt"](ctx, {"text": enc["encrypted"], "password": "correct-horse-battery"})
    assert dec["text"] == "secret-payload"

    # File vault roundtrip
    ve = API_OPERATIONS_MAP["vault/encrypt"](ctx, {"path": str(f), "passphrase": "vault-password"})
    f.unlink()
    vd = API_OPERATIONS_MAP["vault/decrypt"](ctx, {"path": ve["path"], "passphrase": "vault-password"})
    assert Path(vd["path"]).read_text("utf-8") == "foo_bar and foo_baz"

    # Secrets vault + RFC 6238 TOTP
    API_OPERATIONS_MAP["secrets/create"](ctx, {"password": "master-secret-password"})
    API_OPERATIONS_MAP["secrets/save"](ctx, {"title": "GitHub", "username": "dev", "password": "pw!", "totpSecret": "JBSWY3DPEHPK3PXP"})
    items = API_OPERATIONS_MAP["secrets/list"](ctx, {})["items"]
    assert len(items) == 1
    totp = API_OPERATIONS_MAP["secrets/totp"](ctx, {"id": items[0]["id"]})
    assert len(totp["code"]) == 6 and totp["code"].isdigit()

    # sd find & replace + undo
    app = API_OPERATIONS_MAP["sd/apply"](ctx, {"root": str(work), "find": "foo_", "replace": "qux_"})
    assert app["applied"] == 1
    assert f.read_text("utf-8") == "qux_bar and qux_baz"
    API_OPERATIONS_MAP["sd/undo"](ctx, {})
    assert f.read_text("utf-8") == "foo_bar and foo_baz"
