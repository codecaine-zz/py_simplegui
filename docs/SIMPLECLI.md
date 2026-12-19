# SimpleCLI for Python (`simple_cli` / `py_simplegui.simplecli`)

Pure-Python port of `bun_rad_studio/src/simplecli/` built **100% on Python's built-in standard library** — zero `pip` packages, zero external Homebrew binaries, and zero Bun/Node runtime required.

## Imports

All three import styles expose the exact same API (supporting both `camelCase` and `snake_case`):

```python
import simple_cli                          # root convenience shim
import simplecli                           # root convenience shim
from py_simplegui import simplecli         # package import
from py_simplegui.simplecli import new_app, create_api_client, NamespacedRedis, Stdlib, Sys
```

## Quick Start

```python
from simple_cli import new_app

app = new_app("deploy-cli", "1.0.0").handle_errors()

def setup_deploy(sub):
    sub.add_flag_string("env", "e", "dev", "Target environment", ["dev", "staging", "prod"])
    sub.add_flag_bool("json", "j", False, "Emit JSON output")
    sub.action(lambda flags, args: sub.output({"env": flags["env"], "targets": args}, title="Deploy"))

app.command("deploy", "Deploy services", setup_deploy)

if __name__ == "__main__":
    raise SystemExit(0 if app.run() else 1)
```

Built-in flags & commands work automatically:
- `-h` / `--help`
- `-V` / `--version`
- `--completion bash|zsh|fish` or `completion <shell>`
- Typo suggestions (`"Did you mean ...?"`)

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

## Runnable Example

See also: [RAD Helper Stdlib & Bible (`rad` / `rad_stdlib`)](RAD_STDLIB_BIBLE.md) for all 59 zero-dependency RAD helper modules and the offline Python 3.15 Stdlib Bible index.

```bash
python3 examples/hello_simplecli.py --help
python3 examples/hello_simplecli.py demo --json
python3 examples/hello_simplecli.py check
```
