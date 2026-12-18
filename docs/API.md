# 📘 py_simplegui Complete API Reference

## 1. Window Creation & Lifecycle

```python
from py_simplegui import create_window, simplegui

win = create_window(
    title="Developer Studio",
    width=920,
    height=680,
    theme="apple_dark",
    padding=18,
    spacing=12,
    always_on_top=False,
    fullscreen=False,
    auto_save_state=True,
    app_id="my_studio",
)
```

- `win.run()` / `win.show()` — Opens the native `pywebview` desktop window (or starts browser mode when `SIMPLEGUI_BACKEND=browser`).
- `win.serve(host="127.0.0.1", port=0, open_browser=False, block=True)` — Serves the app over HTTP + SSE (`BrowserHostServer`).
- `win.set_theme(theme_key, persist=True)` — Live-updates CSS variables and color scheme with zero reload.
- `win.close()` / `win.quit()` — Stops timers, saves persisted form state (if enabled), and closes the window.

## 2. Layout Containers (`with` Context Managers & `begin_*`/`end_*`)

```python
with win.grid(cols=2, gap=16):
    with win.card("Left Card", "Subtitle"):
        with win.row():
            win.add_label("Name:")
            win.add_text_input("Ada").id("txt_name")
    with win.card("Right Card"):
        win.add_switch("Enabled", True).id("swt_on")

with win.tabs():
    with win.tab("Overview"):
        win.add_label("Tab 1 content")
    with win.tab("Logs"):
        win.add_console("con_out", 140)
```

## 3. Fluent Control Builder (`SimpleControlRef`)

All `win.add_*` methods return a `SimpleControlRef` supporting chained configuration and live DOM updates:

- `.id(str)`, `.at(x, y)`, `.size(w, h)`, `.width(w)`, `.height(h)`, `.expand_fill()`
- `.bg(color)`, `.color(color)`, `.font(size, color, weight)`, `.bold()`, `.italic()`, `.align()`, `.opacity()`, `.border()`, `.radius()`, `.shadow()`
- `.tooltip(hint)`, `.placeholder(ph)`, `.enabled(flag)`, `.disabled(flag)`, `.visible(flag)`, `.show()`, `.hide()`, `.focus()`, `.flash()`
- `.on_click(cb)`, `.on_double_click(cb)`, `.on_change(cb)`, `.on_enter(cb)`, `.on_right_click(cb)`, `.context_menu(items, cb)`, `.bind_state(key)`

Both `snake_case` (`on_click`) and `camelCase` (`onClick`) are supported across `SimpleWindow` and `SimpleControlRef`.

## 4. State, Form Values & Persistence

- `win.get_form_values()`, `win.clear_form()`, `win.set_all(dict)`, `win.get_all(ids)`
- `win.get_text(id)`, `win.set_text(id, s)`, `win.set_html(id, html)`, `win.get_bool(id)`, `win.set_bool(id, b)`, `win.get_int(id)`, `win.get_float(id)`, `win.increment(id, delta)`, `win.toggle_checked(id)`
- `win.set_state(key, val)`, `win.get_state(key)`, `win.on_state_change(key, cb)`, `win.bind_state(control_id, state_key)`
- `win.save_values_to_file(path)`, `win.load_values_from_file(path)`
- `win.save_app_form_state()`, `win.restore_app_form_state()`, `should_persist_control(spec)`

## 5. Dialogs, Toasts & File Pickers

- `win.info(title, msg)`, `win.warn(title, msg)`, `win.error(title, msg)`
- `win.ask(msg, title="Confirm", callback=None)` -> `bool`
- `win.prompt(msg, default="", title="Input", callback=None)` -> `str | None`
- `win.fire(opts, callback=None)` -> `DialogResult`
- `win.toast(title, timer=2600, icon="success")`
- `win.open_file(opts, cb)`, `win.open_files(opts, cb)`, `win.save_file(opts, cb)`, `win.open_folder(opts, cb)`

## 6. Privacy & `SCREENSHOT_MODE=1`

When `SCREENSHOT_MODE=1` (or `?demo=1` in hosted mode) is enabled, `home_dir()`, `temp_dir()`, `get_env_info()`, `get_system_places()`, and `redact_system_info()` mask local user names, home directories, hostnames, IPs, and MAC addresses with synthetic demo values.

## 7. Codecaine File Manager (`py_simplegui.filemanager`)

- `start_file_manager_server(port=0, host="127.0.0.1", context=None, start_path=None)` -> `FileManagerServer` (exposes `.url`, `.port`, `.token`, `.context`, `.stop()`).
- `create_file_manager_studio(...)` -> native `pywebview` / `--browser` / `--server` launcher with persistent window bounds (`file_manager_window.json`).
- `API_OPERATIONS` & `API_OPERATIONS_MAP`: all 492 File Manager JSON endpoints (`places`, `list`, `props`, `mkdir`, `newfile`, `newsqlite`, `rename`, `copy`, `move`, `trash*`, `zip`, `unzip`, `extract`, `bulkrename`, `search`, `find/*`, `watch/*`, `sd/*`, `code/*`, `dev/*`, `info/*`, `crypto/*`, `vault/*`, `secrets/*`, `db/*`, `ip/*`, `net/*`, `serve/*`, `tasks/*`, `sysinfo/*`, `themes/*`, `phonon/*`, `ollama/*`, `bionic/*`, `transcribe/*`, `kindle/*`).
- Special routes: `/api/terminal` (RFC 6455 WebSocket + interactive Unix `pty` shell), `/api/raw` (HTTP `206` Range streaming + Quick Look thumbnails + trash-read protection), `/api/upload-drop`, `/app/<slug>/*` (alternate-origin sandboxed mini-apps/games).
