"""Comprehensive tests for `py_simplegui.rad` / `rad_stdlib` & offline `python_std_bible` catalog."""

from __future__ import annotations

import ast
import decimal
import sys
import tarfile
import io
import zipfile
from pathlib import Path

import pytest

import rad
import rad_stdlib
from py_simplegui import rad as pkg_rad
from simple_cli import rad as scli_rad


def test_rad_shims_dual_case_and_stdlib_only_imports() -> None:
    assert rad.rad is pkg_rad.rad
    assert rad_stdlib.rad is pkg_rad.rad
    assert scli_rad is pkg_rad.rad
    assert len(rad.rad) >= 58

    # Dual snake_case and camelCase access
    assert rad.strutils.to_camel_case("hello_world_rad") == "helloWorldRad"
    assert rad.strutils.toCamelCase("hello_world_rad") == "helloWorldRad"
    assert rad.sliceutils.chunk([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]

    # AST audit: strictly Python stdlib imports and zero /Downloads references
    rad_dir = Path(__file__).resolve().parent.parent / "py_simplegui" / "rad"
    stdlib_names = set(sys.stdlib_module_names) | {"compression", "annotationlib"}
    for py_file in sorted(rad_dir.glob("*.py")):
        src = py_file.read_text(encoding="utf-8")
        assert "/Downloads/" not in src, f"Runtime path dependency in {py_file.name}"
        tree = ast.parse(src, filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top in stdlib_names, f"Non-stdlib import {top!r} in {py_file.name}"
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    continue
                if node.module:
                    top = node.module.split(".")[0]
                    assert top in stdlib_names, f"Non-stdlib import {top!r} in {py_file.name}"


def test_python_std_bible_catalog() -> None:
    cats = rad.bible.categories()
    assert len(cats) >= 31
    mods = rad.bible.list_modules()
    assert len(mods) >= 229

    sq = rad.bible.get_module("sqlite3")
    assert sq is not None and sq["available"] is True and sq["rad_helper"] == "sqliteutils"
    assert any(h["name"] == "compression.zstd" for h in rad.bible.search("zstd"))
    assert any(h["name"] == "graphlib" for h in rad.bible.search("graphlib"))
    assert len(rad.bible.whats_new_315()) >= 4
    assert len(rad.bible.whats_new_314()) >= 4


def test_storage_formats_archives_and_security(tmp_path: Path) -> None:
    # fileutils + fsutils
    p = tmp_path / "data.json"
    rad.fileutils.save_json(p, {"ok": True})
    assert rad.fileutils.load_json(p) == {"ok": True}
    assert rad.fileutils.parse_bytes("2 KB") == 2048
    with rad.fsutils.TemporaryWorkspace() as ws:
        f1 = ws / "a.txt"
        f2 = ws / "b.txt"
        f1.write_text("line1\nline2\n", encoding="utf-8")
        f2.write_text("line1\nline2\n", encoding="utf-8")
        assert rad.fsutils.compare_files(f1, f2) is True
        assert rad.fsutils.read_nth_line(f1, 2) == "line2"

    # sqliteutils KV, JSON store, FTS5, migrations
    conn = rad.sqliteutils.open_db(":memory:")
    rad.sqliteutils.create_kv_table(conn)
    rad.sqliteutils.set_kv(conn, "k1", {"v": 1})
    assert rad.sqliteutils.get_kv(conn, "k1") == {"v": 1}
    assert rad.sqliteutils.increment_kv(conn, "cnt", 3) == 3
    rad.sqliteutils.create_json_store(conn)
    rad.sqliteutils.save_doc(conn, "d1", {"title": "Hello"})
    assert rad.sqliteutils.load_doc(conn, "d1")["title"] == "Hello"
    rad.sqliteutils.create_fts_table(conn, "docs_fts", ["title", "body"])
    rad.sqliteutils.index_fts(conn, "docs_fts", {"title": "Python", "body": "Standard library bible"})
    assert len(rad.sqliteutils.search_fts(conn, "docs_fts", "bible")) == 1
    assert rad.sqliteutils.run_migrations(conn, ["CREATE TABLE m1 (id INTEGER PRIMARY KEY)"]) == 1
    rad.sqliteutils.close_db(conn)

    # persistutils (shelve + marshal)
    with rad.persistutils.ShelfStore(tmp_path / "shelf_db") as sh:
        sh.set("greeting", "hello")
        assert sh.get("greeting") == "hello"
    assert rad.persistutils.marshal_loads(rad.persistutils.marshal_dumps([1, 2, 3])) == [1, 2, 3]

    # tomlutils + formatutils (INI, plist, email, mime)
    t_str = rad.tomlutils.stringify_toml({"app": {"name": "demo", "port": 8080}})
    assert rad.tomlutils.parse_toml(t_str)["app"]["port"] == 8080
    ini_s = rad.formatutils.dict_to_ini({"server": {"host": "localhost"}})
    assert rad.formatutils.ini_to_dict(ini_s)["server"]["host"] == "localhost"
    pl = rad.formatutils.plist_dumps({"k": [1, 2]}, fmt="binary")
    assert rad.formatutils.plist_loads(pl) == {"k": [1, 2]}
    raw_mail = rad.formatutils.build_email("Hi", "a@example.com", "b@example.com", "Hello body")
    assert rad.formatutils.parse_email(raw_mail)["subject"] == "Hi"
    assert rad.formatutils.guess_mime("app.json") == "application/json"

    # archiveutils + tarutils zip-slip / tar-slip protection
    zbytes = rad.archiveutils.zip_files({"safe/hi.txt": "hello"})
    assert rad.archiveutils.read_zip_text(zbytes, "safe/hi.txt") == "hello"
    with pytest.raises(ValueError, match="traversal"):
        rad.archiveutils.safe_join(tmp_path, "../evil.txt")

    evil_zip = io.BytesIO()
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../escape.txt", "bad")
    with pytest.raises(ValueError, match="traversal"):
        rad.archiveutils.unzip_to_dir(evil_zip.getvalue(), tmp_path / "out_z")

    tbytes = rad.tarutils.pack_tar_gz({"a.txt": "alpha"})
    assert rad.tarutils.unpack_tar_gz(tbytes)["a.txt"] == b"alpha"

    evil_tar = io.BytesIO()
    with tarfile.open(fileobj=evil_tar, mode="w") as tf:
        ti = tarfile.TarInfo("../escape_tar.txt")
        data = b"nope"
        ti.size = len(data)
        tf.addfile(ti, io.BytesIO(data))
    with pytest.raises(ValueError, match="traversal"):
        rad.tarutils.extract_tar_file(evil_tar.getvalue(), tmp_path / "out_t")

    # compressutils
    for algo in ("gzip", "deflate", "bz2", "lzma"):
        c = rad.compressutils.compress(b"hello world", algo=algo)
        assert rad.compressutils.decompress(c, algo="auto") == b"hello world"

    # stateutils + cacheutils
    st = rad.stateutils.AppStateStore(tmp_path / "st.json", {"v": 1})
    st.snapshot()
    st.set("v", 99)
    assert st.rollback() is True and st.get("v") == 1
    ttl = rad.cacheutils.TTLCache(default_ttl_ms=5000)
    assert ttl.get_or_set("x", lambda: 42) == 42


def test_collections_binary_math_decimal_stats_bits_graph() -> None:
    assert rad.arrutils.group_by([1, 2, 3, 4], lambda x: x % 2) == {1: [1, 3], 0: [2, 4]}
    assert rad.arrutils.binary_search([1, 3, 5, 7], 5) == 2

    obj: dict = {}
    rad.objutils.set(obj, "a.b.c", 10)
    assert rad.objutils.get(obj, "a.b.c") == 10
    frozen = rad.objutils.deep_freeze({"k": [1, 2]})
    with pytest.raises(TypeError):
        frozen["k"] = 3

    trie = rad.structutils.SimpleTrie()
    trie.insert("apple")
    trie.insert("app")
    assert trie.autocomplete("ap") == ["app", "apple"]
    dsu = rad.structutils.DisjointSet([1, 2, 3])
    dsu.union(1, 2)
    assert dsu.connected(1, 2) and not dsu.connected(1, 3)

    packed = rad.binaryutils.pack_struct(">IH", 42, 7)
    assert rad.binaryutils.unpack_struct(">IH", packed) == (42, 7)
    sl = rad.binaryutils.SortedList([3, 1])
    sl.add(2)
    assert sl.to_list() == [1, 2, 3]

    reg = rad.statutils.linear_regression([1, 2, 3], [2, 4, 6])
    assert round(reg["slope"], 4) == 2.0 and round(reg["r2"], 4) == 1.0
    assert rad.mathutils.is_prime(17) and rad.mathutils.prime_factors(12) == [2, 2, 3]

    # Exact decimal money splitting
    shares = rad.decimalutils.split_amount("100.00", 3)
    assert sum(shares) == decimal.Decimal("100.00")
    assert shares == [decimal.Decimal("33.34"), decimal.Decimal("33.33"), decimal.Decimal("33.33")]

    bs = rad.bitutils.BitSet()
    bs.set(3)
    assert bs.get(3) and bs.popcount() == 1
    assert rad.bitutils.combine_flags(1, 4, 8) == 13

    g = rad.graphutils.new_graph()
    g.add_edge("a", "b", 1)
    g.add_edge("b", "c", 2)
    g.add_edge("a", "c", 10)
    assert g.topological_sort() == ["a", "b", "c"]
    path, dist = g.shortest_path("a", "c")
    assert path == ["a", "b", "c"] and dist == 3.0


def test_strings_markup_xml_xxe_and_colors() -> None:
    assert rad.strutils.mask_email("alice@example.com").startswith("a")
    assert rad.textutils.strip_accents("café") == "cafe"
    assert rad.regexutils.find_named_groups(r"(?P<k>\w+)=(?P<v>\d+)", "x=9") == {"k": "x", "v": "9"}
    assert rad.templateutils.render_template("Hi {{name | upper}}", {"name": "ada"}) == "Hi ADA"
    assert rad.colorutils.contrast_ratio("#000000", "#ffffff") == 21.0
    assert rad.colorutils.is_accessible("#000000", "#ffffff", "AAA") is True

    cleaned = rad.htmlutils.safe_html('<p onclick="x()">hi</p><script>evil()</script>')
    assert "script" not in cleaned and "onclick" not in cleaned
    assert rad.htmlutils.extract_links('<a href="https://example.com">go</a>') == ["https://example.com"]

    assert rad.xmlutils.xml_to_dict("<root><item>1</item></root>") == {"root": {"item": {"#text": "1"}}}
    with pytest.raises(ValueError, match="XXE"):
        rad.xmlutils.xml_parse('<!DOCTYPE foo [<!ENTITY xxe "bad">]><r>&xxe;</r>')

    assert rad.diffutils.diff_stats("a\nb", "a\nc") == {"added": 1, "removed": 1, "unchanged": 1}


def test_system_py315_audio_debug_and_network_logic(tmp_path: Path) -> None:
    assert rad.sysutils.exec_safe([sys.executable, "-c", "print('ok')"])["stdout"].strip() == "ok"
    assert rad.shellutils.pipe_cmds([[sys.executable, "-c", "print('hi')"]])["stdout"].strip() == "hi"
    assert "def greet" in rad.transpileutils.strip_types("def greet(name: str) -> str:\n    return name\n")

    mem = rad.debugutils.trace_memory(lambda: [0] * 1000)
    assert mem["peak_bytes"] >= 0
    assert rad.debugutils.benchmark_snippet("1 + 1", number=100) >= 0

    fd = rad.py315utils.frozendict(host="127.0.0.1", port=8080)
    assert hash(fd) == hash(rad.py315utils.frozendict(port=8080, host="127.0.0.1"))
    s1 = rad.py315utils.sentinel("UNSET")
    assert s1 is rad.py315utils.sentinel("UNSET")
    assert rad.py315utils.run_in_subinterpreter("x = 1 + 1")["ok"] is True

    wav = tmp_path / "t.wav"
    rad.audioutils.write_wav_tone(wav, freq_hz=440, duration_s=0.05)
    info = rad.audioutils.read_wav_info(wav)
    assert info["sample_rate"] == 44100 and info["frames"] > 0
    assert rad.audioutils.compute_wav_rms(rad.audioutils.read_wav_samples(wav)) > 0

    assert rad.semverutils.bump_version("1.2.3", "minor") == "1.3.0"
    assert rad.cronutils.parse_cron("*/5 * * * *")["minute"] == "*/5"

    # iputils + jwtutils + hashutils + flowutils + eventutils + datetimeutils
    assert rad.iputils.cidr_contains("10.0.0.0/24", "10.0.0.42") is True
    assert rad.iputils.parse_cookies("sid=abc; theme=dark") == {"sid": "abc", "theme": "dark"}

    tok = rad.jwtutils.sign_jwt({"role": "admin"}, "secret-key", expires_in_sec=60)
    assert rad.jwtutils.verify_jwt(tok, "secret-key")["role"] == "admin"
    with pytest.raises(ValueError, match="signature"):
        rad.jwtutils.verify_jwt(tok, "wrong-key")

    bf = rad.hashutils.create_bloom_filter(256, 3)
    bf.add("python")
    assert bf.might_contain("python") is True

    rl = rad.flowutils.RateLimiter(rate=100, capacity=2)
    assert rl.allow() is True and rl.allow() is True and rl.allow() is False

    cb = rad.flowutils.CircuitBreaker(failure_threshold=1, recovery_timeout_s=60)
    with pytest.raises(RuntimeError):
        cb.call(lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    assert cb.state == "OPEN"

    em = rad.eventutils.new_emitter()
    seen: list[str] = []
    em.on("ping", lambda v: seen.append(v))
    em.emit("ping", "ok")
    assert seen == ["ok"]

    dt_utc = rad.datetimeutils.now_utc()
    dt_ny = rad.datetimeutils.convert_tz(dt_utc, "America/New_York")
    assert dt_ny.tzinfo is not None
    assert rad.datetimeutils.is_leap_year(2024) is True
    assert rad.datetimeutils.business_days_between("2026-12-14", "2026-12-18") == 5
