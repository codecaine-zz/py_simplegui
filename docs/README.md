# 📚 py_simplegui Documentation Hub

Welcome to the official documentation for **`py_simplegui`** — the Python port of [`bun_rad_studio`](https://github.com/codecaine-zz/bun_rad_studio)'s **SimpleGUI** toolkit.

Whether you are building your very first desktop window in Python or migrating an existing TypeScript app from Bun SimpleGUI, start here.

---

## 📸 Screenshots Gallery

| Studio / Demo | Preview |
| :--- | :--- |
| **Demo 01: Fluent Form & Account Setup** (`python3 demos/01_fluent_form_demo.py`) | ![Fluent Form & Account Setup](../screenshots/fluent_form_demo.png) |
| **Demo 02: All Controls & Layout Containers Showcase** (`python3 demos/02_all_controls_showcase.py`) | ![All Controls & Layout Containers Showcase](../screenshots/controls_showcase.png) |
| **Demo 03: Ergonomics, Reactive State & Persistence** (`python3 demos/03_ergonomics_and_state_demo.py`) | ![Ergonomics, Reactive State & Persistence](../screenshots/ergonomics_state_demo.png) |
| **Demo 04: Analytics Charts, Gauges & AI Chat Studio** (`python3 demos/04_analytics_and_ai_studio.py`) | ![Analytics Charts, Gauges & AI Chat Studio](../screenshots/analytics_ai_studio.png) |
| **Demo 05: Visual RAD Form Designer Studio** (`python3 demos/05_rad_visual_designer.py`) | ![Visual RAD Form Designer Studio](../screenshots/rad_designer.png) |
| **Demo 06: Enterprise & Pack Components Showcase** (`python3 demos/06_enterprise_parity_showcase.py`) | ![Enterprise & Pack Components Showcase](../screenshots/enterprise_parity_showcase.png) |
| **Codecaine File Manager Studio** (`python3 applications/file_manager_studio.py`) | ![Codecaine File Manager Studio](../screenshots/file_manager_studio.png) |

---

## 🧭 Choose Your Starting Point

| If you are... | Start with | What you'll learn |
| :--- | :--- | :--- |
| **New to desktop GUIs or `py_simplegui`** | [🐣 Getting Started Guide](GETTING_STARTED.md) | Install, the 4 Golden Rules, 5-minute quick start, `snake_case` vs `camelCase`, and 3 progressive tutorials |
| **Building forms, dashboards & layouts** | [🎛️ Controls & Layouts Guide](CONTROLS_AND_LAYOUTS.md) | Rows, grids, cards, tabs, `SimpleControlRef` chaining, and all 13 control categories |
| **Wiring interactivity, dialogs & state** | [⚡ State, Events & Dialogs Guide](STATE_EVENTS_AND_DIALOGS.md) | Form accessors, reactive state, auto-save, events, menus, SweetAlert2 dialogs, timers & DX helpers |
| **Customizing themes, OS tools & web hosting** | [🎨 Themes, System & Hosting Guide](THEMES_SYSTEM_AND_HOSTING.md) | 409 built-in themes, custom themes, OS utilities, `SCREENSHOT_MODE=1`, HTTP/SSE hosting, Visual Designer & CLI |
| **Coming from Bun / TypeScript SimpleGUI** | [🔄 Bun → Python Parity Guide](BUN_TO_PYTHON_PARITY.md) | Side-by-side translation table and honest matrix of Full / Alias / Helper-Only / Not-Yet-Ported features |
| **Looking for a quick recipe or fix** | [💡 Cheat Sheet & Cookbook](CHEATSHEET_AND_COOKBOOK.md) | 20 "How Do I...?" recipes, troubleshooting common pitfalls, and a complete Studio template |
| **Building headless CLIs & REST clients** | [⌨️ SimpleCLI (100% Stdlib)](SIMPLECLI.md) | Pure-Python port of Bun `simplecli` (`simple_cli` / `py_simplegui.simplecli`) with zero third-party deps |
| **Using RAD helpers & Python Stdlib Bible** | [🧰 RAD Helper Stdlib & Bible](RAD_STDLIB_BIBLE.md) | 59 zero-dep RAD helper modules + offline index of 237 Python 3.15 stdlib modules (`rad` / `rad_stdlib`) |
| **Looking up a signature fast** | [📘 Single-Page API Reference](API.md) | Condensed quick-reference index of windows, controls, state, dialogs, and Codecaine File Manager |

---

## ⚡ 10-Second Copy-Paste Examples (Any Skill Level)

**1. Desktop GUI in 7 lines (`py_simplegui`):**

```python
from py_simplegui import create_window

win = create_window("Hello App", 600, 360, theme="apple_dark", auto_save_state=False)
win.add_heading("Welcome!", "Your first Python desktop app")
win.add_text_input("Ada").id("txt_name")
win.add_button("Say Hi", lambda w: w.toast(f"Hello, {w.get_text('txt_name')}!", icon="success"))
# Call win.run() to open the window
```

**2. Zero-Dependency CLI in 6 lines (`simple_cli`):**

```python
from simple_cli import new_app

app = new_app("hello-cli", "1.0.0")
app.command("hi", "Greet someone", lambda s: (
    s.add_flag_string("name", "n", "World", "Name"),
    s.action(lambda f, _a: print(f"Hello, {f['name']}!")),
))
app.run(["hi", "--name", "Ada"])
```

**3. Everyday RAD Helpers in 5 lines (`rad`):**

```python
import rad

print(rad.strutils.slugify("Hello Python RAD!"))       # -> hello-python-rad
print(rad.decimalutils.split_amount("100.00", 3))      # -> [Decimal('33.34'), Decimal('33.33'), Decimal('33.33')]
print(rad.bible.search("sqlite")[0]["rad_helper"])     # -> sqliteutils
```

---

## 🚀 Included Examples & Interactive Demos

Try the runnable examples right from your repository root:

- [`examples/hello_simplegui.py`](../examples/hello_simplegui.py) — Minimal starter window.
- [`demos/01_fluent_form_demo.py`](../demos/01_fluent_form_demo.py) — Fluent layout cards, form inputs, and theme-styled buttons.
- [`demos/02_all_controls_showcase.py`](../demos/02_all_controls_showcase.py) — Interactive tour of standard, compound, and dashboard controls.
- [`demos/03_ergonomics_and_state_demo.py`](../demos/03_ergonomics_and_state_demo.py) — Reactive state store, two-way `bind_state`, and form persistence.
- [`demos/04_analytics_and_ai_studio.py`](../demos/04_analytics_and_ai_studio.py) — Charts, gauges, score cards, Kanban board, and AI chat thread.
- [`demos/05_rad_visual_designer.py`](../demos/05_rad_visual_designer.py) — Launches the built-in Visual RAD Form Designer Studio.
- [`demos/06_enterprise_parity_showcase.py`](../demos/06_enterprise_parity_showcase.py) — Enterprise & pack parity showcase (49 SimpleUI widgets, telemetry bars, interactive spreadsheet grid, node graph & status dock).
- [`applications/file_manager_studio.py`](../applications/file_manager_studio.py) — Complete Python port of Codecaine File Manager (desktop, `--browser`, or `--server` mode).

```bash
# Run the Enterprise & Pack Parity Showcase
python3 demos/06_enterprise_parity_showcase.py

# Launch the Visual RAD Form Designer
python3 -m py_simplegui designer

# Or serve it in your browser (no native webview required)
python3 -m py_simplegui designer --serve --port 8765
```
