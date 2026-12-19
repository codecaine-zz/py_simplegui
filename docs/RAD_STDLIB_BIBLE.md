# Python RAD Helper Standard Library — Complete Beginner's Guide & Reference

Welcome! This guide is written so that **even if you are brand new to Python**, you can immediately use every single tool in the RAD Helper Standard Library (`rad`).

## What is `rad`?

`rad` is a **built-in toolbox of 59 ready-made helper modules** (over 550 functions and classes) for everyday programming tasks — reading and saving files, working with SQLite databases, formatting text, validating emails, doing exact money math, drawing terminal charts, running web servers, hashing passwords, and more.

- **Zero installs required** — it uses **only** Python's built-in standard library (no `pip install` needed).
- **Works offline** — includes a searchable **Python 3.15 Standard Library Bible** (`rad.bible`) covering **237 standard library modules across 31 categories**.
- **Two naming styles work everywhere** — prefer Python's `snake_case` (`save_json`) or JavaScript's `camelCase` (`saveJson`)? **Both work automatically** on every module!

---

## 30-Second Quick Start

### 1. How to import it

If you are inside this repository, the easiest way is just:

```python
import rad
```

All of these work the exact same way:

```python
import rad                                     # Shortest and easiest!
import rad_stdlib                              # Alias for the same toolbox
from py_simplegui import rad                   # From inside a PySimpleGUI app
from simple_cli import rad                     # From inside a SimpleCLI script
from py_simplegui.rad import fileutils, bible  # Import specific modules directly
```

### 2. How to call a helper

Every tool lives inside a module on `rad`, written as `rad.<module>.<function>(...)`:

```python
import rad

# Save a Python dictionary to a JSON file
rad.fileutils.save_json("settings.json", {"theme": "dark", "volume": 80})

# Read it back
cfg = rad.fileutils.load_json("settings.json")
print(cfg["theme"])  # -> dark

# Both snake_case and camelCase work!
rad.fileutils.saveJson("settings.json", {"theme": "light"})
```

### 3. How to find what you need (you don't have to memorize anything!)

```python
import rad

# List all 59 modules
print(rad.rad.modules())

# Search across all modules & helpers by keyword
for hit in rad.rad.search("password"):
    print(hit["name"], "->", hit["matches"])

# See every helper inside a specific module
print(rad.strutils.list_helpers())

# Search the offline Python 3.15 Standard Library Bible
print(rad.bible.search("sqlite"))
```

You can also search from your terminal without writing Python:

```bash
python3 cli_apps/rad_cli.py --bible sqlite
python3 examples/hello_rad_stdlib.py
```

---

## "I Want To..." — Beginner Recipe Finder

Not sure which module to use? Find your goal below:

| I want to... | Use this module | Example one-liner |
|---|---|---|
| Save or load JSON, CSV, JSONL, or text files | [`fileutils`](#11-fileutils--files-json-csv--jsonl) | `rad.fileutils.save_json("data.json", {"a": 1})` |
| Compare two files/folders or use a temporary folder | [`fsutils`](#12-fsutils--file-comparison-permissions--temp-workspaces) | `rad.fsutils.compare_files("a.txt", "b.txt")` |
| Store data in a real SQLite database (no SQL required!) | [`sqliteutils`](#13-sqliteutils--sqlite-databases-kv-docs--full-text-search) | `conn = rad.sqliteutils.open_db("app.db")` |
| Save Python objects to disk like a dictionary | [`persistutils`](#14-persistutils--shelve-persistent-dict--marshal) | `store = rad.persistutils.ShelfStore("my.db")` |
| Read or write `.toml` config files | [`tomlutils`](#15-tomlutils--toml-config-files) | `cfg = rad.tomlutils.load_toml("pyproject.toml")` |
| Read `.ini` files, `.plist` files, emails, or MIME types | [`formatutils`](#16-formatutils--ini-plist-email--mime-types) | `rad.formatutils.guess_mime("photo.png")` |
| Create or extract `.zip` files safely | [`archiveutils`](#17-archiveutils--safe-zip-archives) | `rad.archiveutils.zip_dir("src", "backup.zip")` |
| Compress/decompress text or files (gzip, zstd, lzma, bz2) | [`compressutils`](#18-compressutils--gzip-deflate-bz2-lzma--zstd) | `blob = rad.compressutils.gzip_compress_string("hi")` |
| Pack or unpack `.tar` / `.tar.gz` archives | [`tarutils`](#19-tarutils--tar--targz-archives) | `rad.tarutils.create_tar_file("src", "out.tar.gz", gzip_compress=True)` |
| Save app settings with undo/rollback | [`stateutils`](#110-stateutils--app-state-store--xdg-folders) | `st = rad.stateutils.AppStateStore("state.json")` |
| Cache slow results in memory (LRU or expiring TTL) | [`cacheutils`](#111-cacheutils--lru--ttl-in-memory-caches) | `c = rad.cacheutils.TTLCache(default_ttl_ms=5000)` |
| Split, group, sort, deduplicate, or search lists | [`arrutils`](#21-arrutils--sliceutils--list--sequence-helpers) | `rad.arrutils.chunk([1, 2, 3, 4, 5], 2)` |
| Read/write nested dicts with dot paths (`"user.name"`) | [`objutils`](#22-objutils--nested-dictionary-helpers) | `rad.objutils.get(data, "user.profile.email")` |
| Use a Stack, Queue, Heap, Trie, or Ring Buffer | [`structutils`](#23-structutils--classic-data-structures) | `s = rad.structutils.SimpleStack([1, 2])` |
| Pack binary bytes, hex, CRC32, or keep a sorted list | [`binaryutils`](#24-binaryutils--binary-packing-hex--sorted-lists) | `rad.binaryutils.hexlify(b"hello")` |
| Work with binary bits and permission flags | [`bitutils`](#25-bitutils--bits--permission-flags) | `flags = rad.bitutils.define_flags(["READ", "WRITE"])` |
| Find shortest paths or sort task dependencies | [`graphutils`](#26-graphutils--graphs-shortest-paths--topological-sort) | `g = rad.graphutils.new_graph()` |
| Clamp numbers, interpolate, geometry, or check primes | [`mathutils`](#27-mathutils--math-geometry--random-numbers) | `rad.mathutils.clamp(150, 0, 100)` |
| Do exact money math without `$0.01` rounding bugs | [`decimalutils`](#28-decimalutils--exact-money-math--fractions) | `rad.decimalutils.split_amount("100.00", 3)` |
| Compute mean, median, percentiles, or trend lines | [`statutils`](#29-statutils--statistics-outliers--regression) | `rad.statutils.summarize([10, 20, 30, 40])` |
| Convert text case, slugify, mask emails, fuzzy search | [`strutils`](#31-strutils--string-formatting-masking--fuzzy-search) | `rad.strutils.slugify("Hello World!")` |
| Strip accents, find close spelling matches, split shell args | [`textutils`](#32-textutils--unicode-accents--fuzzy-matching) | `rad.textutils.strip_accents("café")` |
| Match patterns with regular expressions safely | [`regexutils`](#33-regexutils--regular-expressions-made-easy) | `rad.regexutils.matches_pattern("a@b.com", "email")` |
| Fill `{{name}}` templates or render Markdown in terminal | [`templateutils`](#34-templateutils--string-templates--terminal-markdown) | `rad.templateutils.render_template("Hi {{name | upper}}", {"name": "ada"})` |
| Convert colors, check WCAG contrast, color terminal text | [`colorutils`](#35-colorutils--colors-contrast--terminal-truecolor) | `rad.colorutils.is_accessible("#ffffff", "#1e3a8a")` |
| Escape HTML, strip tags, or extract links safely | [`htmlutils`](#36-htmlutils--html-cleaning--extraction) | `rad.htmlutils.strip_tags("<b>Hello</b>")` |
| Parse or build XML safely | [`xmlutils`](#37-xmlutils--safe-xml-parsing--conversion) | `rad.xmlutils.xml_to_dict("<user><name>Ada</name></user>")` |
| Compare two texts and show line/word differences | [`diffutils`](#38-diffutils--comparing-text--colored-diffs) | `rad.diffutils.diff_stats("a\nb", "a\nc")` |
| Check OS info, copy/paste clipboard, run commands safely | [`sysutils`](#41-sysutils--system-info--clipboard) | `rad.sysutils.get_system_info()` |
| Draw progress bars, sparklines, bar charts, or trees in CLI | [`cliutils`](#42-cliutils--terminal-progress-bars-charts--trees) | `rad.cliutils.format_progress_bar(75, 100)` |
| Read `.env` files and typed environment variables | [`envutils`](#43-envutils--environment-variables--env-files) | `port = rad.envutils.get_int("PORT", 8080)` |
| Run shell commands safely without shell injection | [`shellutils`](#44-shellutils--safe-subprocess-commands) | `rad.shellutils.exec_cmd(["python3", "--version"])` |
| Find files matching wildcard patterns like `*.py` | [`globutils`](#45-globutils--wildcard-file-matching) | `rad.globutils.find_files(".", "*.py")` |
| Write structured logs (`INFO`, `WARN`, `ERROR`, JSON) | [`logutils`](#46-logutils--structured-logging) | `log = rad.logutils.new_logger("app")` |
| Explain or compute next runs for cron schedules | [`cronutils`](#47-cronutils--cron-schedules) | `rad.cronutils.cron_to_human("0 9 * * 1")` |
| Compare or bump version numbers like `1.2.3` | [`semverutils`](#48-semverutils--semantic-versions) | `rad.semverutils.bump_version("1.2.3", "minor")` |
| Inspect Python source code imports or syntax | [`transpileutils`](#49-transpileutils--python-code-analysis) | `rad.transpileutils.scan_imports("import os, json")` |
| Benchmark code speed or measure memory usage | [`debugutils`](#410-debugutils--benchmarking--memory-profiling) | `rad.debugutils.benchmark_snippet("sum(range(100))")` |
| Use Python 3.14/3.15 features (`frozendict`, `sentinel`) on older Python | [`py315utils`](#411-py315utils--python-314315-features-everywhere) | `cfg = rad.py315utils.frozendict(a=1, b=2)` |
| Generate or inspect `.wav` audio files | [`audioutils`](#412-audioutils--wav-audio-generation--inspection) | `rad.audioutils.write_wav_tone("beep.wav", 440, 0.5)` |
| Check installed package versions or build `.pyz` zipapps | [`pkgutils`](#413-pkgutils--packages-venvs--zipapps) | `rad.pkgutils.installed_package_version("pytest")` |
| Check internet connection, local IP, DNS, or TCP port | [`netutils`](#51-netutils--local-ip-dns--tcp-ping) | `rad.netutils.tcp_ping("example.com", 443)` |
| Check IP subnets (CIDR), cookies, `robots.txt`, TLS certs | [`iputils`](#52-iputils--ip-cidr-cookies-robots--tls) | `rad.iputils.cidr_contains("10.0.0.0/8", "10.1.2.3")` |
| Call REST APIs (`GET`/`POST`/`PUT`/`DELETE` JSON) | [`httputils`](#53-httputils--http-json-requests) | `rad.httputils.get_json("https://httpbin.org/get")` |
| Spin up a tiny local HTTP or static file server | [`serverutils`](#54-serverutils--micro-http--static-file-server) | `srv = rad.serverutils.serve_http({"/": lambda req: {"ok": True}})` |
| Parse URLs or hide passwords in URLs | [`urlutils`](#55-urlutils--url-parsing--redaction) | `rad.urlutils.redact_credentials("https://u:pw@host/")` |
| Hash passwords, SHA-256, Base64, UUIDs, or secret tokens | [`cryptoutils`](#56-cryptoutils--hashing-passwords-base64--uuids) | `rad.cryptoutils.random_token(32)` |
| Create and verify JWT login tokens (HS256) | [`jwtutils`](#57-jwtutils--jwt-tokens) | `tok = rad.jwtutils.sign_jwt({"uid": 1}, "secret")` |
| Fast checksums (`crc32`, `fnv1a`) & Bloom filters | [`hashutils`](#58-hashutils--fast-hashes--bloom-filters) | `rad.hashutils.crc32("hello")` |
| Run tasks in parallel across threads or with timeouts | [`asyncutils`](#59-asyncutils--parallel-tasks--timeouts) | `rad.asyncutils.parallel_map([1, 2, 3], lambda x: x * 2)` |
| Retry flaky calls, rate limit, or circuit break | [`flowutils`](#510-flowutils--retry-rate-limiting--circuit-breaker) | `rad.flowutils.retry(fetch_data, retries=3)` |
| Chain functions (`pipe`), run `once`, or `memoize` | [`fnutils`](#511-fnutils--functional-helpers) | `rad.fnutils.pipe(5, lambda x: x + 1, lambda x: x * 2)` |
| Build a publish/subscribe event bus | [`eventutils`](#512-eventutils--event-emitter-pubsub) | `bus = rad.eventutils.new_emitter()` |
| Check if a string is a valid email, URL, IP, UUID, or JSON | [`validutils`](#513-validutils--input-validation) | `rad.validutils.is_email("ada@example.com")` |
| Generate fake users, emails, phones, and lorem ipsum | [`mockutils`](#514-mockutils--fake-test-data) | `rad.mockutils.mock_users(3)` |
| Format `"5 minutes ago"`, parse ISO dates, or time code | [`timeutils`](#515-timeutils--relative-time-iso-dates--stopwatch) | `sw = rad.timeutils.create_stopwatch()` |
| Convert timezones, count business days, print calendars | [`datetimeutils`](#516-datetimeutils--timezones-business-days--calendars) | `rad.datetimeutils.business_days_between("2026-01-01", "2026-01-10")` |
| Look up any of the 237 Python 3.15 standard library modules | [`bible`](#chapter-6-offline-python-315-standard-library-bible-radbible) | `rad.bible.search("compression")` |

---

## Chapter 1: Files, Databases, Configs, Archives & Caching

### 1.1 `fileutils` — Files, JSON, CSV & JSONL

**When to use this:** Whenever you need to read, write, copy, move, hash, or search files on disk. Writes are **atomic** (they write to a temp file and swap it in, so a crash won't leave you with a half-written file).

```python
import rad

# Write and read text
rad.fileutils.write_text("hello.txt", "Hello, world!")
print(rad.fileutils.read_text("hello.txt"))  # -> Hello, world!

# Save and load JSON (returns default if file doesn't exist)
rad.fileutils.save_json("user.json", {"name": "Ada", "score": 99})
user = rad.fileutils.load_json("user.json", default={})

# Save and load CSV as a list of dictionaries
rows = [{"name": "Ada", "role": "Admin"}, {"name": "Bob", "role": "User"}]
rad.fileutils.write_csv_objects("team.csv", rows)
print(rad.fileutils.read_csv_objects("team.csv"))

# Human-readable file sizes
print(rad.fileutils.format_bytes(1536))  # -> 1.50 KB
print(rad.fileutils.parse_bytes("10 MB"))  # -> 10485760

# Clean temporary directory that deletes itself automatically
with rad.fileutils.with_temp_dir() as tmp:
    rad.fileutils.write_text(f"{tmp}/note.txt", "temporary!")
```

**All helpers:** `append_jsonl`, `append_line`, `append_lines`, `copy_dir`, `copy_file`, `csv_to_objects`, `dir_size`, `ensure_dir`, `file_info`, `file_size_human`, `format_bytes`, `format_csv_string`, `hash_file`, `is_dir`, `is_file`, `load_json`, `make_temp_dir`, `move_file`, `objects_to_csv`, `parse_bytes`, `parse_csv_string`, `path_exists`, `read_csv`, `read_csv_objects`, `read_jsonl`, `read_lines`, `read_text`, `remove_path`, `save_json`, `touch`, `walk_files`, `with_temp_dir`, `write_csv`, `write_csv_objects`, `write_file_atomic`, `write_jsonl`, `write_lines`, `write_text`.

---

### 1.2 `fsutils` — File Comparison, Permissions & Temp Workspaces

**When to use this:** Comparing two files or folders, reading a single line number from a file without loading the whole file, checking Unix permission strings like `"-rw-r--r--"`, or creating a temporary workspace folder.

```python
import rad

with rad.fsutils.TemporaryWorkspace() as ws:
    p1 = f"{ws}/a.txt"
    p2 = f"{ws}/b.txt"
    rad.fileutils.write_text(p1, "line 1\nline 2\nline 3\n")
    rad.fileutils.write_text(p2, "line 1\nline 2\nline 3\n")

    print(rad.fsutils.compare_files(p1, p2))       # -> True
    print(rad.fsutils.read_nth_line(p1, 2))        # -> line 2
    print(rad.fsutils.file_permissions_str(p1))    # -> -rw-r--r--
    print(rad.fsutils.fnmatch_filter(["a.py", "b.txt"], "*.py"))  # -> ['a.py']
```

**All helpers:** `TemporaryWorkspace`, `compare_dirs`, `compare_files`, `file_permissions_str`, `fnmatch_filter`, `read_nth_line`.

---

### 1.3 `sqliteutils` — SQLite Databases (KV, Docs & Full-Text Search)

**When to use this:** Storing structured data reliably in a single `.db` file (or `:memory:` for tests). You can use it as a simple **key-value store**, a **JSON document store**, a **full-text search engine (FTS5)**, or with standard SQL tables.

```python
import rad

conn = rad.sqliteutils.open_db(":memory:")  # Or pass "myapp.db" to save to disk

# 1. Key-Value Store (zero SQL!)
rad.sqliteutils.create_kv_table(conn)
rad.sqliteutils.set_kv(conn, "visits", 0)
rad.sqliteutils.increment_kv(conn, "visits", 1)
print(rad.sqliteutils.get_kv(conn, "visits"))  # -> 1

# 2. JSON Document Store (like MongoDB, built into Python!)
rad.sqliteutils.create_json_store(conn, "users")
rad.sqliteutils.save_doc(conn, "u1", {"name": "Ada", "active": True}, table="users")
print(rad.sqliteutils.load_doc(conn, "u1", table="users"))

# 3. Full-Text Search (FTS5)
rad.sqliteutils.create_fts_table(conn, "notes", ["title", "body"])
rad.sqliteutils.index_fts(conn, "notes", {"title": "Python Tips", "body": "SQLite is built in!"})
print(rad.sqliteutils.search_fts(conn, "notes", "SQLite"))

# 4. Standard tables + transactions
with rad.sqliteutils.transaction(conn):
    rad.sqliteutils.exec_sql(conn, "CREATE TABLE items (id INTEGER PRIMARY KEY, name TEXT)")
    rad.sqliteutils.insert_row(conn, "items", {"name": "Widget"})
print(rad.sqliteutils.select_rows(conn, "items"))

rad.sqliteutils.close_db(conn)
```

**All helpers:** `backup_db`, `close_db`, `count_rows`, `create_fts_table`, `create_json_store`, `create_kv_table`, `db_size_bytes`, `delete_doc`, `delete_kv`, `delete_rows`, `exec_sql`, `find_docs`, `get_kv`, `get_kv_or`, `get_schema_version`, `has_kv`, `increment_kv`, `index_fts`, `insert_many`, `insert_row`, `list_docs`, `list_kv`, `list_tables`, `load_doc`, `open_db`, `query_all`, `query_one`, `query_value`, `quote_ident`, `run_migrations`, `save_doc`, `search_fts`, `select_one`, `select_rows`, `set_kv`, `table_columns`, `table_exists`, `transaction`, `update_rows`, `upsert_row`, `vacuum_db`.

---

### 1.4 `persistutils` — Shelve Persistent Dict & Marshal

**When to use this:** When you want a persistent key-value file on disk backed by Python's `shelve`/`dbm`, or fast internal binary serialization with `marshal`.

```python
import rad

with rad.fsutils.TemporaryWorkspace() as ws:
    with rad.persistutils.ShelfStore(f"{ws}/prefs") as store:
        store.set("theme", "midnight")
        store.set("recent", ["a.py", "b.py"])
        print(store.get("theme"))  # -> midnight
        print(store.keys())        # -> ['recent', 'theme']

raw = rad.persistutils.marshal_dumps({"x": [1, 2, 3]})
print(rad.persistutils.marshal_loads(raw))  # -> {'x': [1, 2, 3]}
```

**All helpers:** `ShelfStore` (`open`, `close`, `get`, `set`, `delete`, `keys`), `marshal_dumps`, `marshal_loads`.

---

### 1.5 `tomlutils` — TOML Config Files

**When to use this:** Reading, modifying, merging, and saving `.toml` configuration files (like `pyproject.toml`) using Python's built-in `tomllib`.

```python
import rad

cfg = rad.tomlutils.parse_toml("""
[server]
host = "127.0.0.1"
port = 8080
debug = true
""")

print(rad.tomlutils.get_string(cfg, "server.host"))  # -> 127.0.0.1
print(rad.tomlutils.get_int(cfg, "server.port"))     # -> 8080
print(rad.tomlutils.get_bool(cfg, "server.debug"))   # -> True

# Update nested values and convert back to TOML text
rad.tomlutils.set_toml_path(cfg, "server.port", 9000)
print(rad.tomlutils.stringify_toml(cfg))
```

**All helpers:** `get_array`, `get_bool`, `get_int`, `get_number`, `get_string`, `get_table`, `get_toml_path`, `has_toml_key`, `load_toml`, `load_toml_layers`, `merge_toml`, `parse_toml`, `save_toml`, `set_toml_path`, `stringify_toml`, `try_parse_toml`.

---

### 1.6 `formatutils` — INI, Plist, Email & MIME Types

**When to use this:** Working with `.ini` config files, macOS `.plist` files, building/parsing MIME emails, or guessing file content types (like `image/png`).

```python
import rad

# INI files
ini_text = rad.formatutils.dict_to_ini({"app": {"name": "Demo", "port": "8080"}})
print(rad.formatutils.ini_to_dict(ini_text))

# MIME types
print(rad.formatutils.guess_mime("report.pdf"))         # -> application/pdf
print(rad.formatutils.guess_extension("image/png"))     # -> .png

# Build and parse an email
raw_email = rad.formatutils.build_email(
    subject="Hello!",
    sender="bot@example.com",
    to="ada@example.com",
    body="Plain text body",
    html_body="<b>HTML body</b>",
)
parsed = rad.formatutils.parse_email(raw_email)
print(parsed["subject"])  # -> Hello!
```

**All helpers:** `build_email`, `dict_to_ini`, `guess_extension`, `guess_mime`, `ini_to_dict`, `parse_email`, `plist_dumps`, `plist_loads`, `read_ini`, `read_plist`, `write_ini`, `write_plist`.

---

### 1.7 `archiveutils` — Safe ZIP Archives

**When to use this:** Creating, inspecting, or extracting `.zip` files in memory or on disk. Built-in protection blocks "zip-slip" path traversal attacks (`../../etc/passwd`) and zip bombs (size limits).

```python
import rad

# Create a ZIP in memory
zip_bytes = rad.archiveutils.zip_files({
    "readme.txt": "Hello from inside a ZIP!",
    "data/info.json": '{"ok": true}',
})

# Inspect and read entries
print(rad.archiveutils.list_zip_entries(zip_bytes))        # -> ['readme.txt', 'data/info.json']
print(rad.archiveutils.read_zip_text(zip_bytes, "readme.txt"))
```

**All helpers:** `MAX_ZIP_ENTRY_BYTES`, `MAX_ZIP_TOTAL_BYTES`, `list_zip_details`, `list_zip_entries`, `read_zip_entry`, `read_zip_text`, `safe_join`, `unzip_to_dir`, `unzip_to_memory`, `zip_dir`, `zip_file`, `zip_files`.

---

### 1.8 `compressutils` — Gzip, Deflate, BZ2, LZMA & Zstd

**When to use this:** Shrinking strings, bytes, or files so they take less disk space or bandwidth. Automatically detects the format on decompression and guards against decompression bombs.

```python
import rad

text = "Python RAD! " * 100
compressed = rad.compressutils.gzip_compress_string(text)
print("Ratio:", round(rad.compressutils.compression_ratio(text.encode(), compressed), 2))
print("Detected:", rad.compressutils.detect_compression(compressed))  # -> gzip
print("Restored:", rad.compressutils.gzip_decompress_string(compressed)[:11])  # -> Python RAD!
```

**All helpers:** `DEFAULT_MAX_DECOMPRESSED_BYTES`, `bz2_compress`, `bz2_decompress`, `compress`, `compress_file`, `compression_ratio`, `decompress`, `decompress_file`, `deflate_compress`, `deflate_decompress`, `detect_compression`, `gzip_compress`, `gzip_compress_string`, `gzip_decompress`, `gzip_decompress_string`, `has_zstd`, `lzma_compress`, `lzma_decompress`, `zstd_compress`, `zstd_decompress`.

---

### 1.9 `tarutils` — TAR & TAR.GZ Archives

**When to use this:** Creating or extracting `.tar` and `.tar.gz` archives safely (blocks path traversal and enforces total extracted byte limits).

```python
import rad

blob = rad.tarutils.pack_tar_gz({"hello.txt": b"Hi from tar.gz!"})
print(rad.tarutils.list_tar_entries(blob))       # -> ['hello.txt']
files = rad.tarutils.unpack_tar_gz(blob)
print(files["hello.txt"].decode())               # -> Hi from tar.gz!
```

**All helpers:** `MAX_TAR_TOTAL_BYTES`, `create_tar_file`, `extract_tar_file`, `list_tar_entries`, `pack_tar_bytes`, `pack_tar_gz`, `unpack_tar_bytes`, `unpack_tar_gz`.

---

### 1.10 `stateutils` — App State Store & XDG Folders

**When to use this:** Saving your app's settings/state to a JSON file with **snapshots and rollback** (undo), plus finding the standard OS folders for config, data, and cache.

```python
import rad

with rad.fsutils.TemporaryWorkspace() as ws:
    store = rad.stateutils.AppStateStore(f"{ws}/state.json", initial={"count": 0})
    store.set("count", 1)
    store.snapshot()               # Save a checkpoint
    store.set("count", 999)
    store.rollback()               # Undo back to checkpoint!
    print(store.get("count"))      # -> 1

print(rad.stateutils.resolve_config_dir("my_app"))
```

**All helpers:** `AppStateStore` (`all`, `get`, `set`, `update`, `save`, `snapshot`, `rollback`), `KeyValueState`, `resolve_cache_dir`, `resolve_config_dir`, `resolve_data_dir`.

---

### 1.11 `cacheutils` — LRU & TTL In-Memory Caches

**When to use this:** Speeding up your program by remembering expensive results in RAM.
- **`LRUCache`**: Keeps the N most recently used items; drops the oldest when full.
- **`TTLCache`**: Automatically expires items after a set number of milliseconds.

```python
import rad

# Keep up to 100 items
lru = rad.cacheutils.LRUCache(capacity=100)
lru.set("user:1", {"name": "Ada"})
print(lru.get("user:1"))  # -> {'name': 'Ada'}

# Expire items after 5 seconds (5000 ms)
ttl = rad.cacheutils.TTLCache(default_ttl_ms=5000)
val = ttl.get_or_set("pi", lambda: 3.14159)
print(val)  # -> 3.14159
```

**All helpers:** `LRUCache` (`get`, `set`, `has`, `delete`, `clear`, `size`), `TTLCache` (`get`, `set`, `has`, `get_or_set`, `clear`, `size`).

---

## Chapter 2: Lists, Dictionaries, Data Structures, Binary & Math

### 2.1 `arrutils` / `sliceutils` — List & Sequence Helpers

**When to use this:** Transforming, grouping, splitting, sorting, deduplicating, or searching Python lists without writing verbose loops. (`sliceutils` is an alias for `arrutils`.)

```python
import rad

# Split a list into equal-sized pages/chunks
print(rad.arrutils.chunk([1, 2, 3, 4, 5], 2))  # -> [[1, 2], [3, 4], [5]]

# Group items by a property
people = [{"name": "Ada", "team": "A"}, {"name": "Bob", "team": "B"}, {"name": "Cy", "team": "A"}]
print(rad.arrutils.group_by(people, lambda p: p["team"]))

# Remove duplicates while keeping order
print(rad.arrutils.unique([3, 1, 2, 1, 3]))  # -> [3, 1, 2]

# Split into two lists: matching and non-matching
evens, odds = rad.arrutils.partition([1, 2, 3, 4, 5], lambda n: n % 2 == 0)
print(evens, odds)  # -> [2, 4] [1, 3, 5]

# Fast binary search on a sorted list (returns index or -1)
print(rad.arrutils.binary_search([10, 20, 30, 40], 30))  # -> 2
```

**All helpers:** `at`, `binary_search`, `cartesian_product`, `chunk`, `compact`, `count`, `count_by`, `difference`, `difference_by`, `drop`, `drop_right`, `drop_right_while`, `drop_while`, `filter_map`, `first`, `flatten`, `flatten_deep`, `frequency`, `group_by`, `head`, `initial`, `insert_at`, `intersection`, `intersection_by`, `is_sorted`, `key_by`, `last`, `max_by`, `min_by`, `move_item`, `order_by`, `pairwise`, `partition`, `range`, `remove_at`, `rotate`, `sample`, `sample_size`, `shuffle`, `sort_by`, `sorted_index`, `sum_by`, `tail`, `take`, `take_right`, `take_right_while`, `take_while`, `toggle_item`, `union`, `union_by`, `uniq_by`, `unique`, `unzip`, `windowed`, `without`, `xor`, `zip`, `zip_object`, `zip_with`.

---

### 2.2 `objutils` — Nested Dictionary Helpers

**When to use this:** Safely reading/writing deeply nested dictionaries with dot paths (`"user.address.city"`), merging configs, picking/omitting keys, or comparing two dicts.

```python
import rad

data = {"user": {"name": "Ada", "role": "admin", "password": "secret"}}

# Safe nested lookup (never crashes with KeyError!)
print(rad.objutils.get(data, "user.name"))             # -> Ada
print(rad.objutils.get(data, "user.phone", "N/A"))     # -> N/A

# Safe nested write (creates missing dicts automatically)
rad.objutils.set(data, "user.prefs.theme", "dark")

# Keep or remove specific keys
public_user = rad.objutils.omit(data["user"], ["password"])
print(public_user)

# Deep-merge two nested dictionaries
merged = rad.objutils.deep_merge({"a": {"x": 1}}, {"a": {"y": 2}})
print(merged)  # -> {'a': {'x': 1, 'y': 2}}
```

**All helpers:** `compact_object`, `deep_clone`, `deep_freeze`, `deep_merge`, `defaults`, `find_key`, `flatten_object`, `get`, `has`, `invert`, `is_empty`, `is_equal`, `is_nil`, `is_plain_object`, `is_primitive`, `map_keys`, `map_values`, `object_diff`, `omit`, `omit_by`, `pick`, `pick_by`, `rename_keys`, `set`, `to_path`, `typed_entries`, `typed_keys`, `unflatten_object`, `unset`.

---

### 2.3 `structutils` — Classic Data Structures

**When to use this:** When a plain `list` isn't the right tool and you want a ready-made **Stack** (LIFO), **Queue** (FIFO), **RingBuffer** (fixed-size rolling history), **PriorityQueue**, **MinHeap**, **Trie** (autocomplete), or **DisjointSet** (connected groups).

```python
import rad

# Autocomplete with a Trie
trie = rad.structutils.SimpleTrie()
for word in ["python", "pytest", "py_simplegui", "rust"]:
    trie.insert(word)
print(trie.autocomplete("py"))  # -> ['py_simplegui', 'pytest', 'python']

# Fixed-size RingBuffer (oldest item drops when full)
ring = rad.structutils.SimpleRingBuffer(capacity=3)
for x in [1, 2, 3, 4]:
    ring.push(x)
print(ring.to_array())  # -> [2, 3, 4]

# PriorityQueue (lowest priority number comes out first)
pq = rad.structutils.SimplePriorityQueue()
pq.enqueue("low task", 10)
pq.enqueue("urgent task", 1)
print(pq.dequeue())  # -> urgent task
```

**All helpers:** `DisjointSet` (`union`, `find`, `connected`, `groups`), `SimpleDeque`, `SimpleMinHeap` (`push`, `pop`, `peek`, `size`), `SimplePriorityQueue` (`enqueue`, `dequeue`, `peek`, `size`), `SimpleQueue` (`enqueue`, `dequeue`, `peek`, `size`, `is_empty`, `to_array`), `SimpleRingBuffer` (`push`, `pop`, `size`, `is_full`, `to_array`), `SimpleStack` (`push`, `pop`, `peek`, `size`, `is_empty`, `to_array`), `SimpleTrie` (`insert`, `search`, `starts_with`, `autocomplete`, `delete`).

---

### 2.4 `binaryutils` — Binary Packing, Hex & Sorted Lists

**When to use this:** Converting between raw bytes and hex strings, packing C-style binary structs, computing CRC32 hex, pretty-printing nested objects, or maintaining an always-sorted list.

```python
import rad

# Bytes <-> Hex
h = rad.binaryutils.hexlify(b"ABC")
print(h, rad.binaryutils.unhexlify(h))  # -> 414243 b'ABC'

# Pack & unpack binary integers (e.g. network headers)
packed = rad.binaryutils.pack_struct(">HH", 1, 8080)
print(rad.binaryutils.unpack_struct(">HH", packed))  # -> (1, 8080)

# Always-sorted list
sl = rad.binaryutils.SortedList([30, 10, 20])
sl.add(15)
print(sl.to_list())  # -> [10, 15, 20, 30]
```

**All helpers:** `SortedList` (`add`, `contains`, `to_list`), `array_from_bytes`, `array_to_bytes`, `bisect_left`, `bisect_right`, `compact_repr`, `crc32_hex`, `deep_copy`, `hexlify`, `insort_sorted`, `pack_struct`, `pretty_format`, `quopri_decode`, `quopri_encode`, `shallow_copy`, `typed_array`, `unhexlify`, `unpack_struct`.

---

### 2.5 `bitutils` — Bits & Permission Flags

**When to use this:** Storing multiple yes/no permission flags in a single integer (like `READ | WRITE`), or manipulating individual binary bits.

```python
import rad

# Define named permission flags
PERM = rad.bitutils.define_flags(["READ", "WRITE", "DELETE"])
user_mask = rad.bitutils.combine_flags(PERM["READ"], PERM["WRITE"])

print(rad.bitutils.has_flag(user_mask, PERM["WRITE"]))     # -> True
print(rad.bitutils.describe_flags(user_mask, PERM))        # -> ['READ', 'WRITE']
print(rad.bitutils.to_binary(user_mask, width=4))          # -> 0011
```

**All helpers:** `BitSet` (`set`, `clear`, `toggle`, `get`, `popcount`, `to_int`), `clear_bit`, `clear_flag`, `combine_flags`, `count_trailing_zeros`, `define_flags`, `describe_flags`, `get_bit`, `has_any_flag`, `has_flag`, `popcount`, `set_bit`, `set_flag`, `to_binary`, `toggle_bit`, `toggle_flag`.

---

### 2.6 `graphutils` — Graphs, Shortest Paths & Topological Sort

**When to use this:** Modeling networks, maps, or task dependencies (like "compile before test, test before deploy"), finding shortest paths (Dijkstra), or detecting circular dependencies.

```python
import rad

g = rad.graphutils.new_graph(directed=True)
g.add_edge("compile", "test", weight=1)
g.add_edge("test", "deploy", weight=2)
g.add_edge("compile", "deploy", weight=10)

print("Order:", g.topological_sort())                 # -> ['compile', 'test', 'deploy']
print("Has cycle:", g.has_cycle())                    # -> False
print("Fastest path:", g.shortest_path("compile", "deploy"))  # -> (['compile', 'test', 'deploy'], 3.0)
```

**All helpers:** `Graph` (`add_node`, `add_edge`, `neighbors`, `bfs`, `dfs`, `topological_sort`, `has_cycle`, `shortest_path`), `new_graph`.

---

### 2.7 `mathutils` — Math, Geometry & Random Numbers

**When to use this:** Clamping numbers into a range, linear interpolation (`lerp`), remapping values (e.g. 0..100 to 0..1), 2D points & rectangles, primes, or cryptographically secure random integers.

```python
import rad

print(rad.mathutils.clamp(150, 0, 100))           # -> 100
print(rad.mathutils.lerp(0, 100, 0.25))           # -> 25.0
print(rad.mathutils.remap(50, 0, 100, 0, 1))      # -> 0.5
print(rad.mathutils.distance((0, 0), (3, 4)))     # -> 5.0
print(rad.mathutils.is_prime(29))                 # -> True
print(rad.mathutils.secure_random_int(1, 6))      # -> Cryptographically secure dice roll
```

**All helpers:** `angle_between`, `approx_equal`, `binomial`, `clamp`, `deg_to_rad`, `distance`, `factorial`, `gcd`, `in_range`, `inverse_lerp`, `is_power_of_two`, `is_prime`, `lcm`, `lerp`, `midpoint`, `next_power_of_two`, `percent_change`, `percent_of`, `prime_factors`, `product`, `rad_to_deg`, `random_float`, `random_int`, `rect_area`, `rect_contains_point`, `rect_intersection`, `rect_intersects`, `rect_union`, `remap`, `rotate_point`, `round`, `round_to_step`, `secure_random_int`, `seeded_random`, `sum`, `sum_by`, `wrap`.

---

### 2.8 `decimalutils` — Exact Money Math & Fractions

**When to use this:** **Always use this for money!** Regular Python floats have rounding surprises (`0.1 + 0.2 == 0.30000000000000004`). `decimalutils` uses exact `Decimal` math and splits bills down to the exact penny.

```python
import rad

# Exact money addition (no floating-point bugs!)
print(rad.decimalutils.money_add("0.10", "0.20"))  # -> 0.30

# Split $100.00 across 3 people — sums back to EXACTLY $100.00!
shares = rad.decimalutils.split_amount("100.00", 3)
print(shares)  # -> [Decimal('33.34'), Decimal('33.33'), Decimal('33.33')]

# Exact fraction simplification
print(rad.decimalutils.simplify_ratio(1920, 1080))  # -> (16, 9)
```

**All helpers:** `from_polar`, `money_add`, `money_div`, `money_mul`, `money_sub`, `quantize_money`, `simplify_ratio`, `split_amount`, `to_decimal`, `to_fraction`, `to_polar`.

---

### 2.9 `statutils` — Statistics, Outliers & Regression

**When to use this:** Summarizing numbers (mean, median, standard deviation, percentiles), finding outliers, computing moving averages, or fitting a trend line (linear regression).

```python
import rad

scores = [72, 85, 88, 90, 92, 95, 100]
print(rad.statutils.summarize(scores))
print("90th percentile:", rad.statutils.percentile(scores, 90))
print("Moving avg (window 3):", rad.statutils.moving_average(scores, 3))

# Simple trend prediction
reg = rad.statutils.linear_regression([1, 2, 3, 4], [10, 20, 30, 40])
print("Predicted at x=5:", rad.statutils.predict_linear(reg, 5))  # -> 50.0
```

**All helpers:** `covariance`, `detect_outliers`, `exponential_moving_average`, `geometric_mean`, `harmonic_mean`, `histogram`, `iqr`, `kurtosis`, `linear_regression`, `mean`, `median`, `min_max`, `mode`, `moving_average`, `normalize`, `pearson_correlation`, `percentile`, `predict_linear`, `quartiles`, `rank`, `sem`, `skewness`, `spearman_correlation`, `std_dev`, `summarize`, `variance`, `weighted_mean`, `z_score`, `z_scores`.

---

## Chapter 3: Strings, Text, Regex, Templates, Colors, HTML, XML & Diffs

### 3.1 `strutils` — String Formatting, Masking & Fuzzy Search

**When to use this:** Converting naming styles (`snake_case`, `camelCase`, `kebab-case`), creating URL slugs, hiding sensitive info (emails, credit cards, phone numbers), truncating long text, or fuzzy-searching lists.

```python
import rad

print(rad.strutils.to_snake_case("HelloWorldAPI"))      # -> hello_world_api
print(rad.strutils.to_camel_case("hello_world_api"))    # -> helloWorldApi
print(rad.strutils.slugify("Hello, Python World!"))     # -> hello-python-world
print(rad.strutils.mask_email("alice@example.com"))     # -> a****@example.com
print(rad.strutils.pluralize("item", 3))                # -> items
print(rad.strutils.ordinal(23))                         # -> 23rd
print(rad.strutils.fuzzy_search("py", ["python", "rust", "pytest"]))
```

**All helpers:** `capitalize`, `closest_match`, `count_occurrences`, `dedent`, `display_width`, `ensure_prefix`, `ensure_suffix`, `fuzzy_score`, `fuzzy_search`, `graphemes`, `indent`, `initials`, `is_blank`, `levenshtein_distance`, `mask_credit_card`, `mask_email`, `mask_phone`, `mask_string`, `normalize_whitespace`, `ordinal`, `pad_center`, `pluralize`, `random_alphanumeric`, `random_string`, `remove_prefix`, `remove_suffix`, `reverse`, `similarity`, `slugify`, `split_lines`, `strip_ansi`, `to_camel_case`, `to_constant_case`, `to_dot_case`, `to_kebab_case`, `to_pascal_case`, `to_sentence_case`, `to_snake_case`, `to_title_case`, `truncate`, `truncate_middle`, `truncate_words`, `uncapitalize`, `word_wrap`, `words`.

---

### 3.2 `textutils` — Unicode, Accents & Fuzzy Matching

**When to use this:** Removing accents from international text (`"café"` -> `"cafe"`), finding "did you mean?" spelling suggestions, shortening sentences at word boundaries, or safely splitting shell command strings.

```python
import rad

print(rad.textutils.strip_accents("Crème brûlée"))               # -> Creme brulee
print(rad.textutils.close_matches("pythn", ["python", "ruby"]))  # -> ['python']
print(rad.textutils.shorten("A very long title here", width=15)) # -> A very long...
print(rad.textutils.shell_split('git commit -m "fix bug"'))      # -> ['git', 'commit', '-m', 'fix bug']
```

**All helpers:** `char_name`, `close_matches`, `normalize_unicode`, `shell_join`, `shell_split`, `shorten`, `similarity_ratio`, `strip_accents`.

---

### 3.3 `regexutils` — Regular Expressions Made Easy

**When to use this:** Checking if text matches common patterns (`email`, `url`, `ipv4`, `uuid`, `hex_color`, etc.) or extracting matches without crashing on bad regex syntax.

```python
import rad

print(rad.regexutils.matches_pattern("ada@example.com", "email"))  # -> True
print(rad.regexutils.find_all(r"\d+", "Order #42 costs $19"))      # -> ['42', '19']
print(rad.regexutils.is_valid_regex("[unclosed"))                  # -> False
print(rad.regexutils.find_named_groups(r"(?P<user>\w+)@(?P<host>\S+)", "ada@py.org"))
```

**All helpers:** `any_of`, `common_patterns`, `count_matches`, `escape_reg_exp`, `extract_groups`, `find_all`, `find_first`, `find_named_groups`, `is_match`, `is_valid_regex`, `literal`, `match_all`, `match_first`, `matches_pattern`, `replace`, `replace_first`, `split`, `try_regex`.

---

### 3.4 `templateutils` — String Templates & Terminal Markdown

**When to use this:** Filling in `{{variable}}` placeholders with built-in filters (`upper`, `lower`, `trim`, `escape`, `json`, `default`) or printing formatted Markdown in the terminal.

```python
import rad

msg = rad.templateutils.render_template(
    "Hello {{user.name | upper}}! Items: {{count}}",
    {"user": {"name": "ada"}, "count": 5},
)
print(msg)  # -> Hello ADA! Items: 5
print(rad.templateutils.template_variables("Hi {{first}} {{last}}"))  # -> ['first', 'last']
```

**All helpers:** `builtin_filters`, `compile_template`, `render_markdown_ansi`, `render_template`, `template_variables`.

---

### 3.5 `colorutils` — Colors, Contrast & Terminal Truecolor

**When to use this:** Converting between Hex/RGB/HSL/HSV, checking if text color is readable on a background (WCAG AA/AAA accessibility), generating palettes/gradients, or printing 24-bit colored text in the terminal.

```python
import rad

print(rad.colorutils.hex_to_rgb("#3b82f6"))                    # -> (59, 130, 246)
print(rad.colorutils.best_text_color("#1e293b"))               # -> #ffffff
print(rad.colorutils.is_accessible("#ffffff", "#1e3a8a"))      # -> True
print(rad.colorutils.gradient("#ff0000", "#0000ff", steps=3))  # -> ['#ff0000', '#800080', '#0000ff']
print(rad.colorutils.fg_color("#22c55e", "Success!"))          # Green terminal text
```

**All helpers:** `best_text_color`, `bg_rgb`, `complement`, `contrast_ratio`, `darken`, `desaturate`, `fg_color`, `fg_rgb`, `gradient`, `gradient_text`, `grayscale`, `harmony`, `hex_to_rgb`, `hsl_to_rgb`, `hsv_to_rgb`, `invert_color`, `is_accessible`, `is_dark`, `is_light`, `is_valid_color`, `lighten`, `luminance`, `mix`, `parse_color`, `random_color`, `rgb_to_hex`, `rgb_to_hsl`, `rgb_to_hsv`, `rotate_hue`, `saturate`, `shades`, `to_css_hsl`, `to_css_rgb`.

---

### 3.6 `htmlutils` — HTML Cleaning & Extraction

**When to use this:** Escaping user text before putting it into HTML (prevents XSS), stripping tags to get plain text, or pulling links/images/headings out of an HTML page.

```python
import rad

html = '<h1>News</h1><p>Visit <a href="https://python.org">Python</a></p>'
print(rad.htmlutils.strip_tags(html))         # -> NewsVisit Python
print(rad.htmlutils.extract_links(html))      # -> ['https://python.org']
print(rad.htmlutils.safe_html('<script>bad()</script><b>Safe</b>'))
print(rad.htmlutils.build_tag("button", {"class": "btn"}, "Click me"))
```

**All helpers:** `build_tag`, `escape_html`, `extract_headings`, `extract_images`, `extract_links`, `extract_meta`, `get_element_by_id`, `get_elements_by_tag`, `html_to_text`, `parse_attributes`, `raw_html`, `safe_html`, `select_all`, `select_first`, `strip_tags`, `unescape_html`.

---

### 3.7 `xmlutils` — Safe XML Parsing & Conversion

**When to use this:** Converting XML strings to Python dictionaries (and back), pretty-printing XML, or querying XML tags safely (blocks XXE entity attacks).

```python
import rad

xml_str = "<book><title>Python RAD</title><pages>300</pages></book>"
data = rad.xmlutils.xml_to_dict(xml_str)
print(data)  # -> {'book': {'title': 'Python RAD', 'pages': '300'}}
print(rad.xmlutils.dict_to_xml("item", {"name": "Pen", "price": "2.50"}))
```

**All helpers:** `dict_to_xml`, `xml_escape`, `xml_find_all`, `xml_parse`, `xml_pretty`, `xml_to_dict`, `xml_unescape`.

---

### 3.8 `diffutils` — Comparing Text & Colored Diffs

**When to use this:** Finding out what changed between two versions of text, counting added/removed lines, or printing a git-style colored diff in the terminal.

```python
import rad

old_text = "apples\nbananas\ncherries"
new_text = "apples\nblueberries\ncherries\ndates"

print(rad.diffutils.diff_stats(old_text, new_text))
print(rad.diffutils.unified_diff(old_text, new_text, fromfile="old.txt", tofile="new.txt"))
```

**All helpers:** `apply_patch`, `diff_arrays`, `diff_chars`, `diff_lines`, `diff_stats`, `diff_words`, `parse_unified_diff`, `render_colored_diff`, `render_inline_diff`, `similarity_ratio`, `unified_diff`.

---

## Chapter 4: System, CLI Charts, Env, Shell, Debugging, Audio, Packaging & Python 3.15

### 4.1 `sysutils` — System Info & Clipboard

**When to use this:** Checking the user's operating system/CPU count, getting home/temp folders, or copying/pasting text with the system clipboard. (Automatically redacts hostnames and paths when `SCREENSHOT_MODE=1` is set!)

```python
import rad

info = rad.sysutils.get_system_info()
print(info["platform"], info["python_version"])
print("Temp dir:", rad.sysutils.get_temp_dir())
```

**All helpers:** `copy_to_clipboard`, `exec_safe`, `get_home_dir`, `get_system_info`, `get_temp_dir`, `quote_arg`, `read_from_clipboard`.

---

### 4.2 `cliutils` — Terminal Progress Bars, Charts & Trees

**When to use this:** Making command-line tools look great with progress bars, sparklines, bar charts, gauges, and folder trees — using pure Unicode text.

```python
import rad

print(rad.cliutils.format_progress_bar(75, 100, width=20))
print(rad.cliutils.render_sparkline([1, 4, 2, 8, 5, 10, 7]))
print(rad.cliutils.render_gauge("CPU", 64))
print(rad.cliutils.render_bar_chart({"Python": 95, "SQL": 80, "Shell": 60}))
print(rad.cliutils.render_tree({"name": "project", "children": ["app.py", "README.md"]}))
```

**All helpers:** `format_progress_bar`, `render_bar_chart`, `render_gauge`, `render_sparkline`, `render_tree`, `slice_ansi`, `string_width`, `strip_ansi`, `wrap_ansi`.

---

### 4.3 `envutils` — Environment Variables & `.env` Files

**When to use this:** Reading settings from environment variables or a `.env` file as the right Python type (`int`, `float`, `bool`, `str`) with safe fallback defaults.

```python
import rad

# Parse .env text or load a .env file
parsed = rad.envutils.parse_env_string("PORT=8080\nDEBUG=true\n")
print(parsed)  # -> {'PORT': '8080', 'DEBUG': 'true'}

# Typed lookups with defaults
port = rad.envutils.get_int("PORT", 8080)
debug = rad.envutils.get_bool("DEBUG", False)
print(rad.envutils.expand_vars("http://localhost:${PORT}", {"PORT": "8080"}))
```

**All helpers:** `expand_vars`, `get_bool`, `get_float`, `get_int`, `get_str`, `load_env`, `parse_env_string`, `require_env`, `set`, `set_env`.

---

### 4.4 `shellutils` — Safe Subprocess Commands

**When to use this:** Running external programs (like `git` or `python3`) safely by passing a list of arguments (never `shell=True`, which prevents command-injection bugs).

```python
import rad

res = rad.shellutils.exec_cmd(["python3", "--version"])
print(res["ok"], res["stdout"].strip())
print("python3 path:", rad.shellutils.which_cmd("python3"))
```

**All helpers:** `escape_arg`, `exec_cmd`, `exec_lines`, `pipe_cmds`, `which_cmd`.

---

### 4.5 `globutils` — Wildcard File Matching

**When to use this:** Finding files matching wildcard patterns like `*.py` or `docs/*.md`, or testing strings against wildcard rules.

```python
import rad

print(rad.globutils.glob_match("*.py", "app.py"))                 # -> True
print(rad.globutils.glob_filter("*.md", ["a.py", "README.md"]))   # -> ['README.md']
py_files = rad.globutils.find_files(".", "*.py")
```

**All helpers:** `create_glob`, `find_files`, `glob_filter`, `glob_match`, `glob_match_all`, `glob_match_any`, `glob_scan`, `glob_scan_sync`, `has_match`.

---

### 4.6 `logutils` — Structured Logging

**When to use this:** Printing clean, timestamped log messages (`DEBUG`, `INFO`, `WARN`, `ERROR`), optionally formatted as JSON for log tools.

```python
import rad

log = rad.logutils.new_logger("myapp", level="INFO")
log.info("Server started", {"port": 8080})
log.warn("Cache nearly full", {"usage": 92})
```

**All helpers:** `Logger` (`debug`, `info`, `warn`, `error`), `new_logger`.

---

### 4.7 `cronutils` — Cron Schedules

**When to use this:** Understanding 5-field cron schedules (like `"0 9 * * 1"`), turning them into plain English, and finding the next run timestamps.

```python
import rad

print(rad.cronutils.cron_to_human("*/15 * * * *"))
print(rad.cronutils.parse_cron("0 9 * * 1"))
print(rad.cronutils.next_cron_run("0 9 * * *", count=2))
```

**All helpers:** `cron_to_human`, `matches_cron`, `next_cron_run`, `parse_cron`.

---

### 4.8 `semverutils` — Semantic Versions

**When to use this:** Comparing version strings (`1.2.0` vs `1.10.0`), checking version ranges (`^1.2.0`, `>=2.0.0`), or bumping `major` / `minor` / `patch` numbers.

```python
import rad

print(rad.semverutils.compare_semver("1.2.0", "1.10.0"))        # -> -1 (1.2.0 is older)
print(rad.semverutils.bump_version("1.2.3", "minor"))           # -> 1.3.0
print(rad.semverutils.satisfies_range("1.5.0", "^1.2.0"))       # -> True
```

**All helpers:** `bump_version`, `compare_semver`, `parse_semver`, `satisfies_range`.

---

### 4.9 `transpileutils` — Python Code Analysis

**When to use this:** Checking if a string of Python code has valid syntax, listing all `import` statements in a file, or inspecting functions/classes using Python's built-in `ast` module.

```python
import rad

code = "import os, json\ndef greet(name: str) -> str:\n    return f'Hi {name}'\n"
print("Valid syntax:", rad.transpileutils.check_syntax(code))   # -> True
print("Imports:", rad.transpileutils.scan_imports(code))        # -> ['os', 'json']
print("Analysis:", rad.transpileutils.analyze_code(code))
```

**All helpers:** `analyze_code`, `check_syntax`, `compile_file`, `scan_imports`, `strip_types`.

---

### 4.10 `debugutils` — Benchmarking & Memory Profiling

**When to use this:** Measuring how fast a snippet of code runs (`timeit`), how much RAM a function uses (`tracemalloc`), or inspecting function signatures and bytecode.

```python
import rad

elapsed_ms = rad.debugutils.benchmark_snippet("sum(range(500))", number=1000)
print(f"Elapsed: {elapsed_ms:.3f} ms")

mem = rad.debugutils.trace_memory(lambda: [i for i in range(10000)])
print("Peak bytes:", mem["peak_bytes"])
```

**All helpers:** `benchmark_snippet`, `disassemble_to_text`, `get_signature_info`, `parse_ast_symbols`, `runtime_info`, `trace_memory`.

---

### 4.11 `py315utils` — Python 3.14/3.15 Features Everywhere

**When to use this:** Using modern Python 3.14 & 3.15 features like immutable hashable `frozendict`, clean `sentinel("UNSET")` markers, and `annotationlib` — with automatic fallbacks so your code still runs on Python 3.10–3.13!

```python
import rad

# Immutable, hashable dictionary (can be used as a dict key or in a set!)
cfg = rad.py315utils.frozendict(host="127.0.0.1", port=8080)
print(cfg["host"], hash(cfg))

# Clean sentinel value (better than None when None is a valid value)
MISSING = rad.py315utils.sentinel("MISSING")
print(MISSING)  # -> <MISSING>

# Check which Python 3.14/3.15 features are active in your interpreter
print(rad.py315utils.python_features_report())
```

**All helpers:** `FrozenDict`, `frozendict`, `get_annotations_safe`, `has_subinterpreters`, `has_zstd`, `python_features_report`, `run_in_subinterpreter`, `sentinel`.

---

### 4.12 `audioutils` — WAV Audio Generation & Inspection

**When to use this:** Creating simple sound tones (beeps/chimes) as `.wav` files, reading `.wav` metadata/samples, measuring loudness (RMS), or scaling volume — using only `wave` and `struct`.

```python
import rad

with rad.fsutils.TemporaryWorkspace() as ws:
    wav_path = f"{ws}/beep.wav"
    rad.audioutils.write_wav_tone(wav_path, freq_hz=440.0, duration_s=0.2)
    print(rad.audioutils.read_wav_info(wav_path))
    samples = rad.audioutils.read_wav_samples(wav_path)
    print("RMS loudness:", round(rad.audioutils.compute_wav_rms(samples), 2))
```

**All helpers:** `compute_wav_rms`, `read_wav_info`, `read_wav_samples`, `scale_wav_volume`, `write_wav_samples`, `write_wav_tone`.

---

### 4.13 `pkgutils` — Packages, Venvs & Zipapps

**When to use this:** Checking installed package versions, dynamically importing a module by string name, creating virtual environments (`venv`), or packaging a Python folder into a single executable `.pyz` file (`zipapp`).

```python
import rad

print("pytest version:", rad.pkgutils.installed_package_version("pytest"))
math_mod = rad.pkgutils.dynamic_import("math")
print(math_mod.sqrt(16))  # -> 4.0
```

**All helpers:** `create_venv`, `create_zipapp`, `dynamic_import`, `installed_package_version`.

---

## Chapter 5: Network, HTTP, Web Servers, Security, Concurrency, Flow & Time

### 5.1 `netutils` — Local IP, DNS & TCP Ping

**When to use this:** Finding your machine's local IP address, resolving a domain name to IP addresses, checking if a server port is open, or checking internet connectivity.

```python
import rad

print("Local IP:", rad.netutils.get_local_ip())
print("Localhost DNS:", rad.netutils.resolve_host("localhost"))
```

**All helpers:** `get_local_ip`, `get_public_ip`, `is_online`, `resolve_host`, `tcp_ping`.

---

### 5.2 `iputils` — IP CIDR, Cookies, Robots & TLS

**When to use this:** Checking whether an IP belongs to a subnet (CIDR like `"192.168.1.0/24"`), parsing HTTP `Cookie` headers, checking `robots.txt` rules, searching large files with `mmap`, or inspecting a site's HTTPS certificate.

```python
import rad

print(rad.iputils.cidr_contains("192.168.1.0/24", "192.168.1.42"))  # -> True
print(rad.iputils.ip_info("127.0.0.1"))
print(rad.iputils.parse_cookies("session=abc123; theme=dark"))      # -> {'session': 'abc123', 'theme': 'dark'}
print(rad.iputils.can_fetch_robots("User-agent: *\nDisallow: /admin", "MyBot", "/home"))  # -> True
```

**All helpers:** `build_cookie_header`, `can_fetch_robots`, `cidr_contains`, `cidr_hosts`, `ip_info`, `mmap_find`, `parse_cookies`, `tls_cert_info`.

---

### 5.3 `httputils` — HTTP JSON Requests

**When to use this:** Calling REST APIs (`GET`, `POST`, `PUT`, `DELETE`) and building/parsing URL query strings without installing `requests`.

```python
import rad

qs = rad.httputils.build_query({"page": 2, "q": "python rad"})
print(qs)                                # -> ?page=2&q=python%20rad
print(rad.httputils.parse_query(qs))     # -> {'page': '2', 'q': 'python rad'}

# Example API call (requires network):
# data = rad.httputils.get_json("https://api.example.com/status")
```

**All helpers:** `build_query`, `delete_json`, `fetch_with_retry`, `get_json`, `get_text`, `parse_query`, `post_json`, `put_json`.

---

### 5.4 `serverutils` — Micro HTTP & Static File Server

**When to use this:** Spinning up a tiny local web API, serving a folder of static HTML/CSS/JS files safely, or broadcasting Server-Sent Events (SSE) — with zero frameworks.

```python
import rad

router = rad.serverutils.create_router()
router.get("/hello", lambda req: {"message": "Hello from RAD!"})

# port=0 automatically picks a free port on 127.0.0.1
srv = router.serve(port=0)
print("Listening on:", srv.url)
# Fetch from our own local server:
print(rad.httputils.get_json(f"{srv.url}/hello"))
srv.stop()
```

**All helpers:** `create_router` (`add`, `get`, `post`, `routes`, `serve`), `create_sse_hub` (`publish`, `subscribe`), `serve_http`, `serve_static`.

---

### 5.5 `urlutils` — URL Parsing & Redaction

**When to use this:** Splitting a URL into its parts (`scheme`, `host`, `port`, `path`, `query`), joining relative paths cleanly, or hiding passwords in URLs before logging them.

```python
import rad

u = rad.urlutils.parse_url("https://example.com:8080/api?page=2#top")
print(u.scheme, u.host, u.port, u.path)  # -> https example.com 8080 /api
print(rad.urlutils.join_url("https://example.com/docs/", "guide.html"))
print(rad.urlutils.redact_credentials("https://alice:secret123@db.local/app"))
# -> https://[REDACTED]@db.local/app
```

**All helpers:** `join_url`, `parse_url`, `redact_credentials`.

---

### 5.6 `cryptoutils` — Hashing, Passwords, Base64 & UUIDs

**When to use this:** Hashing passwords safely (PBKDF2-SHA256 with salt), generating random API tokens, computing SHA-256 checksums, encoding Base64, or creating unique IDs (`uuid_v4` / sortable `uuid_v7`).

```python
import rad

# Password hashing & verification (never store plain-text passwords!)
hashed = rad.cryptoutils.hash_password("my-secret-password")
print(rad.cryptoutils.verify_password("my-secret-password", hashed))  # -> True
print(rad.cryptoutils.verify_password("wrong-password", hashed))      # -> False

# SHA-256, Base64, UUIDs & secure tokens
print(rad.cryptoutils.sha256("hello"))
print(rad.cryptoutils.base64_decode(rad.cryptoutils.base64_encode("hi!")))  # -> hi!
print(rad.cryptoutils.uuid_v7())
print(rad.cryptoutils.random_token(16))
```

**All helpers:** `base64_decode`, `base64_encode`, `base64_url_decode`, `base64_url_encode`, `hash_password`, `hmac_sha256`, `md5`, `random_token`, `sha256`, `sha512`, `uuid_v4`, `uuid_v7`, `verify_password`.

---

### 5.7 `jwtutils` — JWT Tokens

**When to use this:** Creating and verifying signed HS256 JSON Web Tokens (commonly used for API login sessions), with automatic expiration (`exp`) checking.

```python
import rad

secret = "super-secret-signing-key"
token = rad.jwtutils.sign_jwt({"user_id": 42, "role": "admin"}, secret, expires_in_sec=3600)
payload = rad.jwtutils.verify_jwt(token, secret)
print(payload["user_id"], payload["role"])  # -> 42 admin
```

**All helpers:** `decode_jwt_unverified`, `sign_jwt`, `verify_jwt`.

---

### 5.8 `hashutils` — Fast Hashes & Bloom Filters

**When to use this:** Fast non-cryptographic checksums (`crc32`, `adler32`, `fnv1a`, `murmur3_32`, `wyhash`) or a memory-efficient `BloomFilter` to quickly check "have I probably seen this item before?"

```python
import rad

print(rad.hashutils.crc32("hello"))
print(rad.hashutils.fnv1a_32("hello"))

bf = rad.hashutils.create_bloom_filter(size=256)
bf.add("alice@example.com")
print(bf.might_contain("alice@example.com"))  # -> True
print(bf.might_contain("nobody@example.com")) # -> False
```

**All helpers:** `BloomFilter` (`add`, `has`, `might_contain`), `adler32`, `crc32`, `create_bloom_filter`, `fnv1a_32`, `fnv1a_64`, `hash_hex`, `murmur3_32`, `wyhash`.

---

### 5.9 `asyncutils` — Parallel Tasks & Timeouts

**When to use this:** Running a function across many items in parallel using threads, waiting for a group of background tasks (`WaitGroup`), or putting a strict time limit on a slow function (`timeout_call`).

```python
import rad

# Run a function on every item in parallel (4 worker threads)
squares = rad.asyncutils.parallel_map([1, 2, 3, 4, 5], lambda x: x * x, max_workers=4)
print(squares)  # -> [1, 4, 9, 16, 25]

# Keep only matching items in parallel
evens = rad.asyncutils.parallel_filter([1, 2, 3, 4, 5, 6], lambda x: x % 2 == 0)
print(evens)    # -> [2, 4, 6]

# Enforce a 500 ms timeout on a function call
result = rad.asyncutils.timeout_call(lambda: "fast!", timeout_ms=500)
print(result)   # -> fast!
```

**All helpers:** `WaitGroup` (`add`, `done`, `wait`), `WorkerPool` (`submit`, `map`, `shutdown`), `create_wait_group`, `parallel_each`, `parallel_filter`, `parallel_map`, `timeout_call`, `timeout_promise`.

---

### 5.10 `flowutils` — Retry, Rate Limiting & Circuit Breaker

**When to use this:** Making unreliable operations resilient — automatically retrying temporary failures with backoff, limiting how many calls happen per second (`RateLimiter`), or tripping a `CircuitBreaker` when a downstream service is down.

```python
import rad

# Retry a flaky function up to 3 times
attempts = {"n": 0}
def flaky():
    attempts["n"] += 1
    if attempts["n"] < 2:
        raise RuntimeError("temporary glitch")
    return "recovered!"

print(rad.flowutils.retry(flaky, retries=3, delay_ms=10))  # -> recovered!

# Rate limiter: allow 5 requests/sec
limiter = rad.flowutils.RateLimiter(rate=5, capacity=5)
print(limiter.allow())  # -> True
```

**All helpers:** `CircuitBreaker` (`call`), `RateLimiter` (`allow`, `try_acquire`), `debounce`, `retry`, `throttle`.

---

### 5.11 `fnutils` — Functional Helpers

**When to use this:** Chaining transformations cleanly with `pipe`, making sure a setup function only runs `once`, or caching return values with `memoize`.

```python
import rad

# Chain functions left-to-right (easy to read!)
result = rad.fnutils.pipe("  hello world  ", str.strip, str.upper)
print(result)  # -> HELLO WORLD

# Run a function only once, no matter how many times it's called
init = rad.fnutils.once(lambda: "initialized")
print(init(), init())  # -> initialized initialized

# Repeat a function N times
print(rad.fnutils.times(3, lambda i: f"step-{i}"))  # -> ['step-0', 'step-1', 'step-2']
```

**All helpers:** `after`, `before`, `debounce`, `delay`, `identity`, `memoize`, `negate`, `noop`, `once`, `partial`, `pipe`, `throttle`, `times`.

---

### 5.12 `eventutils` — Event Emitter (Pub/Sub)

**When to use this:** Letting different parts of your program talk to each other loosely via named events (like `"user:login"` or `"order:paid"`), including wildcard `"*"` listeners.

```python
import rad

bus = rad.eventutils.new_emitter()
bus.on("greet", lambda name: print(f"Hello, {name}!"))
bus.once("boot", lambda: print("Booted once!"))

bus.emit("greet", "Ada")  # -> Hello, Ada!
bus.emit("boot")          # -> Booted once!
bus.emit("boot")          # (does nothing — once listener already fired)
```

**All helpers:** `EventEmitter` (`on`, `once`, `off`, `emit`, `listener_count`, `remove_all_listeners`), `new_emitter`.

---

### 5.13 `validutils` — Input Validation

**When to use this:** Checking whether user input is a valid email, URL, IPv4/IPv6 address, phone number, UUID, JSON string, or number within a range.

```python
import rad

print(rad.validutils.is_email("ada@example.com"))         # -> True
print(rad.validutils.is_url("https://python.org"))        # -> True
print(rad.validutils.is_ipv4("192.168.1.1"))              # -> True
print(rad.validutils.is_json('{"ok": true}'))             # -> True
print(rad.validutils.in_range(25, 0, 100))                # -> True
```

**All helpers:** `in_range`, `is_alphanumeric`, `is_email`, `is_ipv4`, `is_ipv6`, `is_json`, `is_phone`, `is_url`, `is_uuid`.

---

### 5.14 `mockutils` — Fake Test Data

**When to use this:** Quickly generating realistic fake users, emails, phone numbers, URLs, IP addresses, and placeholder text when prototyping or writing tests.

```python
import rad

print(rad.mockutils.mock_user())
print(rad.mockutils.mock_email())
print(rad.mockutils.lorem_text(sentences=2))
```

**All helpers:** `lorem_text`, `lorem_words`, `mock_email`, `mock_ipv4`, `mock_phone`, `mock_url`, `mock_user`, `mock_users`.

---

### 5.15 `timeutils` — Relative Time, ISO Dates & Stopwatch

**When to use this:** Formatting timestamps as `"5 minutes ago"`, parsing/formatting ISO-8601 date strings, adding days, or timing how long a block of code takes with `Stopwatch`.

```python
import time
import rad

sw = rad.timeutils.create_stopwatch()
time.sleep(0.01)
print(f"Elapsed: {sw.elapsed_ms():.1f} ms")

iso = rad.timeutils.format_iso()
print("Now ISO:", iso)
print("Relative:", rad.timeutils.time_ago(time.time() - 120))  # -> 2m ago
```

**All helpers:** `Stopwatch` (`elapsed_ms`, `stop`, `reset`), `add_days`, `create_stopwatch`, `diff_days`, `end_of_day`, `end_of_month`, `format_iso`, `nanoseconds`, `parse_iso`, `start_of_day`, `start_of_month`, `time_ago`.

---

### 5.16 `datetimeutils` — Timezones, Business Days & Calendars

**When to use this:** Converting dates across IANA timezones (like `"America/New_York"` or `"Asia/Tokyo"`), counting weekday business days between two dates, or printing month calendars.

```python
import rad

utc_now = rad.datetimeutils.now_utc()
ny_now = rad.datetimeutils.convert_tz(utc_now, "America/New_York")
print("UTC:", utc_now.isoformat())
print("NY: ", ny_now.isoformat())

print("Business days:", rad.datetimeutils.business_days_between("2026-01-01", "2026-01-10"))
print("Days in Feb 2028:", rad.datetimeutils.days_in_month(2028, 2))  # -> 29 (leap year!)
```

**All helpers:** `business_days_between`, `convert_tz`, `days_in_month`, `is_leap_year`, `month_matrix`, `month_text`, `now_tz`, `now_utc`.

---

## Chapter 6: Offline Python 3.15 Standard Library Bible (`rad.bible`)

Python ships with over **230 built-in modules**, and it's impossible to memorize them all. `rad.bible` embeds the entire **Python 3.15 Standard Library Bible** right inside your project — completely offline!

```python
import rad

# 1. Browse all 31 categories
print(rad.bible.categories()[:5])

# 2. Search by keyword (finds both Python stdlib modules and their RAD helpers!)
for hit in rad.bible.search("sqlite"):
    print(hit["name"], "->", hit["rad_helper"], "|", hit["summary"])

# 3. Look up a specific Python stdlib module
print(rad.bible.get_module("pathlib"))

# 4. Check if a stdlib module is available in your current Python version
print("Has compression.zstd?", rad.bible.is_available("compression.zstd"))

# 5. See what's new in Python 3.14 & Python 3.15
print("New in 3.14:", [m["title"] for m in rad.bible.whats_new_314()])
print("New in 3.15:", [m["title"] for m in rad.bible.whats_new_315()])
```

**All helpers:** `PYTHON_STD_BIBLE_MODULES`, `categories`, `get_module`, `is_available`, `list_modules`, `search`, `whats_new_314`, `whats_new_315`.

### Using the Built-In CLI Search Tool

You can also search the Stdlib Bible directly from your terminal:

```bash
python3 cli_apps/rad_cli.py --bible sqlite
python3 cli_apps/rad_cli.py --bible compression
python3 cli_apps/rad_cli.py --bible decimal
```

---

## Chapter 7: Put It All Together — Complete Beginner Mini-Project

Here is a complete, runnable 30-line script that combines **6 RAD modules** to validate a user, split an invoice down to the penny, save it to SQLite, and display a terminal chart:

```python
import rad

# 1. Validate user input
email = "ada@example.com"
assert rad.validutils.is_email(email), "Please enter a valid email!"

# 2. Exact money split across 3 teammates (no $0.01 rounding error!)
shares = rad.decimalutils.split_amount("100.00", 3)

# 3. Save the invoice to an in-memory SQLite database (no SQL needed!)
conn = rad.sqliteutils.open_db(":memory:")
rad.sqliteutils.create_json_store(conn, "invoices")
rad.sqliteutils.save_doc(
    conn,
    "inv-001",
    {
        "owner": rad.strutils.mask_email(email),
        "slug": rad.strutils.slugify("Team Lunch Invoice #1"),
        "shares": [str(s) for s in shares],
    },
    table="invoices",
)

# 4. Load it back and draw a terminal bar chart
saved = rad.sqliteutils.load_doc(conn, "inv-001", table="invoices")
print("Saved invoice:", saved)
print(rad.cliutils.render_bar_chart({"Alice": float(shares[0]), "Bob": float(shares[1]), "Cy": float(shares[2])}))
rad.sqliteutils.close_db(conn)
```

---

## Next Steps

- Run the live showcase: `python3 examples/hello_rad_stdlib.py`
- Explore the CLI companion: [docs/SIMPLECLI.md](SIMPLECLI.md)
- Explore the GUI copy-paste component catalog: [docs/COMPONENT_EXAMPLES.md](COMPONENT_EXAMPLES.md)
