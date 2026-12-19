"""Comprehensive parity & pure-stdlib tests for `py_simplegui.simplecli` / `simple_cli`."""

from __future__ import annotations

import ast
import json
import os
import stat
import sys
import time
from pathlib import Path

import pytest

import simple_cli
import simplecli
from py_simplegui import simplecli as pkg_simplecli
from py_simplegui.simplecli import (
    Ansi,
    BackendApiError,
    ConfigStore,
    ExecResult,
    FilePickerOptions,
    FormField,
    FormFieldKind,
    InMemoryRedisClient,
    LRUCache,
    LogLevel,
    Logger,
    MinHeap,
    NamespacedRedis,
    PathMode,
    PriorityQueue,
    Prompts,
    Queue,
    RingBuffer,
    SetCollection,
    SimpleCLI,
    Stack,
    Stdlib,
    Sys,
    TreeNode,
    buildQueryString,
    createApiClient,
    createRedisNamespace,
    interpolateVars,
    newApp,
    parseLinkNextHeader,
    parseQueryString,
)


def test_root_shims_and_stdlib_only_imports() -> None:
    assert simple_cli.SimpleCLI is pkg_simplecli.SimpleCLI
    assert simplecli.SimpleCLI is pkg_simplecli.SimpleCLI
    assert simple_cli.new_app is pkg_simplecli.new_app

    scli_dir = Path(__file__).resolve().parent.parent / "py_simplegui" / "simplecli"
    stdlib_names = set(sys.stdlib_module_names)
    for py_file in sorted(scli_dir.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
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


def test_ansi_styles_colors_and_cursor() -> None:
    s = Ansi.hex("#00ff88", Ansi.bold("hi"))
    assert "\x1b[38;2;0;255;136m" in s
    assert Ansi.stripAnsi(s) == "hi"
    assert Ansi.stringWidth(s) == 2
    assert "\x1b[38;2;" in Ansi.hsl(180, 100, 50, "c")
    assert "\x1b[38;5;42m" in Ansi.color256(42, "x")
    assert Ansi.cursorUp(3) == "\x1b[3A"
    assert Ansi.cursorTo(5, 2) == "\x1b[2;5H"
    assert Ansi.clearScreen() == "\x1b[2J\x1b[H"


def test_logger_and_config_store(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log_file = tmp_path / "app.log"
    lg = Logger(level="warn", log_file=str(log_file), no_color=True)
    lg.debug("skip")
    lg.info("skip")
    lg.warn("hello", {"k": 1})
    lg.error("boom")
    err_out = capsys.readouterr().err
    assert "hello" in err_out and "boom" in err_out
    assert "skip" not in log_file.read_text(encoding="utf-8")

    cfg_path = tmp_path / "cfg" / "config.json"
    cfg = ConfigStore("test-app", custom_path=cfg_path)
    cfg.set("db.host", "127.0.0.1").set("db.port", 5432)
    assert cfg.get("db.host") == "127.0.0.1"
    assert cfg.has("db.port")
    assert cfg.get("__proto__.x", "safe") == "safe"
    cfg.set("__proto__.polluted", True)
    assert stat.S_IMODE(os.stat(cfg_path).st_mode) == 0o600
    assert cfg.delete("db.port") is True
    assert cfg.has("db.port") is False


def test_prompts_with_injected_input(tmp_path: Path) -> None:
    def feed(*lines: str):
        it = iter(lines)
        return lambda _prompt="": next(it, "")

    assert Prompts.promptEmail("Email", _input_fn=feed("bad", "ada@example.com")) == "ada@example.com"
    assert Prompts.promptUrl("URL", _input_fn=feed("nope", "https://example.com")) == "https://example.com"
    assert Prompts.promptNumber("Num", min_val=1, max_val=10, _input_fn=feed("99", "7")) == 7.0
    assert Prompts.select("Pick", ["a", "b", "c"], _input_fn=feed("2")) == "b"
    assert Prompts.multiSelect("Pick many", ["x", "y", "z"], _input_fn=feed("1,3")) == ["x", "z"]
    assert Prompts.fuzzySelect("Find", ["apple", "banana", "blueberry"], _input_fn=feed("bbr")) == "blueberry"

    target = tmp_path / "notes.txt"
    target.write_text("hi", encoding="utf-8")
    assert Prompts.promptPath("File", mode=PathMode.FILE_ONLY, _input_fn=feed(str(target))) == str(target.resolve())

    picked = Prompts.filePicker(
        "Pick",
        FilePickerOptions(start_dir=str(tmp_path), extensions=[".txt"]),
        _input_fn=feed("2"),
    )
    assert picked == str(target.resolve())

    form_out = Prompts.form(
        "Setup",
        [
            FormField(key="user", label="User", kind=FormFieldKind.TEXT),
            FormField(key="count", label="Count", kind=FormFieldKind.NUMBER, default_val=2),
            FormField(key="ok", label="OK", kind=FormFieldKind.BOOLEAN, default_val=True),
        ],
        _input_fn=feed("ada", "5", "n"),
    )
    assert form_out == {"user": "ada", "count": 5.0, "ok": False}


def test_simplecli_run_completions_docs_widgets_and_zipapp(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    app = newApp("mytool", "2.1.0").setDescription("Demo CLI tool").setNoColor(True)
    app.addFlagString("env", "e", "dev", "Environment", ["dev", "prod"])
    ran: dict[str, object] = {}

    def setup_build(sub: SimpleCLI) -> None:
        sub.addFlagBool("release", "r", False, "Release mode")
        sub.action(lambda flags, args: ran.update({"flags": flags, "args": args}))

    app.command("build", "Build project", setup_build)
    assert app.run(["--env", "prod", "build", "-r", "src"]) is True
    assert ran == {"flags": {"release": True}, "args": ["src"]}
    assert app.getFlagString("env") == "prod"
    assert "build" in app.getSubcommands()

    for sh in ("bash", "zsh", "fish"):
        comp = app.generateCompletions(sh)
        assert "build" in comp and "env" in comp

    assert app.parseArgs(["--completion", "bash"]) is False
    assert "complete -F" in capsys.readouterr().out

    docs = app.generateMarkdownDocs()
    assert "# mytool" in docs and "### `build`" in docs
    man = app.generateManPage()
    assert '.TH "MYTOOL" "1"' in man

    diff = app.diffText("alpha\nbeta", "alpha\ngamma")
    assert "-beta" in diff and "+gamma" in diff
    md = app.renderMarkdown("# Title\n- **item** `code`")
    assert "TITLE" in md and "item" in md

    state_file = tmp_path / "state.json"
    app.setState("token", "abc").saveState(str(state_file))
    assert stat.S_IMODE(os.stat(state_file).st_mode) == 0o600
    app2 = newApp("mytool")
    app2.loadState(str(state_file))
    assert app2.getState("token") == "abc"

    # zipapp bundle test (pure stdlib)
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__main__.py").write_text("print('zipapp-ok')\n", encoding="utf-8")
    out_pyz = tmp_path / "tool.pyz"
    SimpleCLI.compileBinary(str(pkg), str(out_pyz))
    assert out_pyz.exists()
    res = Sys.exec(f'"{sys.executable}" "{out_pyz}"')
    assert res.exitCode == 0 and "zipapp-ok" in res.output


def test_backend_client_full_workflow(tmp_path: Path) -> None:
    items: dict[int, dict[str, object]] = {1: {"id": 1, "name": "Ada"}}
    flaky = {"n": 0}
    seen_headers: dict[str, str] = {}

    def get_echo(req):
        seen_headers.clear()
        seen_headers.update(req.headers)
        return 200, {"headers": req.headers, "query": req.query}

    def list_items(_req):
        return 200, list(items.values())

    def get_item(_req, params):
        item = items.get(int(params["id"]))
        return (200, item) if item else (404, {"error": "not found"})

    def create_item(req):
        data = req.json() or {}
        nid = max(items.keys(), default=0) + 1
        obj = {"id": nid, "name": data.get("name", "")}
        items[nid] = obj
        return 201, obj

    def update_item(req, params):
        iid = int(params["id"])
        data = req.json() or {}
        items[iid] = {"id": iid, "name": data.get("name", "")}
        return 200, items[iid]

    def patch_item(req, params):
        iid = int(params["id"])
        data = req.json() or {}
        items[iid].update(data)
        return 200, items[iid]

    def delete_item(_req, params):
        items.pop(int(params["id"]), None)
        return 200, {"deleted": True}

    def flaky_ep(_req):
        flaky["n"] += 1
        if flaky["n"] < 2:
            return 503, {"error": "busy"}
        return 200, {"ok": True, "attempt": flaky["n"]}

    def pages_ep(req):
        page = int(req.query.get("page", "1"))
        if page == 1:
            return 200, {"items": [1, 2]}, {"Link": '<' + req.url.split('?')[0] + '?page=2>; rel="next"'}
        return 200, {"items": [3, 4]}

    def sse_ep(_req):
        body = "event: ping\ndata: {\"n\":1}\n\nevent: ping\ndata: {\"n\":2}\n\n"
        return 200, body, {"Content-Type": "text/event-stream"}

    def jsonl_ep(_req):
        return 200, '{"a":1}\n{"a":2}\n', {"Content-Type": "application/x-ndjson"}

    def upload_ep(req):
        return 200, {"size": len(req.body), "ctype": req.headers.get("content-type", "")}

    def graphql_ep(req):
        body = req.json() or {}
        return 200, {"data": {"echo": body.get("variables", {})}}

    def redir_ep(_req):
        return 302, "", {"Location": f"{other_srv.url}/echo"}

    with Sys.serveJson({"/echo": lambda req: (200, {"auth": req.headers.get("authorization", "")})}, port=0) as other_srv:
        with Sys.serveJson(
            {
                "/health": {"ok": True},
                "GET /echo": get_echo,
                "GET /items": list_items,
                "GET /items/:id": get_item,
                "POST /items": create_item,
                "PUT /items/:id": update_item,
                "PATCH /items/:id": patch_item,
                "DELETE /items/:id": delete_item,
                "GET /flaky": flaky_ep,
                "GET /pages": pages_ep,
                "GET /sse": sse_ep,
                "GET /jsonl": jsonl_ep,
                "POST /upload": upload_ep,
                "POST /graphql": graphql_ep,
                "GET /redir": redir_ep,
            },
            port=0,
        ) as srv:
            client = createApiClient(srv.url).setBearerToken("tok-123").setVar("v", "42")
            assert client.healthCheck().healthy is True
            assert client.waitForReady("/health", timeout_ms=1000) is True
            assert client.resolveUrl("/echo?x={{v}}").endswith("/echo?x=42")
            assert "tok-123" in client.getJson("/echo")["headers"]["authorization"]

            # Cross-origin auth stripping on direct call AND redirect
            co = client.getJson(f"{other_srv.url}/echo")
            assert co["auth"] == ""
            redir_res = client.getJson("/redir")
            assert redir_res["auth"] == ""

            # Resource CRUD
            rc = client.resource("items")
            created = rc.create({"name": "Grace"})
            assert created["id"] == 2
            assert rc.get(2)["name"] == "Grace"
            assert rc.update(2, {"name": "Hopper"})["name"] == "Hopper"
            assert rc.patch(2, {"name": "Admiral"})["name"] == "Admiral"
            assert rc.remove(2) is True
            assert client.tryGet("/items/999").ok is False

            # throwOnError
            with pytest.raises(BackendApiError) as ei:
                client.scope(throw_on_error=True).get("/items/999")
            assert ei.value.statusCode == 404

            # Retries + Cache
            retried = client.scope(retries=2).getJson("/flaky")
            assert retried["ok"] is True and retried["attempt"] == 2
            client.enableCache(ttl_ms=5000)
            r1 = client.get("/health")
            r2 = client.get("/health")
            assert r1.cached is False and r2.cached is True

            # Upload & Download
            f_up = tmp_path / "sample.txt"
            f_up.write_text("upload-body", encoding="utf-8")
            up_res = client.upload("/upload", {"file": str(f_up)}, fields={"tag": "demo"})
            assert up_res.ok and "multipart/form-data" in up_res.data["ctype"]
            dl_dest = tmp_path / "health.json"
            client.download("/health", dl_dest)
            assert json.loads(dl_dest.read_text(encoding="utf-8")) == {"ok": True}

            # GraphQL, Pagination, Streaming, Probe, Batch, Benchmark
            gql = client.graphql("query($x:Int){echo(x:$x)}", variables={"x": 7})
            assert gql.ok and gql.data["echo"]["x"] == 7
            assert client.fetchAllPages("/pages") == [1, 2, 3, 4]
            evs = client.streamSse("/sse")
            assert len(evs) == 2 and evs[0].json() == {"n": 1}
            jl = client.streamJsonLines("/jsonl")
            assert jl == [{"a": 1}, {"a": 2}]
            probes = client.probeEndpoints(["/health", "/items/999"])
            assert probes[0].ok is True and probes[1].ok is False
            bat = client.batch([{"path": "/health"}, {"path": "/items"}], concurrency=2)
            assert len(bat) == 2 and all(b.ok for b in bat)
            bm = client.benchmark("/health", requests=6, concurrency=2)
            assert bm.successful == 6 and bm.rps > 0

            # cURL round-trip
            curl = client.toCurl("POST", "/items", body={"name": "Linus"}, redact_auth=True)
            assert "[REDACTED]" in curl
            parsed = client.fromCurl(curl)
            assert parsed.method == "POST" and parsed.body == {"name": "Linus"}

    assert buildQueryString({"a": 1, "b": ["x", "y"]}) == "?a=1&b=x&b=y"
    assert parseQueryString("https://x.test?a=1&__proto__=bad") == {"a": "1"}
    assert "42" in interpolateVars("val={{v}}", {"v": "42"})
    assert parseLinkNextHeader('<https://x.test?p=2>; rel="next"') == "https://x.test?p=2"


def test_in_memory_and_namespaced_redis() -> None:
    mem = InMemoryRedisClient()
    assert mem.set("k", "v", nx=True) == "OK"
    assert mem.set("k", "v2", nx=True) is None
    assert mem.getBuffer("k") == b"v"

    r = createRedisNamespace("app", {"inMemory": True})
    assert r.isMemoryFallback() is True
    assert r.setJson("cfg", {"a": 1}) == "OK"
    assert r.getJson("cfg") == {"a": 1}
    assert r.getOrSet("computed", lambda: {"v": 99}) == {"v": 99}
    assert r.incr("hits") == 1 and r.incrby("hits", 4) == 5 and r.decr("hits") == 4

    # Hashes, Lists, Sets, ZSets
    r.hset("user:1", {"name": "Ada", "score": "10"})
    assert r.hgetall("user:1") == {"name": "Ada", "score": "10"}
    assert r.hincrby("user:1", "score", 5) == 15
    r.rpush("q", "a", "b")
    r.lpush("q", "0")
    assert r.lrange("q", 0, -1) == ["0", "a", "b"]
    r.sadd("tags", "py", "cli")
    assert r.sismember("tags", "py") is True and r.scard("tags") == 2
    r.zadd("lb", {"ada": 100, "grace": 200})
    assert r.zrange("lb", 0, -1) == ["ada", "grace"]
    assert r.zrank("lb", "grace") == 1

    # Sub-namespace & locks & pub/sub
    sub = r.namespace("jobs")
    sub.set("state", "running")
    assert sub.get("state") == "running"
    tok = sub.acquireLock("job1", ttl_ms=5000)
    assert tok is not None and sub.acquireLock("job1") is None
    assert sub.releaseLock("job1", "wrong") is False
    assert sub.releaseLock("job1", tok) is True
    assert sub.withLock("job2", lambda: "done") == "done"

    got: list[tuple[str, str]] = []
    unsub = sub.subscribe("events", lambda ch, msg: got.append((ch, msg)))
    sub.publish("events", "started")
    unsub()
    sub.publish("events", "ignored")
    assert got == [("events", "started")]


def test_stdlib_and_collections() -> None:
    pw_hash = Stdlib.bcryptHash("MySecret!", iterations=20_000)
    assert pw_hash.startswith("$pbkdf2-sha256$")
    assert Stdlib.bcryptVerify("MySecret!", pw_hash) is True
    assert Stdlib.bcryptVerify("Wrong!", pw_hash) is False

    ct = Stdlib.aesEncrypt("hello vault", "passphrase-123")
    assert Stdlib.aesDecrypt(ct, "passphrase-123") == "hello vault"

    assert Stdlib.isUUID(Stdlib.uuid()) is True
    v7 = Stdlib.uuidV7()
    assert Stdlib.isUUID(v7) and v7.split("-")[2].startswith("7")
    assert Stdlib.base64Decode(Stdlib.base64Encode("abc")) == "abc"
    assert Stdlib.hexDecode(Stdlib.hexEncode("xyz")) == "xyz"
    assert Stdlib.rot13(Stdlib.rot13("hello")) == "hello"
    assert Stdlib.urlDecode(Stdlib.urlEncode("a b/c")) == "a b/c"

    assert Stdlib.slugify("Hello, SimpleCLI World!") == "hello-simplecli-world"
    assert Stdlib.camelCase("hello_world") == "helloWorld"
    assert Stdlib.snakeCase("helloWorld") == "hello_world"
    assert Stdlib.kebabCase("HelloWorld") == "hello-world"
    assert Stdlib.jaroWinklerSimilarity("martha", "marhta") > 0.9
    assert Stdlib.fuzzyMatch("scli", "SimpleCLI") is True

    parsed_toml = Stdlib.tomlParse('[app]\nname = "demo"\nport = 8080\n')
    assert parsed_toml["app"]["name"] == "demo" and parsed_toml["app"]["port"] == 8080

    assert Stdlib.isEmail("a@b.com") and Stdlib.isIPv4("127.0.0.1") and Stdlib.isIPv6("::1")
    assert Stdlib.isPort(8080) and not Stdlib.isPort(70000)
    assert Stdlib.isSemver("1.2.3-alpha.1") and Stdlib.isJson('{"ok":true}') and Stdlib.isHex("deadbeef")

    # Collections
    st = Stack[int]()
    st.push(1)
    st.push(2)
    assert st.pop() == 2 and st.peek() == 1
    q = Queue[str]()
    q.enqueue("a")
    q.enqueue("b")
    assert q.dequeue() == "a"
    s1, s2 = SetCollection([1, 2]), SetCollection([2, 3])
    assert sorted(s1.union(s2).toArray()) == [1, 2, 3]
    assert s1.intersect(s2).toArray() == [2]
    assert s1.difference(s2).toArray() == [1]
    rb = RingBuffer[int](2)
    rb.push(1)
    rb.push(2)
    rb.push(3)
    assert rb.isFull() and rb.toArray() == [2, 3]
    hp = MinHeap[int]()
    hp.push(5)
    hp.push(1)
    hp.push(3)
    assert [hp.pop(), hp.pop(), hp.pop()] == [1, 3, 5]
    pq = PriorityQueue[str]()
    pq.enqueue("low", 10)
    pq.enqueue("high", 1)
    assert pq.dequeue() == "high"
    lru = LRUCache[str, int](2)
    lru.set("a", 1)
    lru.set("b", 2)
    assert lru.get("a") == 1
    lru.set("c", 3)
    assert not lru.has("b") and lru.has("a") and lru.has("c")


def test_sys_exec_compression_semver_dns_and_static_server(tmp_path: Path) -> None:
    res = Sys.exec("echo hello")
    assert isinstance(res, ExecResult)
    assert res.output == "hello" and res.exitCode == 0 and res.durationMs >= 0
    out, code = res  # backward-compatible tuple unpacking
    assert out == "hello" and code == 0

    par = Sys.execParallel(["echo one", "echo two"], max_workers=2)
    assert [r.output for r in par] == ["one", "two"]

    assert Sys.gunzip(Sys.gzip("hello gzip")) == b"hello gzip"
    assert Sys.inflate(Sys.deflate("hello deflate")) == b"hello deflate"
    assert Sys.crc32("abc") == 0x352441C2
    assert Sys.adler32("abc") > 0
    assert len(Sys.fastHash("abc", seed=1)) == 32

    assert Sys.semverCompare("1.2.3", "1.2.4") == -1
    assert Sys.semverSatisfies("2.5.0", "^2.1.0") is True
    assert Sys.semverSatisfies("3.0.0", "^2.1.0") is False
    assert Sys.semverSatisfies("1.2.9", "~1.2.3") is True
    assert Sys.semverSatisfies("1.3.0", "~1.2.3") is False

    addrs = Sys.dnsLookup("localhost")
    assert any(a in ("127.0.0.1", "::1") for a in addrs)

    # Serve static with traversal protection
    pub = tmp_path / "pub"
    pub.mkdir()
    (pub / "index.html").write_text("<h1>ok</h1>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("nope", encoding="utf-8")
    with Sys.serveStatic(str(pub), port=0) as srv:
        cli = createApiClient(srv.url)
        assert cli.get("/index.html").text() == "<h1>ok</h1>"
        assert cli.get("/../secret.txt").statusCode in (403, 404)

    measured = Sys.measure(lambda: (time.sleep(0.005), 42)[1])
    assert measured.result == 42 and measured.durationMs >= 4.0
