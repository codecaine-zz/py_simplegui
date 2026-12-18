# 📘 py_simplegui API Quick Reference

For step-by-step tutorials and full examples, see the [Documentation Hub](README.md), [Getting Started](GETTING_STARTED.md), [Controls & Layouts](CONTROLS_AND_LAYOUTS.md), [State, Events & Dialogs](STATE_EVENTS_AND_DIALOGS.md), [Themes, System & Hosting](THEMES_SYSTEM_AND_HOSTING.md), and [Bun → Python Parity](BUN_TO_PYTHON_PARITY.md).

---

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
    responsive=True,
    effects="full",
    auto_save_state=True,
    app_id="my_studio",
    debug=False,
)
```

- `win.run()` / `win.show()` — Opens native `pywebview` desktop window (or starts browser mode when `SIMPLEGUI_BACKEND=browser`).
- `win.serve(host="127.0.0.1", port=0, open_browser=False, block=True)` — Serves over HTTP + SSE (`BrowserHostServer`).
- `win.set_theme(theme_key, persist=True)` / `win.cycle_theme(direction=1)` / `win.restore_saved_theme()` / `win.set_effects(mode)`.
- `win.set_title(title)`, `win.set_size(w, h)` / `win.resize(w, h)`, `win.set_always_on_top(flag)`, `win.toggle_fullscreen()`, `win.minimize()`.
- `win.on_lifecycle("close", cb)`, `win.close()` / `win.quit()`.

## 2. Layout Containers (`with` Context Managers & `begin_*` / `end_*`)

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

Every `win.add_*` returns a `SimpleControlRef`:

- **Identity & Layout:** `.id(str)`, `.control_id`, `.at(x, y)` / `.pos(x, y)`, `.size(w, h)`, `.width(w)`, `.height(h)`, `.expand_fill(bool)`, `.dock(side)`
- **Styling:** `.bg(color)` / `.background_color(color)`, `.color(color)` / `.font_color(color)`, `.font(size, color, weight)`, `.font_size(size)`, `.bold()`, `.italic()`, `.align()`, `.opacity()`, `.border()`, `.radius()`, `.shadow()`, `.style(**css_props)`
- **State & UX:** `.tooltip(hint)`, `.placeholder(ph)`, `.enabled(flag)`, `.disabled(flag)`, `.enable()`, `.disable()`, `.visible(flag)`, `.show()`, `.hide()`, `.read_only(flag)`, `.focus()`, `.flash()`, `.highlight(ms)`
- **Widget Helpers:** `.min()`, `.max()`, `.step()`, `.multi_select()`, `.checkbox_selection()`, `.closable()`, `.sortable()`, `.resizable()`, `.options(items)`, `.value(...)`, `.text(...)`, `.append_text()`, `.append_line()`, `.increment()`, `.toggle_checked()`, `.get_selected_items()`, `.get_selected_rows()`, `.open_modal()`, `.close_modal()`, `.expand_all()`, `.collapse_all()`
- **Events & Menus:** `.on_click(cb)`, `.on_double_click(cb)` / `.on_dbl_click(cb)`, `.on_right_click(cb)`, `.on_change(cb)`, `.on_enter(cb)`, `.on_hover(cb)`, `.on_hover_exit(cb)`, `.on_toggle(cb)`, `.on_selection_change(cb)`, `.on_command(cb)`, `.on_tab_close(cb)`, `.on_card_move(cb)`, `.context_menu(items, cb)`, `.bind_state(key)`

Both `snake_case` (`on_click`) and `camelCase` (`onClick`) are supported across `SimpleWindow`, `SimpleControlRef`, and `SimpleDialogs`. See [Controls & Layouts](CONTROLS_AND_LAYOUTS.md) for all 13 control categories and exact signatures.

## 4. State, Form Values & Persistence

- `win.get_form_values()`, `win.clear_form()`, `win.set_all(dict)`, `win.get_all(ids)`, `win.enable_controls(ids)`, `win.disable_controls(ids)`, `win.show_controls(ids)`, `win.hide_controls(ids)`
- `win.get_value(id)`, `win.set_value(id, val)`, `win.get_text(id)`, `win.set_text(id, s)`, `win.set_html(id, html)`, `win.get_bool(id)`, `win.set_bool(id, b)`, `win.get_int(id)`, `win.set_int(id, i)`, `win.get_float(id)`, `win.set_float(id, f)`, `win.increment(id, delta)`, `win.toggle_checked(id)`
- `win.set_state(key, val)`, `win.get_state(key)`, `win.get_state_or(key, default)`, typed `*_int` / `*_bool` / `*_float`, `win.on_state_change(key, cb)`, `win.bind_state(control_id, state_key)`
- `win.save_values_to_file(path)`, `win.load_values_from_file(path)`
- `win.save_app_state()`, `win.load_app_state()`, `win.save_app_form_state()`, `win.restore_app_form_state()`, `should_persist_control(spec)`

## 5. Dialogs, Toasts, Timers, File Pickers & DX Helpers

- `win.info(title, msg)`, `win.warn(title, msg)`, `win.error(title, msg)`, `win.show_alert(msg, title)`
- `win.ask(msg, title="Confirm", callback=None)` -> `bool`, `win.prompt(msg, default="", title="Input", callback=None)` -> `str | None`
- `win.input_dialog(input_type, title, opts, callback)`, `win.select_dialog(title, options, callback)`, `win.queue_dialogs(steps, callback)`
- `win.fire(opts, callback=None)` -> `DialogResult`, `win.dialogs.mixin(**defaults)`, `win.toast(title, timer=2600, icon=None)`, `win.show_loading(title, text)`, `win.close_dialog()`
- `win.open_file(opts, cb)`, `win.open_files(opts, cb)`, `win.save_file(opts, cb)`, `win.open_folder(opts, cb)`
- `win.add_timer(ms, cb)`, `win.remove_timer(id)`, `win.delay(ms, cb)`, `win.sleep(ms)`, `win.with_busy_state(ids, msg, fn)`
- `win.auto_form(...)`, `win.enable_undo_redo(...)`, `win.add_shortcut_help_modal(...)`, `win.add_health_pill(...)`
- **49 Enterprise & Extension Components:** `win.ui(...)`, `win.ui_call(...)`, `drawer`/`open_drawer`, `tour`/`start_tour`, `query_builder`, `node_graph`, `cron_builder`, `hex_viewer`, `gantt_timeline`, `image_cropper`, `mic_recorder`, etc.
- **Native Window & Headless Test Triggers:** `set_bounds`, `set_position`, `center`, `snap_to_edge`, `set_opacity`, `set_resizable`, `set_min_size`/`set_max_size`, `shake_window`, `trigger_click`, `trigger_change`, `trigger_enter`, `trigger_shortcut`.

## 6. Privacy & `SCREENSHOT_MODE=1`

When `SCREENSHOT_MODE=1` (or `?demo=1` in hosted mode) is enabled, `home_dir()`, `temp_dir()`, `demo_workspace_dir()`, `get_env_info()`, `get_system_places()`, and `redact_system_info()` mask local user names, home directories, hostnames, IPs, MACs, and UUIDs with synthetic demo values.

## 7. Codecaine File Manager (`py_simplegui.filemanager`)

- `start_file_manager_server(port=0, host="127.0.0.1", context=None, start_path=None)` -> `FileManagerServer` (exposes `.url`, `.port`, `.token`, `.context`, `.stop()`).
- `create_file_manager_studio(...)` -> native `pywebview` / `--browser` / `--server` launcher with persistent window bounds (`file_manager_window.json`).
- `API_OPERATIONS` & `API_OPERATIONS_MAP`: all 492 File Manager JSON endpoints (`places`, `list`, `props`, `mkdir`, `newfile`, `newsqlite`, `rename`, `copy`, `move`, `trash*`, `zip`, `unzip`, `extract`, `bulkrename`, `search`, `find/*`, `watch/*`, `sd/*`, `code/*`, `dev/*`, `info/*`, `crypto/*`, `vault/*`, `secrets/*`, `db/*`, `ip/*`, `net/*`, `serve/*`, `tasks/*`, `sysinfo/*`, `themes/*`, `phonon/*`, `ollama/*`, `bionic/*`, `transcribe/*`, `kindle/*`).
- Special routes: `/api/terminal` (RFC 6455 WebSocket + interactive Unix `pty` shell), `/api/raw` (HTTP `206` Range streaming + Quick Look thumbnails + trash-read protection), `/api/upload-drop`, `/app/<slug>/*` (alternate-origin sandboxed mini-apps/games).
