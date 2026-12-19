# SimpleCLI for Python (`simple_cli` / `py_simplegui.simplecli`)

**SimpleCLI** is a complete command-line app toolkit built **100% on Python's built-in standard library** — zero `pip` installs, zero Node/Bun runtime, and works out of the box on macOS, Linux, and Windows.

Both **`snake_case`** (`add_flag_string`) and **`camelCase`** (`addFlagString`) work everywhere.

---

## Imports

```python
import simple_cli                          # Shortest root import
import simplecli                           # Alias
from py_simplegui import simplecli         # Package import
from simple_cli import (
    new_app,
    Ansi,
    color_text,
    Logger,
    ConfigStore,
    Pipeline,
    Prompts,
    create_api_client,
    create_redis_namespace,
    Stdlib,
    Sys,
    rad,
)
```

---

## Level 1 (Beginner): Your First CLI App, Colors & Tables

### 1. Build a CLI with flags and subcommands

Every `new_app(...)` automatically gives you `-h`/`--help`, `-V`/`--version`, typo suggestions (`"Did you mean ...?"`), and shell completions (`--completion bash|zsh|fish`).

```python
from simple_cli import new_app

app = new_app("greet-cli", "1.0.0").handle_errors()

def setup_hello(sub):
    sub.add_flag_string("name", "n", "World", "Who to greet")
    sub.add_flag_bool("shout", "s", False, "Use UPPERCASE")
    def run_hello(flags, args):
        msg = f"Hello, {flags['name']}!"
        print(msg.upper() if flags["shout"] else msg)
    sub.action(run_hello)

app.command("hello", "Say hello", setup_hello)

# Test it directly in Python by passing argv (or call app.run() for sys.argv)
app.run(["hello", "--name", "Ada", "--shout"])  # -> HELLO, ADA!
```

### 2. Colors, Tables, Boxes & Progress Bars

```python
from simple_cli import new_app, Ansi, color_text

# Colored terminal text (respects NO_COLOR automatically)
print(color_text("Build succeeded!", Ansi.GREEN + Ansi.BOLD))

# Render clean tables and trees
cli = new_app("ui-demo", "1.0.0")
cli.table(
    ["Service", "Status", "Latency"],
    [["API", "OK", "12ms"], ["DB", "OK", "4ms"]],
)
```

---

## Level 2 (Intermediate): Logging, Persistent Config, Pipelines & Stdlib

### 3. Multi-Level Logger (`Logger`)

```python
from simple_cli import Logger, LogLevel

log = Logger(level=LogLevel.DEBUG)
log.info("Starting worker...")
log.success("Connected to database")
log.warn("Cache hit rate is low")
```

### 4. Persistent JSON Config (`ConfigStore`)

Save and read nested settings with dot-paths (`"user.theme"`). Writes are atomic and automatically use private file permissions (`0o600`).

```python
import tempfile
from simple_cli import ConfigStore

with tempfile.TemporaryDirectory() as tmp:
    cfg = ConfigStore("demo_app", custom_path=f"{tmp}/config.json")
    cfg.set("user.name", "Ada")
    cfg.set("user.theme", "nord")
    cfg.save()

    reloaded = ConfigStore("demo_app", custom_path=f"{tmp}/config.json")
    print(reloaded.get("user.name"), reloaded.get("user.theme"))  # -> Ada nord
```

### 5. Step-by-Step Task Runner (`Pipeline`)

Run a sequence of build/deploy steps with automatic timing and pass/fail summary:

```python
from simple_cli import Pipeline

pipe = Pipeline("Release Pipeline")
pipe.step("Lint code", lambda: "clean")
pipe.step("Run unit tests", lambda: "180 passed")
pipe.step("Package artifact", lambda: "dist/app.pyz")
result = pipe.run()
print("All steps passed:", result)
```

### 6. Built-In `Stdlib` & `Sys` Helpers

```python
from simple_cli import Stdlib, Sys

# Hashing, UUIDs, formatting & validation
print("UUID v7:", Stdlib.uuid_v7())
print("SHA-256:", Stdlib.sha256("hello")[:12])
print("Bytes:  ", Stdlib.format_bytes(1536))  # -> 1.50 KB

# Run commands safely (unpacks as (output, exit_code) OR inspect .exitCode / .durationMs)
out, code = Sys.exec("python3 --version")
print(f"exit={code}, out={out.strip()}")
```

---

## Level 3 (Pro): REST API Client, Namespaced Redis & Single-File Zipapp

### 7. Resilient REST API Client (`BackendClient`)

Includes automatic retries, TTL caching, rate limiting, cURL export, GraphQL, pagination, and SSE streaming — with zero external libraries:

```python
from simple_cli import create_api_client

api = create_api_client(
    "https://api.example.com/v1",
    headers={"Accept": "application/json"},
    retries=2,
)

# Preview any request as a copy-pasteable curl command (no network call needed!)
print(api.toCurl("GET", "/users", query={"role": "admin"}))
```

### 8. Namespaced Key-Value Cache & Locks (`NamespacedRedis`)

Works with a real Redis server over TCP (RESP2) **or** automatically falls back to a thread-safe in-memory Redis client for zero-setup local dev and tests:

```python
from simple_cli import create_redis_namespace

cache = create_redis_namespace("myapp", in_memory=True)
cache.setJson("user:1", {"name": "Ada", "role": "admin"}, 60)
print(cache.getJson("user:1"))  # -> {'name': 'Ada', 'role': 'admin'}

# Compute-once helper
val = cache.getOrSet("stats:daily", lambda: {"visits": 42}, 300)
print(val)  # -> {'visits': 42}
```

### 9. Interactive Prompts (`Prompts`)

Supports `prompt`, `prompt_password`, `prompt_email`, `prompt_url`, `prompt_number`, `confirm`, `select`, `multi_select`, `fuzzy_select`, `prompt_path`, `form`, and `file_picker` — with safe non-TTY defaults so scripts never hang in CI:

```python
from simple_cli import Prompts

# Safe even in non-interactive environments (returns default when stdin is not a TTY)
# name = Prompts.prompt("Your name:", default="Ada")
# ok = Prompts.confirm("Deploy to staging?", default=True)
print("Available prompt helpers:", [m for m in dir(Prompts) if not m.startswith("_")][:8])
```

---

## Modules Included (100% Stdlib)

| Module | Exports | Capabilities |
| :--- | :--- | :--- |
| `core.py` | `SimpleCLI` | Typed flags (`string`, `int`, `float`, `bool`, `array`), subcommands, `run()`, `handle_errors()`, tables/charts/trees/diffs/markdown/spinners, shell completions, Markdown docs, man pages, `compile_binary` (`zipapp`) |
| `ansi.py` | `Ansi`, `colors`, `color_text` | Styles, 16-color, bright, background, 24-bit `rgb`/`hex`/`hsl`, 256-color, cursor/screen controls, `NO_COLOR` support |
| `logger.py` | `Logger` | Multi-level (`TRACE`..`SILENT`) ANSI console + file append logger |
| `config.py` | `ConfigStore` | Persistent dot-path JSON config (`0o700` dir, `0o600` atomic writes, unsafe-key guard) |
| `prompts.py` | `Prompts` | `prompt`, `prompt_password`, `prompt_email`, `prompt_url`, `prompt_number`, `confirm`, `select`, `multi_select`, `fuzzy_select`, `prompt_path`, `form`, `file_picker` (safe non-TTY fallbacks) |
| `pipeline.py` | `Pipeline` | Sequential step runner with timing, async support, and pass/fail summary |
| `client.py` | `BackendClient` (`ApiClient`), `ResourceClient`, `BackendApiError` | REST CRUD, retries, TTL cache, rate limiter, interceptors, cross-origin auth header stripping (including redirects), multipart `upload`, atomic `download`, GraphQL, `paginate`/`fetch_all_pages`, SSE/lines/JSON-lines streaming, `health_check`, `probe_endpoints`, `batch`, `benchmark`, `to_curl`/`from_curl` |
| `redis_client.py` | `NamespacedRedis`, `InMemoryRedisClient`, `create_redis_namespace` | RESP2 TCP + thread-safe in-memory fallback: strings, JSON cache (`get_or_set`), TTLs, hashes, lists, sets, sorted sets, locks (`with_lock`), pub/sub, sub-namespaces |
| `stdlib.py` | `Stdlib`, `Stack`, `Queue`, `SetCollection`, `RingBuffer`, `MinHeap`, `PriorityQueue`, `LRUCache` | SHA/MD5/HMAC, pure-stdlib PBKDF2-SHA256 `bcrypt_hash`/`bcrypt_verify`, AES-256-GCM, `uuid`/`uuid_v7`, base64/hex/rot13/url encodings, stats, Levenshtein/Jaro-Winkler/fuzzy match, case converters, CSV & TOML parsing, validators, generic collections |
| `sys_utils.py` | `Sys`, `SimpleServerRequest` | `ExecResult` (supports both `out, code = Sys.exec(...)` unpacking and `.exitCode`/`.durationMs`), `exec_bg`, `exec_retry`, `exec_parallel`, `has_binary`, memory/OS/disk/network telemetry, `gzip`/`gunzip`/`deflate`/`inflate`, `crc32`/`adler32`/`fast_hash`, `semver_compare`/`semver_satisfies`, `dns_lookup`, `serve`, `serve_static`, `serve_json` |
| `types.py` | Dataclasses & Enums | `LogLevel`, `AlertKind`, `TaskStatus`, `FormField`, `FormFieldKind`, `PathMode`, `FilePickerOptions`, `TreeNode`, `ExecResult`, `DiskStats`, `FileMetadata`, `BackendResponse`, `SafeApiResult`, `GraphQLResult`, `SseEvent`, `HealthCheckResult`, `EndpointProbeResult`, `BenchmarkStats`, `SimpleURL`, `ParsedCurlClientRequest` |

---

## Runnable Example

See also: [RAD Helper Stdlib & Bible (`rad` / `rad_stdlib`)](RAD_STDLIB_BIBLE.md) for all 59 zero-dependency RAD helper modules and the offline Python 3.15 Stdlib Bible index.

```bash
python3 examples/hello_simplecli.py --help
python3 examples/hello_simplecli.py demo --json
python3 examples/hello_simplecli.py check
```
