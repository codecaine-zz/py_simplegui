# Python RAD Helper Standard Library & Stdlib Bible (`rad` / `rad_stdlib`)

Zero-dependency Rapid Application Development helper library combining:
1. All **45 Bun RAD Studio utility modules** (`44` core modules + `sliceutils` alias).
2. **13 Python 3.15 Standard Library Bible domain helper modules** (`fsutils`, `persistutils`, `formatutils`, `binaryutils`, `decimalutils`, `textutils`, `xmlutils`, `debugutils`, `py315utils`, `audioutils`, `pkgutils`, `iputils`, `datetimeutils`).
3. An **offline searchable `rad.bible` index** of **237 Python 3.15 Standard Library modules across 31 categories** (generated from `python_std_bible`, zero runtime dependency on external HTML files).

Every module supports both **`snake_case`** and **`camelCase`** lookups automatically.

## Imports

```python
import rad
import rad_stdlib
from py_simplegui import rad
from simple_cli import rad
from py_simplegui.rad import sqliteutils, decimalutils, graphutils, bible
```

## Quick Examples

```python
import rad

# 1. Search the offline Python 3.15 Stdlib Bible
print(rad.bible.search("sqlite"))
print(rad.bible.whats_new_315())

# 2. Exact Decimal money split (no rounding drift)
print(rad.decimalutils.split_amount("100.00", 3))  # [33.34, 33.33, 33.33]

# 3. DAG topological sort via graphlib
g = rad.graphutils.new_graph()
g.add_edge("compile", "test")
g.add_edge("test", "deploy")
print(g.topological_sort())  # ["compile", "test", "deploy"]

# 4. Python 3.14/3.15 helpers with 3.10+ fallbacks
UNSET = rad.py315utils.sentinel("UNSET")
cfg = rad.py315utils.frozendict(host="127.0.0.1", port=8080)
print(hash(cfg), UNSET)

# 5. CLI search across the Stdlib Bible
# python3 cli_apps/rad_cli.py --bible zstd
```

## Complete Module Map (59 Modules)

- **Storage, Formats & Archives (`storage.py`)**: `fileutils`, `fsutils`, `sqliteutils`, `persistutils`, `tomlutils`, `formatutils`, `archiveutils`, `compressutils`, `tarutils`, `stateutils`, `cacheutils`
- **Collections, Binary & Math (`collections_math.py`)**: `arrutils`, `sliceutils`, `objutils`, `structutils`, `binaryutils`, `statutils`, `mathutils`, `decimalutils`, `bitutils`, `graphutils`
- **Strings, Markup & Diffs (`strings_markup.py`)**: `strutils`, `textutils`, `regexutils`, `templateutils`, `colorutils`, `htmlutils`, `xmlutils`, `diffutils`
- **System, Runtime & Python 3.15 (`system_runtime.py`)**: `sysutils`, `cliutils`, `envutils`, `shellutils`, `globutils`, `transpileutils`, `debugutils`, `py315utils`, `audioutils`, `pkgutils`, `logutils`, `cronutils`, `semverutils`
- **Network, Crypto, Flow & Time (`network_logic.py`)**: `netutils`, `iputils`, `httputils`, `serverutils`, `urlutils`, `jwtutils`, `cryptoutils`, `hashutils`, `asyncutils`, `flowutils`, `fnutils`, `eventutils`, `validutils`, `mockutils`, `timeutils`, `datetimeutils`
- **Reference Catalog (`bible_catalog.py`)**: `bible` (`categories`, `list_modules`, `get_module`, `search`, `is_available`, `whats_new_315`, `whats_new_314`)

## Runnable Example

```bash
python3 examples/hello_rad_stdlib.py
python3 cli_apps/rad_cli.py --bible sqlite
```
