# 🎨 py_simplegui — Python RAD GUI Toolkit & Visual Designer

`py_simplegui` is the Python port of [`bun_rad_studio`](https://github.com/codecaine-zz/bun_rad_studio)'s **SimpleGUI** toolkit. Build modern, themed desktop GUI applications in minutes using native OS webviews (`pywebview`) or Browser-Hosted HTTP/SSE mode — with zero boilerplate.

## ✨ Highlights

- **Dual Ergonomic API**: Write idiomatic Python (`create_window`, `with win.card(...):`, `win.add_button(...)`, `win.get_form_values()`) **or** `camelCase` parity (`createWindow`, `win.beginCard(...)`, `win.addButton(...)`, `win.getFormValues()`).
- **409 Built-in Visual Themes**: Full dark, light, OS-native, retro, and futuristic FX themes with contrast-checked semantic tokens (`--danger`, `--warning`, `--success`, `--info`).
- **Rich Desktop Controls**: Standard inputs, compound labeled `add_form_*` fields, responsive sticky-header data tables, accessible tabs, SVG charts/gauges/sparklines, Kanban boards, AI chat threads, markdown & code views, all **49 enterprise & pack UI components** (`drawer`, `tour`, `autocomplete`, `query_builder`, `node_graph`, `cron_builder`, `hex_viewer`, `gantt_timeline`, etc.), **28 mid-tier controls**, plus DX helpers (`auto_form`, `enable_undo_redo`, `add_shortcut_help_modal`, `add_health_pill`).
- **Native `<dialog>` & Toast Engine**: `win.info`, `win.warn`, `win.error`, `win.ask`, `win.prompt`, `win.fire`, `win.toast`, and native/fallback file pickers.
- **Reactive State & Atomic Persistence**: `win.set_state`, `win.on_state_change`, two-way `win.bind_state`, and crash-safe `form_state.json` persistence that automatically excludes passwords and output logs.
- **Visual RAD Form Designer Studio**: Point-and-click form designer with live theme preview, property inspector, starter templates, and instant runnable Python code generation.

## 📸 Screenshots Gallery

| Studio / Demo | Preview |
| :--- | :--- |
| **Demo 01: Fluent Form & Account Setup** (`python3 demos/01_fluent_form_demo.py`) | ![Fluent Form & Account Setup](screenshots/fluent_form_demo.png) |
| **Demo 02: All Controls & Layout Containers Showcase** (`python3 demos/02_all_controls_showcase.py`) | ![All Controls & Layout Containers Showcase](screenshots/controls_showcase.png) |
| **Demo 03: Ergonomics, Reactive State & Persistence** (`python3 demos/03_ergonomics_and_state_demo.py`) | ![Ergonomics, Reactive State & Persistence](screenshots/ergonomics_state_demo.png) |
| **Demo 04: Analytics Charts, Gauges & AI Chat Studio** (`python3 demos/04_analytics_and_ai_studio.py`) | ![Analytics Charts, Gauges & AI Chat Studio](screenshots/analytics_ai_studio.png) |
| **Demo 05: Visual RAD Form Designer Studio** (`python3 demos/05_rad_visual_designer.py`) | ![Visual RAD Form Designer Studio](screenshots/rad_designer.png) |
| **Demo 06: Enterprise & Pack Components Showcase** (`python3 demos/06_enterprise_parity_showcase.py`) | ![Enterprise & Pack Components Showcase](screenshots/enterprise_parity_showcase.png) |
| **Codecaine File Manager Studio** (`python3 applications/file_manager_studio.py`) | ![Codecaine File Manager Studio](screenshots/file_manager_studio.png) |

## 📦 Installation

Requires **Python 3.10+** and **`pywebview>=5.0`** for native desktop windows. If `pywebview` is not installed in your Python environment, `win.run()` automatically falls back to local browser-hosted HTTP/SSE mode (you can also force browser mode with `SIMPLEGUI_BACKEND=browser`).

### 1. Install `py_simplegui` (includes `pywebview`)

```bash
python3 -m pip install -e .
```

### 2. Install `pywebview` Directly (for Native Desktop Windows)

If you run demos directly without installing the package, or if your active `python3` reports `No module named 'webview'`, install `pywebview` into that same interpreter:

```bash
python3 -m pip install "pywebview>=5.0"
```

- **macOS (Homebrew / externally-managed Python):** use a virtual environment so `pip` installs cleanly:
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  python3 -m pip install -e .
  ```
- **Linux (Ubuntu/Debian):** install GTK/WebKitGTK bindings alongside `pywebview`:
  ```bash
  sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1
  python3 -m pip install "pywebview>=5.0"
  ```
- **Windows:** `pywebview` uses the built-in Microsoft Edge WebView2 runtime (`python3 -m pip install "pywebview>=5.0"`).

Verify `pywebview` is available in your active interpreter:

```bash
python3 -c "import webview; print(webview.__version__)"
```

## 🚀 5-Minute Quick Start

```python
from py_simplegui import create_window

win = create_window("My First Desktop App", 760, 520, theme="apple_dark")

win.add_heading("⚡ Welcome to py_simplegui!", "Build desktop webview GUIs in Python")

with win.card("User Authentication"):
    win.add_form_field("Username:", "txtUser", placeholder="Type your username...")
    win.add_form_password("Password:", "txtPass")

win.add_button(
    "🚀 Login",
    lambda w: w.info("Welcome!", f"Hello {w.get_text('txtUser') or 'Friend'}, you are logged in!"),
).bg("#0284c7").color("#ffffff").bold()

if __name__ == "__main__":
    win.run()
```

### Zero-Dependency CLI (`simple_cli`) & RAD Helper Stdlib (`rad`)

```python
import rad
from simple_cli import new_app

# Exact money math, text slugs & offline Python 3.15 Stdlib Bible
print(rad.decimalutils.split_amount("100.00", 3))  # -> [Decimal('33.34'), Decimal('33.33'), Decimal('33.33')]
print(rad.strutils.slugify("Hello Python RAD!"))   # -> hello-python-rad
print(rad.bible.search("sqlite")[0]["rad_helper"]) # -> sqliteutils

# Zero-dependency CLI app with flags & auto --help
app = new_app("hello-cli", "1.0.0")
app.command("hi", "Greet someone", lambda s: (
    s.add_flag_string("name", "n", "World", "Who to greet"),
    s.action(lambda f, _a: print(f"Hello, {f['name']}!")),
))
app.run(["hi", "--name", "Ada"])
```

## 📚 Documentation

| Guide | Who it's for |
| :--- | :--- |
| [📚 Documentation Hub](docs/README.md) | Overview, learning paths & runnable demos |
| [🐣 Getting Started](docs/GETTING_STARTED.md) | Beginners: install, 4 Golden Rules & 3 progressive tutorials |
| [🎛️ Controls & Layouts](docs/CONTROLS_AND_LAYOUTS.md) | Rows, grids, cards, tabs, `SimpleControlRef` & all 13 control categories |
| [⚡ State, Events & Dialogs](docs/STATE_EVENTS_AND_DIALOGS.md) | Accessors, reactive state, auto-save, events, menus, dialogs, timers & DX helpers |
| [🎨 Themes, System & Hosting](docs/THEMES_SYSTEM_AND_HOSTING.md) | 409 themes, OS utilities, `SCREENSHOT_MODE=1`, HTTP/SSE hosting, Visual Designer & CLI |
| [🔄 Bun → Python Parity Guide](docs/BUN_TO_PYTHON_PARITY.md) | Migrating from `bun_rad_studio` SimpleGUI + full parity breakdown |
| [💡 Cheat Sheet & Cookbook](docs/CHEATSHEET_AND_COOKBOOK.md) | 20 "How Do I...?" recipes, troubleshooting & complete Studio template |
| [⌨️ SimpleCLI (100% Stdlib)](docs/SIMPLECLI.md) | Full Bun `simplecli` port using only Python built-ins (`simple_cli` / `py_simplegui.simplecli`) |
| [🧰 RAD Helper Stdlib & Bible](docs/RAD_STDLIB_BIBLE.md) | 59 zero-dep RAD helper modules + searchable 237-module Python 3.15 Stdlib Bible index (`rad` / `rad_stdlib`) |
| [📘 Single-Page API Reference](docs/API.md) | Condensed quick-reference index |

## 🛠️ CLI Commands

```bash
# Launch the Visual RAD Form Designer (native pywebview)
python3 -m py_simplegui designer

# Serve the Visual RAD Designer in a browser over HTTP + SSE
python3 -m py_simplegui designer --serve --port 8765

# List all 409 themes (or filter)
python3 -m py_simplegui themes --filter nord

# Generate a starter app
python3 -m py_simplegui init my_app.py

# Run a demo
python3 demos/01_fluent_form_demo.py
```

## Codecaine File Manager

A complete, pure-Python port of Codecaine File Manager (ported from `bun_rad_studio`) is included in `py_simplegui.filemanager` and `applications/file_manager_studio.py`:

```bash
# Launch native desktop File Manager window
python3 applications/file_manager_studio.py

# Launch at a specific folder or in a web browser
python3 applications/file_manager_studio.py --path ~/Projects --browser

# Headless HTTP/WebSocket server mode (prints READY:<port>)
python3 applications/file_manager_studio.py --server --port 18785

# Run CLI subcommands
python3 -m py_simplegui filemanager ls ~/Documents --json
python3 -m py_simplegui filemanager hash myfile.bin --json
```

## CLI Apps Suite (81 Utilities)

All 81 command-line utilities from `bun_rad_studio/cli_apps/` are ported to pure Python under `cli_apps/` and powered by `py_simplegui.simplecli` and `py_simplegui.cli_engines`:

```bash
# List all 81 ported CLI utilities
python3 -m py_simplegui cli --list

# Run any utility via the package CLI or directly
python3 -m py_simplegui cli api --url https://api.test/v1 --curl
python3 cli_apps/json_cli.py --query ".users[0].name"
python3 cli_apps/tokei_cli.py py_simplegui
```
