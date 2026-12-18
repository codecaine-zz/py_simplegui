# 🎨 Themes, System Utilities, Browser Hosting, Designer & CLI

---

## 1. Visual Theme Engine (409 Built-In Themes)

`py_simplegui` ships **409 built-in themes** synced from `bun_rad_studio` (**317 dark**, **92 light**, and **187 futuristic FX shader/glow themes**), with contrast-checked semantic status tokens (`--danger`, `--warning`, `--success`, `--info`).

### Curated Favorites (`DEFAULT_FAVORITE_SIMPLEGUI_THEMES`)

1. `oled_obsidian_pro`
2. `liquid_glass_noir`
3. `sovereign_gold_pro`
4. `cyberdeck_pro`
5. `solaris_aurora_pro`
6. `kyoto_matcha_studio`
7. `studio_graphite_pro`
8. `liquid_glass_studio`
9. `nordic_daylight_studio`
10. `warm_paper_editorial`
11. `kyoto_washi_daylight`
12. `alabaster_studio_light`

Plus classics like `apple_dark`, `apple_light`, `catppuccin`, `nord`, `tokyo_night`, `dracula`, etc. List all keys with:

```bash
python3 -m py_simplegui themes
python3 -m py_simplegui themes --filter cyber
```

### Runtime Theme Switching & Persistence

```python
win = create_window("Themed App", 800, 520, theme="apple_dark")

# Switch theme live (persists to ~/.config/simplegui/theme.txt when persist=True)
win.set_theme("nord", persist=True)

# Cycle forward/backward through all 409 themes
next_key = win.cycle_theme(1)

# Restore saved theme
win.restore_saved_theme()

# Add a ready-made dropdown preloaded with favorites & all themes
win.add_theme_selector("dd_theme", "Theme:")
```

> Override the config directory for `theme.txt` with `SIMPLEGUI_CONFIG_DIR`.

### FX Visual Modes (`set_effects`)

Set `effects="full" | "reduced" | "off"` on `create_window(...)` or call `win.set_effects("reduced")` before `run()`/`serve()`. Accepted aliases normalized by `normalize_fx_mode`: `"off"` / `"none"` / `"false"` / `"0"` / `"disabled"` -> `"off"`, `"reduced"` / `"reduce"` / `"minimal"` / `"low"` -> `"reduced"`, everything else -> `"full"`.

### Custom Themes & Color / Contrast Helpers

```python
from py_simplegui import register_theme, get_semantic_colors, contrast_ratio

register_theme(
    "ocean_blueprint",
    {
        "name": "Ocean Blueprint",
        "background_color": "#0b192c",
        "card_background": "#102a4c",
        "card_border": "#1e3a5f",
        "font_color": "#f1f5f9",
        "accent_color": "#38bdf8",
        "secondary_accent": "#818cf8",
        "is_dark": True,
    },
)
```

Theme APIs exported at package root (also usable in `camelCase` via `py_simplegui.themes` / `simplegui`):

- `get_theme(theme_key=None)`, `get_theme_keys()`, `list_themes()`, `register_theme(key, theme_spec)`
- `get_saved_theme(default="apple_dark")`, `save_theme(theme_key)`
- `get_semantic_colors(theme_key=None)`, `build_semantic_palette(...)`, `semantic_css_vars(...)`, `get_syntax_palette(theme_key=None)`
- `get_theme_fx(theme_key)`, `is_fx_theme(theme_key)`, `fx_css_vars(theme_or_key)`, `fx_root_attrs(theme_or_key, mode="full")`
- In `py_simplegui.themes`: `hex_to_rgb`, `rgb_to_hex`, `relative_luminance`, `contrast_ratio`, `is_color_bright`, `normalize_fx_mode`, `auto_short_theme_name`

---

## 2. System Utilities (`py_simplegui.system`)

Cross-platform OS helpers re-exported at top level (`from py_simplegui import ...`):

| Category | Functions | Notes |
| :--- | :--- | :--- |
| **Directories & Paths** | `home_dir()`, `desktop_dir()`, `downloads_dir()`, `documents_dir()`, `temp_dir()`, `demo_workspace_dir()`, `expand_path(raw_path)`, `get_app_state_dir(app_id)`, `get_system_places()` | `get_system_places()` returns Home/Desktop/Documents/Downloads/Temp with icons |
| **Atomic JSON Files** | `save_state_to_file(file_path, data)`, `load_state_from_file(file_path, default=None)` | Writes via temp file + `os.replace` so crashes never corrupt JSON |
| **Clipboard** | `copy_to_clipboard(text)`, `read_clipboard_text()`, `clear_clipboard()` | Uses `pbcopy`/`pbpaste` (macOS), `clip`/PowerShell (Windows), `wl-copy`/`xclip`/`xsel` (Linux) |
| **Launchers & Notifications** | `open_url(url)`, `open_path(target_path)`, `reveal_in_folder(target_path)`, `notify(title, message="")` | `open_url` allows `http://`, `https://`, `mailto:` only; `notify` sends macOS `osascript` / Linux `notify-send` alerts |
| **Displays & Env** | `get_displays()`, `get_primary_display()`, `get_env_info()` | Reads `webview.screens` when available with safe `1440x900` fallback |

---

## 3. Privacy & `SCREENSHOT_MODE=1`

When capturing screenshots or recording demos, enable screenshot redaction mode:

```bash
SCREENSHOT_MODE=1 python3 demos/01_fluent_form_demo.py
```

Or in browser-hosted mode, append `?demo=1` (or `?demo=true`) to the URL (also optionally `&theme=nord`).

When active (`is_screenshot_mode() == True`):

- `home_dir()` -> `"/Users/developer"`
- `temp_dir()` and `demo_workspace_dir()` -> `"/tmp/demo"`
- `get_env_info()` masks `username` (`"developer"`), `hostname` (`"studio-workstation"`), `ip` (`"192.168.1.100"`), and `platform_release` (`"15.0"`).
- `redact_system_info(text, force=False)` scrubs local home paths, usernames, hostnames, non-loopback IPv4 addresses, MAC addresses (`02:00:00:00:00:01`), and UUIDs.

---

## 4. Browser-Hosted Mode (`win.serve` & `SIMPLEGUI_BACKEND=browser`)

Every `py_simplegui` app can run inside any browser over HTTP + Server-Sent Events (SSE) with zero native `pywebview` dependency:

```python
from py_simplegui import create_window

win = create_window("Browser Hosted Studio", 960, 640, theme="apple_dark")
win.add_heading("Live in Your Browser", "Powered by BrowserHostServer + SSE")
win.add_button("Ping", lambda w: w.toast("Pushed live over SSE!"))

# Serves on http://127.0.0.1:8765/ (supports ?theme=nord and ?demo=1)
win.serve(host="127.0.0.1", port=8765, open_browser=True, block=True)
```

Or launch any normal `win.run()` script in browser mode from your terminal:

```bash
SIMPLEGUI_BACKEND=browser python3 my_app.py
```

### Multi-Session & Embedding API (`py_simplegui.host`)

- `BrowserHostServer(window, host="127.0.0.1", port=0)` — Routes: `/` (HTML), `/__sg_health` (`{"ok": true}`), `/__sg_events` (SSE push stream), `/__sg_rpc` (JSON IPC POST).
- `HostedHub(max_open=8)` & `HostedSession` — Manage multiple concurrent hosted windows keyed by session ID (`open`, `get`, `close`, `close_all`).
- `win.generate_html(hosted_mode=False)` — Returns the complete standalone HTML document if you want to inspect or embed it yourself.

---

## 5. Escape Hatches (`eval_js`, `add_script`, `add_html_view`)

- `win.eval_js(code)` — Executes JavaScript immediately in the running `pywebview` window or pushes over SSE in hosted mode.
- `win.add_script(script)` — Injects custom `<script>` into generated HTML (and runs immediately if already running).
- `win.add_html_view(id, html_body)` + `win.set_html(id, new_html)` — Custom HTML widgets when you need a layout or visualization not yet wrapped as a built-in `add_*` control.

---

## 6. Visual RAD Form Designer & CLI Commands

`py_simplegui` includes a built-in Visual RAD Form Designer (`py_simplegui/designer.py`) where you can pick controls, customize labels/IDs/themes, preview starter templates, and copy generated Python code.

```bash
# Installed console scripts (after `pip install -e .`):
py-simplegui designer
codecaine-file-manager

# Or invoke directly as a Python module:
python3 -m py_simplegui designer                 # Visual RAD Designer (native pywebview)
python3 -m py_simplegui designer --serve --port 8765 --theme nord
python3 -m py_simplegui demos --list             # List demos/
python3 -m py_simplegui demos --serve --port 8766
python3 -m py_simplegui run path/to/app.py       # Run any script
python3 -m py_simplegui themes --filter dracula  # Search 409 built-in themes
python3 -m py_simplegui init my_app.py           # Scaffold a starter app
python3 -m py_simplegui filemanager --browser    # Launch Codecaine File Manager in browser
python3 -m py_simplegui filemanager ls ~/Projects --json
```

---

## 7. Headless Testing with `pytest`

Because controls update `win.form_values_store`, `win.state_store`, and `_event_handlers` directly in Python, you can test layouts, HTML escaping, state binding, and callbacks headlessly without opening any window:

```python
from py_simplegui import create_window


def build_app():
    win = create_window("Test App", 720, 480, auto_save_state=False)
    win.add_text_input("Name", "Ada").id("txt_name").bind_state("user")
    win.add_button("Go", lambda w: w.set_text("lbl_out", f"Hi {w.get_text('txt_name')}"))
    win.add_label("lbl_out", "Idle")
    return win


def test_app_headless():
    win = build_app()
    assert "Ada" in win.generate_html(hosted_mode=True)
    win._dispatch_ipc("handleControlEventIPC", ["txt_name", "change", "Grace"])
    assert win.get_state("user") == "Grace"
```

Run the test suite included in this repository:

```bash
python3 -m pytest -v
```

*(Also see `scripts/sync_themes_from_bun.py` and `scripts/sync_fm_from_bun.py` if you ever sync updated theme/asset bundles from a sibling `bun_rad_studio` checkout.)*
