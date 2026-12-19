"""44-module RAD catalog for `rad_cli`."""

from __future__ import annotations

RAD_MODULES_CATALOG: list[dict[str, str]] = [
    # 1. File & Storage
    {"name": "fileutils", "category": "File & Storage", "description": "JSON, CSV, atomic lines, file tree walking, human sizes", "superpower": "pathlib & shutil"},
    {"name": "sqliteutils", "category": "File & Storage", "description": "Native sqlite3 KV store, JSON document store, CRUD, FTS5", "superpower": "sqlite3"},
    {"name": "tomlutils", "category": "File & Storage", "description": "TOML config parsing and serialization with typed extractors", "superpower": "tomllib native engine"},
    {"name": "archiveutils", "category": "File & Storage", "description": "In-memory ZIP archive creation, extraction, and inspection", "superpower": "zipfile"},
    {"name": "compressutils", "category": "File & Storage", "description": "Fast Gzip and Deflate string and buffer compression", "superpower": "gzip & zlib"},
    {"name": "tarutils", "category": "File & Storage", "description": "TAR archive creation, tarball inspection and unpacking", "superpower": "tarfile"},
    {"name": "stateutils", "category": "File & Storage", "description": "Managed persistent app state store with atomic rollback", "superpower": "JSON State Engine"},
    {"name": "cacheutils", "category": "File & Storage", "description": "O(1) LRU eviction cache & TTL cache with getOrSet", "superpower": "functools & OrderedDict"},
    # 2. Data Structures
    {"name": "arrutils", "category": "Data Structures", "description": "Modern sequence helpers: chunk, compact, keyBy, drop, take", "superpower": "itertools"},
    {"name": "objutils", "category": "Data Structures", "description": "Deep path access (get/set), pick, omit, deepMerge, isEqual", "superpower": "Pure Python"},
    {"name": "structutils", "category": "Data Structures", "description": "Stack, Queue, circular RingBuffer, MinHeap", "superpower": "collections & heapq"},
    {"name": "statutils", "category": "Data Structures", "description": "Mean, median, mode, variance, std dev, quartiles, OLS regression", "superpower": "statistics"},
    {"name": "mathutils", "category": "Data Structures", "description": "lerp, remap, clamp, sumBy, Point2D, Rect, gcd, lcm", "superpower": "math"},
    {"name": "bitutils", "category": "Data Structures", "description": "Dynamic BitSet, popcount, and bitmask flag operators", "superpower": "Bitwise Operations"},
    {"name": "graphutils", "category": "Data Structures", "description": "Directed graphs (DAG), Kahn's topological sort, cycle detection, BFS/DFS", "superpower": "graphlib"},
    # 3. Strings & Formats
    {"name": "strutils", "category": "Strings & Formats", "description": "Case conversions, slugify, email/card privacy masking, Levenshtein", "superpower": "Pure Python"},
    {"name": "regexutils", "category": "Strings & Formats", "description": "Pattern matching helpers: isMatch, findFirst, findAll, replace", "superpower": "re Engine"},
    {"name": "templateutils", "category": "Strings & Formats", "description": "Template engine ({{key | default}}) and ANSI markdown renderer", "superpower": "Regex Templater"},
    {"name": "colorutils", "category": "Strings & Formats", "description": "Hex/RGB/HSL conversion, WCAG 2.1 contrast audit, 24-bit Truecolor", "superpower": "colorsys & Color Math"},
    {"name": "htmlutils", "category": "Strings & Formats", "description": "HTML tag stripping, entity escaping, DOM link/tag extraction", "superpower": "html.parser"},
    {"name": "diffutils", "category": "Strings & Formats", "description": "Line-level text diffing and unified diff generation with ANSI colors", "superpower": "difflib"},
    # 4. System & Runtime
    {"name": "sysutils", "category": "System & Runtime", "description": "CPU cores, RAM, uptime, safe process execution, clipboard", "superpower": "os & platform"},
    {"name": "cliutils", "category": "System & Runtime", "description": "ANSI terminal styling, progress bars, sparklines, gauges, trees", "superpower": "SimpleCLI"},
    {"name": "envutils", "category": "System & Runtime", "description": "Type-safe environment variables (getStr, getInt, getBool), .env loader", "superpower": "os.environ"},
    {"name": "shellutils", "category": "System & Runtime", "description": "Quiet subprocess execution, output piping, and PATH discovery", "superpower": "subprocess & shutil"},
    {"name": "globutils", "category": "System & Runtime", "description": "Filesystem glob pattern matching, directory scanning", "superpower": "pathlib.glob"},
    {"name": "transpileutils", "category": "System & Runtime", "description": "AST inspection, syntax compilation, and module import scanning", "superpower": "ast & py_compile"},
    {"name": "logutils", "category": "System & Runtime", "description": "Structured leveled logging (DEBUG/INFO/WARN/ERROR) with JSON sinks", "superpower": "logging"},
    {"name": "cronutils", "category": "System & Runtime", "description": "Standard 5-field cron parsing, date matching, human descriptions", "superpower": "dx_helpers.cron"},
    {"name": "semverutils", "category": "System & Runtime", "description": "SemVer 2.0.0 parsing, comparison, range matching (^, ~), version bumping", "superpower": "SemVer Engine"},
    # 5. Network & Web
    {"name": "netutils", "category": "Network & Web", "description": "Primary local IP, public IP probe, online check, TCP ping", "superpower": "socket"},
    {"name": "httputils", "category": "Network & Web", "description": "Ergonomic HTTP client (getJson, postJson), query builder, retry", "superpower": "urllib.request"},
    {"name": "serverutils", "category": "Network & Web", "description": "Micro HTTP router, static file server, and SSE pub/sub hub", "superpower": "http.server"},
    {"name": "urlutils", "category": "Network & Web", "description": "RFC 3986 URL parsing, query string builder, credential redaction", "superpower": "urllib.parse"},
    {"name": "jwtutils", "category": "Network & Web", "description": "Zero-dependency HS256 JWT signing, verifying, and expiration", "superpower": "hmac & hashlib"},
    {"name": "cryptoutils", "category": "Network & Web", "description": "SHA-256, SHA-512, MD5, HMAC, Base64, UUID v4, password hashing", "superpower": "hashlib & secrets"},
    {"name": "hashutils", "category": "Network & Web", "description": "Fast non-cryptographic hashes (crc32, fnv1a) & Bloom filter", "superpower": "zlib.crc32"},
    # 6. Functions & Logic
    {"name": "asyncutils", "category": "Functions & Logic", "description": "Bounded concurrency: parallelMap, parallelFilter, WaitGroup, WorkerPool", "superpower": "concurrent.futures"},
    {"name": "flowutils", "category": "Functions & Logic", "description": "Token Bucket RateLimiter, 3-state CircuitBreaker, exponential backoff retry", "superpower": "Async Primitives"},
    {"name": "fnutils", "category": "Functions & Logic", "description": "once, memoize, curry, partial, debounce, throttle, pipe, times", "superpower": "functools"},
    {"name": "eventutils", "category": "Functions & Logic", "description": "In-memory publish-subscribe EventEmitter with wildcard support", "superpower": "Event Dispatch"},
    {"name": "validutils", "category": "Functions & Logic", "description": "High-speed validation: email, URL, IPv4/IPv6, alphanumeric, range", "superpower": "re & ipaddress"},
    {"name": "mockutils", "category": "Functions & Logic", "description": "Synthetic test data generator: mockUser, mockEmail, mockPhone, lorem", "superpower": "random"},
    {"name": "timeutils", "category": "Functions & Logic", "description": "Human relative time (2 hours ago), ISO formatting, Stopwatch", "superpower": "datetime & time"},
]

PYTHON_STD_BIBLE_RAD_CATALOG: list[dict[str, str]] = [
    {"name": "bible", "category": "Python Stdlib Bible", "description": "Offline searchable index of 237 Python 3.15 stdlib modules across 31 categories", "superpower": "importlib.util"},
    {"name": "fsutils", "category": "Python Stdlib Bible", "description": "File/dir diffs, fnmatch filters, linecache, stat modes & TemporaryWorkspace", "superpower": "filecmp & tempfile"},
    {"name": "persistutils", "category": "Python Stdlib Bible", "description": "Context-managed ShelfStore and marshal binary serialization", "superpower": "shelve & dbm"},
    {"name": "formatutils", "category": "Python Stdlib Bible", "description": "INI configs, Apple XML/binary .plist, email builder/parser & mimetypes", "superpower": "configparser & plistlib"},
    {"name": "binaryutils", "category": "Python Stdlib Bible", "description": "struct packing, typed array, bisect SortedList, binascii, quopri & pprint", "superpower": "struct & array"},
    {"name": "decimalutils", "category": "Python Stdlib Bible", "description": "Exact Decimal money arithmetic, penny-exact split_amount, Fraction & cmath", "superpower": "decimal & fractions"},
    {"name": "textutils", "category": "Python Stdlib Bible", "description": "Unicode normalization, accent stripping, difflib close matches & shlex", "superpower": "unicodedata & shlex"},
    {"name": "xmlutils", "category": "Python Stdlib Bible", "description": "XXE-safe XML parsing, dict conversion, pretty-printing & saxutils escaping", "superpower": "xml.etree.ElementTree"},
    {"name": "debugutils", "category": "Python Stdlib Bible", "description": "timeit benchmarking, tracemalloc memory tracing, dis, inspect & gc info", "superpower": "timeit & tracemalloc"},
    {"name": "py315utils", "category": "Python Stdlib Bible", "description": "PEP 814 frozendict, PEP 661 sentinel, annotationlib, zstd & subinterpreters", "superpower": "Python 3.14/3.15"},
    {"name": "audioutils", "category": "Python Stdlib Bible", "description": "PEP 594-safe 16-bit PCM WAV tone synthesis, RMS & volume scaling", "superpower": "wave & struct"},
    {"name": "pkgutils", "category": "Python Stdlib Bible", "description": "zipapp archiving, venv creation, importlib.metadata & dynamic imports", "superpower": "zipapp & venv"},
    {"name": "iputils", "category": "Python Stdlib Bible", "description": "CIDR ipaddress helpers, http.cookies, robotparser, mmap & TLS cert info", "superpower": "ipaddress & ssl"},
    {"name": "datetimeutils", "category": "Python Stdlib Bible", "description": "IANA ZoneInfo timezone conversions, calendar grids & business days", "superpower": "zoneinfo & calendar"},
]
