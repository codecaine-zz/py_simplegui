# ⚡ State, Events, Dialogs, Timers & DX Helpers

This guide explains how to read/write controls, manage reactive state, persist user forms to disk safely, handle mouse/keyboard/menu events, display SweetAlert2-style dialogs and file pickers, run background timers, and use built-in DX productivity helpers.

---

## 1. Typed Control Accessors

Read and update any control by its `.id("...")` — both before launch and live while running:

| Method | Signature | Behavior |
| :--- | :--- | :--- |
| `get_value` / `set_value` | `win.get_value(cid)` / `win.set_value(cid, val)` | Reads/writes raw value (syncs `checked` for switches/checkboxes + bound state keys) |
| `get_text` / `set_text` | `win.get_text(cid)` / `win.set_text(cid, text)` | Safe plain-text update (HTML-escaped in DOM via `textContent`; updates both `text` and `value` on inputs) |
| `set_html` | `win.set_html(cid, html_str)` | Updates `innerHTML` of an `add_html_view` or display container |
| `get_bool` / `set_bool` | `win.get_bool(cid)` / `win.set_bool(cid, flag)` | Interprets `"true"`, `"1"`, `"yes"`, `"on"`, `True`, `1` as `True` |
| `get_int` / `set_int` | `win.get_int(cid, default=0)` / `win.set_int(cid, val)` | Safely parses `int` with fallback default |
| `get_float` / `set_float` | `win.get_float(cid, default=0.0)` / `win.set_float(cid, val)` | Safely parses `float` with fallback default |
| `increment` | `win.increment(cid, delta=1)` | Adds `delta` numerically (preserving `int` when possible) and returns new value |
| `toggle_checked` | `win.toggle_checked(cid)` | Flips boolean value and returns the new `bool` |

> **Security note:** Use `win.set_text(...)` for untrusted user strings — it assigns `textContent` safely. Reserve `win.set_html(...)` for trusted HTML markup inside `add_html_view(...)`.

---

## 2. Bulk Form Operations & File Persistence

- `win.get_form_values()` -> `dict[str, Any]` — Returns a shallow copy of all tracked control values.
- `win.clear_form()` — Resets controls (`False` for booleans, `""` for strings).
- `win.set_all(values_dict)` — Updates multiple controls at once (`win.set_all({"txt_host": "localhost", "num_port": 8080})`).
- `win.get_all(ids_list)` -> `dict[str, Any]` — Reads a subset of IDs (`win.get_all(["txt_host", "num_port"])`).
- `win.enable_controls(ids)` / `win.disable_controls(ids)` — Bulk enable/disable controls.
- `win.show_controls(ids)` / `win.hide_controls(ids)` — Bulk show/hide controls.
- `win.save_values_to_file(file_path)` / `win.load_values_from_file(file_path)` — Save/load form values cleanly to a custom JSON path.

---

## 3. Reactive State Store & Two-Way Binding

`win.state_store` is a key-value store separate from widget IDs that triggers listeners whenever a key changes:

```python
win.set_state_int("retries", 3)
win.on_state_change("retries", lambda w, val: w.set_text("lbl_retry", f"Retries: {val}"))

# Two-way link between control "txt_user" and state key "username"
win.add_text_input("Username").id("txt_user").bind_state("username")
# Or: win.bind_state("txt_user", "username")  (aliases: bind_control, bind_value)
```

- When Python calls `win.set_state("username", "Alex")`, `"txt_user"` updates automatically in Python and live DOM.
- When the user types in `"txt_user"`, `win.state_store["username"]` updates and fires any `on_state_change("username", ...)` listeners!

**Full state API:**

- `set_state(key, value)`, `get_state(key)`, `get_state_or(key, default)`
- `set_state_int` / `get_state_int` / `get_state_int_or`
- `set_state_bool` / `get_state_bool` / `get_state_bool_or`
- `set_state_float` / `get_state_float` / `get_state_float_or`
- `has_state(key)`, `remove_state(key)`, `clear_state()`
- `toggle_state_bool(key)` -> `bool`, `increment_state_int(key, delta=1)` -> `int`
- `on_state_change(key, callback)`

---

## 4. Automatic & Manual OS State Persistence

By default, `create_window(..., auto_save_state=True)` restores saved state before launching (`win.run()` / `win.serve()`) and saves atomically when the window closes.

### App ID & OS State Directory

Each app stores JSON files inside `get_app_state_dir(app_id)`:

- **Override env var:** `$SIMPLEGUI_STATE_DIR/<app_id>`
- **macOS:** `~/Library/Application Support/simplegui/<app_id>`
- **Windows:** `%LOCALAPPDATA%\simplegui\<app_id>`
- **Linux:** `$XDG_STATE_HOME/simplegui/<app_id>` (defaults to `~/.local/state/simplegui/<app_id>`)

If `app_id` is omitted, `win.get_app_id()` slugs the window title. Set an explicit stable ID with `create_window(..., app_id="my_studio")` or `win.set_app_id("my_studio")`.

### Persistence Methods

- **Auto-save switch:** `win.enable_auto_save()`, `win.disable_auto_save()`
- **Key-value state (`state.json`):** `save_app_state(app_id=None)`, `save_app_state_or(...)`, `has_saved_app_state(...)`, `load_app_state(...)`, `clear_app_state(...)`
- **Combined window + theme + state + form values (`form_state.json`):** `save_app_form_state(...)`, `save_app_form_state_or(...)`, `restore_app_form_state(...)`, `clear_app_form_state(...)`

### Intelligent Privacy Filtering (`should_persist_control`)

`save_app_form_state()` checks `should_persist_control(spec)` before writing each control to `form_state.json`:

1. Explicit `persist=False` (or `opts={"persist": False}`) always excludes; explicit `persist=True` always includes.
2. Automatically **excludes** password inputs (`password_input`, `password`, `form_password`), buttons/labels/headings/dividers, tables, charts, progress bars, and `console` / `terminal_view` / `log_viewer`.
3. Automatically **excludes** control IDs starting with `btn_`, `lbl_`, `hdg_`, `div_`, `sep_`, or containing sensitive/log keywords (`password`, `passwd`, `secret`, `token`, `api_key`, `apikey`, `pin`, `output`, `stdout`, `stderr`, `console`, `log`, `terminal`).

---

## 5. Events, Keyboard Shortcuts & Lifecycle

Attach events fluently on `SimpleControlRef` (or directly on `win` by `control_id`):

| Event | On `SimpleControlRef` | On `SimpleWindow` | Notes |
| :--- | :--- | :--- | :--- |
| Click | `.on_click(cb)` | `win.on_click(cid, cb)` / `bind_click` | Also triggers on Table row clicks, ButtonGroup, Toolbar, MenuBar |
| Double Click | `.on_double_click(cb)` / `.on_dbl_click(cb)` | `win.on_double_click(cid, cb)` / `on_dbl_click` | Great for ListBox / Table row auto-launch |
| Right Click | `.on_right_click(cb)` | `win.on_right_click(cid, cb)` / `bind_right_click` | Also receives chosen item from `.context_menu(...)` |
| Change | `.on_change(cb)` / `.on_toggle(cb)` | `win.on_change(cid, cb)` / `bind_change` | Fires on live typing/toggle/select and syncs `form_values_store` |
| Enter Key | `.on_enter(cb)` | `win.on_enter(cid, cb)` / `bind_enter` | Fires when Enter is pressed inside `<input>` |
| Hover | `.on_hover(cb)`, `.on_hover_exit(cb)` | `win.on_hover(cid, cb)`, `win.on_hover_exit(cid, cb)` | Pointer enter/leave |
| Selection | `.on_selection_change(cb)` | `win.on_selection_change(cid, cb)` | Selection updates |
| Tab / Card | `.on_tab_close(cb)`, `.on_card_move(cb)` | — | Tab close and Kanban card move |

### Keyboard Shortcuts (`on_shortcut`)

Register global window hotkeys with `win.on_shortcut(chord, handler)` (alias `bind_shortcut`):

```python
win.on_shortcut("ctrl+s", lambda w: w.toast("Saved!", icon="success"))
win.on_shortcut("cmd+s", lambda w: w.toast("Saved on macOS!", icon="success"))
win.on_shortcut("ctrl+shift+k", lambda w, chord: w.info("Pressed", chord))
```

- `"cmd+..."` is automatically normalized to `"meta+..."`.
- Modifier order built by the client runtime is `ctrl+alt+shift+meta+<key>` (lowercase; Space is `"space"`, Escape is `"escape"`).

### Lifecycle Hook

- `win.on_lifecycle("close", handler)` — Runs cleanly when the window is closing (after timers stop and state auto-saves).

---

## 6. Menus, Toolbars & Context Menus

```python
win.add_menu_bar(
    "menu_main",
    [
        {"label": "File", "items": ["New", "Open...", "---", "Quit"]},
        {"label": "Help", "items": ["Shortcuts", "About"]},
    ],
    on_click=lambda w, item: w.toast(f"Menu: {item}"),
)

win.add_toolbar(
    "tb_main",
    ["New", "Save", "Export"],
    on_click=lambda w, item: w.set_status(f"Toolbar action: {item}"),
)

# Per-control right-click context menu
win.add_table("tbl_files", ["Name", "Size"], [["notes.md", "4 KB"]]).context_menu(
    ["Open", "Reveal", "---", "Delete"],
    on_select=lambda w, choice: w.toast(f"Context action: {choice}"),
)

# Window-wide right-click fallback context menu
win.set_global_context_menu(["Refresh", "Toggle Theme", "About"])
win.on_global_context_menu(lambda w, action: w.toast(f"Global menu: {action}"))
```

---

## 7. SweetAlert2-Style Dialogs, Toasts & File Pickers

All dialogs render cleanly using the native HTML `<dialog>` element (top layer, Escape/Enter handling, focus trap) themed to match your window!

### Quick Helpers

- `win.info(title, message="", callback=None)` -> `DialogResult`
- `win.warn(title, message="", callback=None)` -> `DialogResult`
- `win.error(title, message="", callback=None)` -> `DialogResult`
- `win.show_alert(message, title="Notice", callback=None)` -> `DialogResult`
- `win.ask(message, title="Confirm", callback=None)` -> `bool` (`alias: win.confirm`)
- `win.prompt(message, default="", title="Input", callback=None)` -> `str | None` (`alias: win.show_prompt`)
- `win.input_dialog(input_type="text", title="Enter Value", opts=None, callback=None)` — Supports `"text"`, `"textarea"`, `"password"`, `"email"`, `"number"`, `"date"`, `"select"`, `"radio"`, `"checkbox"`, plus `"validate"` (`"required"`, `"email"`, `"url"`, `"number"`, `"integer"`, or dict with `minLength`/`maxLength`/`min`/`max`/`pattern`)
- `win.select_dialog(title, options, callback=None)` — Quick select dropdown dialog
- `win.queue_dialogs(steps, callback=None)` — Runs a sequential wizard of `fire` option dicts
- `win.toast(title_or_opts, timer=2600, icon=None)` — Non-blocking corner notification (`"top-end"`, `"top-start"`, `"top"`, `"bottom-end"`, `"bottom-start"`, `"bottom"`)
- `win.show_loading(title="Loading...", text="")` + `win.close_dialog()` — Spinner modal controlled from code

### Full `win.fire(...)` & Reusable Mixins

`win.fire(opts, callback=None)` returns a `DialogResult` (`is_confirmed`/`isConfirmed`, `is_denied`/`isDenied`, `is_dismissed`/`isDismissed`, `value`, `dismiss`):

```python
def confirm_delete(w):
    w.fire(
        {
            "title": "Delete workspace?",
            "text": "This cannot be undone.",
            "icon": "warning",
            "showCancelButton": True,
            "showDenyButton": True,
            "confirmButtonText": "Delete",
            "denyButtonText": "Archive instead",
            "cancelButtonText": "Cancel",
        },
        callback=lambda win, res: win.toast("Deleted!" if res.isConfirmed else f"Choice: {res.dismiss or res.isDenied}"),
    )

# Reusable defaults via mixin:
toast_ok = win.dialogs.mixin(toast=True, position="bottom-end", timer=2000, icon="success")
toast_ok.fire("Settings saved")
```

> **Important Threading Rule for Blocking vs `callback=`:**
> In native `pywebview` callbacks (which run on or block the UI thread), pass `callback=...` to `ask`, `prompt`, `fire`, and file pickers so you never block the UI event loop. When you call `ask()` / `prompt()` from a **background thread** (such as inside `win.with_busy_state(...)` or `threading.Thread`), `SimpleDialogs` safely blocks via `threading.Event` and returns the user's answer directly (and `ask_async` / `prompt_async` on `win.dialogs` await via `asyncio.to_thread`).

### File & Folder Pickers

- `win.open_file(opts=None, callback=None)` -> `str | None`
- `win.open_files(opts=None, callback=None)` -> `list[str]`
- `win.save_file(opts=None, callback=None)` -> `str | None`
- `win.open_folder(opts=None, callback=None)` -> `str | None`

In native desktop mode (`pywebview`), these open the real OS file dialog (unless `opts={"native": "never"}`); in browser-hosted mode, they automatically open an in-window `<dialog>` picker!

---

## 8. Timers, Delays & Busy States

```python
# Repeating timer (runs on background daemon thread while window is running)
tid = win.add_timer(1000, lambda w: w.set_text("lbl_clock", "Tick"))
win.remove_timer(tid)

# One-shot non-blocking delay
win.delay(1500, lambda w: w.toast("1.5s elapsed"))

# Run long work off the UI thread while disabling controls and updating status
def run_export(w, done):
    w.sleep(800)  # Safe inside background worker
    done("Export finished!")

win.with_busy_state(["btn_export", "btn_clear"], "Exporting...", run_export)
```

---

## 9. DX Helpers & Pure-Python RAD Utilities (`py_simplegui.dx_helpers`)

One-line studio productivity tools built into `SimpleWindow`:

- **`win.auto_form(schema, on_submit=None, submit_label="Submit", card_title=None)`** (`alias: build_auto_form`): Generates a full labeled form + submit button from a declarative dict (shipped presets: `AUTOFORM_PRESETS["user_profile"]`, `AUTOFORM_PRESETS["server_config"]`).
- **`win.enable_undo_redo(max_history=50)`**: Returns `UndoRedoController` (`capture()`, `can_undo()`, `can_redo()`, `undo()`, `redo()`) and automatically binds `ctrl+z`/`meta+z` (undo) and `ctrl+shift+z`/`meta+shift+z` (redo).
- **`win.add_shortcut_help_modal(button_text="⌨️ Shortcuts")`**: Adds a button that opens a formatted modal listing all registered shortcuts.
- **`win.add_health_pill(control_id, check_fn, interval_ms=5000)`**: Adds a self-updating status badge driven by `check_fn() -> bool | tuple[bool, str]`.

Additional pure-Python utilities importable from `py_simplegui`:

- **`convert_unit_value(value, from_unit, to_unit, category=None)`** + `UNIT_PRESETS` (`length`, `mass`, `data`, `time`)
- **`compile_query_predicate(query)`** & **`compile_query_sql(query, dialect="sqlite")`** (supports `"sqlite"` `?` and `"postgresql"` `$1` placeholders, `and`/`or` nesting, `eq`/`ne`/`gt`/`gte`/`lt`/`lte`/`contains`)
- **`describe_cron(expr)`**, **`get_next_cron_runs(expr, count=5)`**, `CRON_PRESETS`
- **`encode_qr_matrix(text, size=21)`**, **`encode_qr_svg(text, pixel_size=140)`**
- **`NODE_GRAPH_PRESETS`** (preset graph structures)
