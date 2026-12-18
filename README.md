# 🎨 py_simplegui — Python RAD GUI Toolkit & Visual Designer

`py_simplegui` is the Python port of [`bun_rad_studio`](https://github.com/codecaine-zz/bun_rad_studio)'s **SimpleGUI** toolkit. Build modern, themed desktop GUI applications in minutes using native OS webviews (`pywebview`) or Browser-Hosted HTTP/SSE mode — with zero boilerplate.

## ✨ Highlights

- **Dual Ergonomic API**: Write idiomatic Python (`create_window`, `with win.card(...):`, `win.add_button(...)`, `win.get_form_values()`) **or** `camelCase` parity (`createWindow`, `win.beginCard(...)`, `win.addButton(...)`, `win.getFormValues()`).
- **409 Built-in Visual Themes**: Full dark, light, OS-native, retro, and futuristic FX themes with contrast-checked semantic tokens (`--danger`, `--warning`, `--success`, `--info`).
- **Rich Desktop Controls**: Standard inputs, compound labeled `add_form_*` fields, responsive sticky-header data tables, accessible tabs, SVG charts/gauges/sparklines, Kanban boards, AI chat threads, markdown & code views.
- **Native `<dialog>` & Toast Engine**: `win.info`, `win.warn`, `win.error`, `win.ask`, `win.prompt`, `win.fire`, `win.toast`, and native/fallback file pickers.
- **Reactive State & Atomic Persistence**: `win.set_state`, `win.on_state_change`, two-way `win.bind_state`, and crash-safe `form_state.json` persistence that automatically excludes passwords and output logs.
- **Visual RAD Form Designer Studio**: Drag-free point-and-click form designer with live theme preview, property inspector, starter templates, and instant runnable Python code generation.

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

win.run()
```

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

See [docs/API.md](docs/API.md) for the complete API reference.
