# 🔄 Bun SimpleGUI → `py_simplegui` Parity & Migration Guide

`py_simplegui` is a complete, pure-Python port of [`bun_rad_studio`](https://github.com/codecaine-zz/bun_rad_studio)'s SimpleGUI framework — with zero Bun/Node runtime required. This guide gives you a fast translation table and full parity breakdown across windows, layouts, controls, all **49 enterprise/extension components**, **28 mid-tier controls**, OS utilities, and headless test triggers.

---

## 1. Quick Syntax Translation (TypeScript → Python)

| Concept | Bun (`bun_rad_studio`) | Python (`py_simplegui`) |
| :--- | :--- | :--- |
| Import | `import { createWindow, simplegui } from "./src/simplegui";` | `from py_simplegui import create_window, simplegui` *(or `import simplegui`)* |
| Create Window | `const win = createWindow("Title", 900, 640, { theme: "apple_dark" });` | `win = create_window("Title", 900, 640, theme="apple_dark")` *(or `createWindow(...)`)* |
| Method Naming | `camelCase` or `snake_case` | **Both work!** `snake_case` native + automatic `camelCase` via `__getattr__` |
| Containers | `win.card("Title", () => { win.row(() => { ... }); });` | `with win.card("Title"):` / `with win.row():` *(or `begin_*()`/`end_*()`)* |
| Tabs Container | `win.beginTabs()` / `win.beginTab("A")` | `with win.tabs():` + `with win.tab("A"):` *(or `begin_tabs()`/`begin_tab()`)* |
| Enterprise UI | `win.ui("drawer", { title: "Menu" })` / `win.drawer("Menu")` | `win.ui("drawer", {"title": "Menu"})` / `win.drawer("Menu")` *(or `win.add_drawer(...)`)* |
| Callbacks | `(w, val) => w.toast(val)` | `lambda w, val: w.toast(val)` *(or `def on_click(w, val): ...`)* |
| Async Launch | `if (import.meta.main) await win.run();` | `if __name__ == "__main__": win.run()` |
| Browser Mode | `win.serve({ port: 8765 })` | `win.serve(port=8765, open_browser=True)` or `SIMPLEGUI_BACKEND=browser` |

> **Callback note:** Single-line `lambda w: ...` handlers are expressions; use a standard `def handler(w, val):` function whenever a handler needs multiple statements.

---

## 2. Window & Native Lifecycle Parity

| Capability | Status | Python Notes |
| :--- | :--- | :--- |
| `createWindow` / `newSimpleWindow` / `newWindow` | **Full** | Plus `create_window` / `new_window` / `new_simple_window` |
| `setTitle`, `getTitle`, `setAppId`, `getAppId` | **Full** | Live `pywebview` title + `document.title` update |
| `setTheme`, `cycleTheme`, `restoreSavedTheme`, `followSystemTheme`, `toggleWindowTheme`, `setDarkTheme`, `isDarkTheme` | **Full** | **409 built-in themes** synced from `bun_rad_studio` (317 dark, 92 light, 187 FX) |
| `setEffects` | **Full** | `"full"`, `"reduced"`, `"off"` |
| `setAlwaysOnTop`, `toggleFullscreen`, `setFullscreen`, `minimize`, `maximize`, `unmaximize` / `restore` | **Full** | Delegates to `pywebview` window + stores state |
| `setSize` / `resize`, `setPosition` / `getPosition`, `setBounds` / `getBounds`, `center` / `centerWindow`, `snapToEdge` | **Full** | Uses primary display work area (`get_primary_display`) for `center` & `snap_to_edge` |
| `setResizable`, `setMinSize`, `setMaxSize`, `setFixedSize`, `setAspectRatio`, `setTitlebarVisible`, `hideWindow`, `showWindow`, `focusWindow` | **Full** | Applied at `pywebview.create_window(...)` startup and via window handles |
| `setOpacity`, `setIgnoresMouseEvents`, `setBackgroundColor`, `setFontColor`, `shakeWindow` / `triggerShake` | **Full** | Live DOM/CSS animation & style sync |
| `setVibrancy`, `setBackgroundBlur`, `setCornerRadius`, `setHasShadow`, `setClosable`, `setMinimizable`, `setMaximizable`, `setMovable`, `setMovableByWindowBackground`, `addTrayIcon` | **Stored / Platform-Dependent** | Recorded cleanly on `SimpleWindow`; visual native chrome effects depend on OS/`pywebview` backend capabilities |
| `singleInstance` | **Full** | Cross-platform advisory file lock via `request_single_instance_lock` |
| `serve`, `generateHtml` / `toHtml`, `evalJs`, `addScript` | **Full** | HTTP + SSE via `BrowserHostServer` / `HostedHub` / `HostedSession` |
| `close` / `quit` / `exitApp`, `onClose` / `onLifecycle("close", cb)` | **Full** | Cleans timers, watchers, single-instance locks, pending dialogs, and auto-saved state |

---

## 3. Layout & Container Parity

| Bun SimpleGUI | Status | Python Equivalent |
| :--- | :--- | :--- |
| `beginRow` / `endRow` / `row` | **Full** | `with win.row():` or `begin_row()`/`end_row()` |
| `beginFlex` / `endFlex` / `flex` / `beginFlexBox` / `endFlexBox` | **Alias** | Maps cleanly to `begin_row` / `end_row` / `row` |
| `beginCard` / `endCard` / `card` | **Full** | `with win.card(title, subtitle):` or `begin_card()`/`end_card()` |
| `beginGroupBox` / `endGroupBox` / `groupBox` | **Alias** | Maps cleanly to `begin_card` / `end_card` / `card` |
| `beginGrid` / `endGrid` / `grid` | **Full** | `with win.grid(cols=2, gap=16):` or `begin_grid()`/`end_grid()` |
| `beginTabs` / `beginTab` / `endTab` / `endTabs` / `tabs` / `tab` | **Full** | `with win.tabs():` + `with win.tab(title):` |
| `addSpacer` / `addSpace` | **Full** | Maps to `add_vertical_spacer` (plus `add_horizontal_spacer`) |
| `addAccordionGroup` | **Full** | Built-in interactive expandable accordion group (`add_accordion_group`) |

---

## 4. Controls, 49 Enterprise/Pack Widgets & 28 Mid-Tier Controls

### 4.1 All 49 Enterprise & Extension Pack Components (`win.ui` / `win.ui_call`)

Synced directly from Bun's `UI_CLIENT_HTML` bundle and lazily injected **only** when a window renders a `data-sgu` component (so plain windows stay lightweight). Both short names (`win.drawer(...)`) and `add_*` names (`win.add_drawer(...)`) plus `camelCase` work:

- **33 Enterprise Components (`simplegui_components.ts`):**
  `skeleton`, `paper`, `empty_state`, `result`, `app_bar`, `bottom_nav`, `fab`, `speed_dial`, `back_to_top`, `drawer`, `backdrop`, `popover`, `popconfirm`, `tour`, `autocomplete`, `cascader`, `tree_select`, `mentions`, `signature_pad`, `rich_text`, `avatar_group`, `descriptions`, `statistic`, `countdown`, `watermark`, `masonry`, `image_compare`, `marquee`, `typography`, `chips`, `virtual_list`, `anchor`, `scroll_progress` *(plus `copy_button` and `loading_button` natively in `window.py`)*.
- **AI/Dev Pack (`simplegui_pack_ai_dev.ts`):**
  `query_builder` (`filter_builder`), `node_graph` (`flow_canvas`), `cron_builder` (`schedule_picker`), `hex_viewer` (`byte_inspector`), plus native `add_chat_thread`, `add_prompt_composer`, `add_log_viewer`.
- **Grid/Viz Pack (`simplegui_pack_grid_viz.ts`):**
  `gantt_timeline` (`gantt_chart`), `image_cropper`, `mic_recorder` (`audio_recorder`), plus native `add_qr_code`, `add_unit_input`, `add_table` (`add_spreadsheet_grid`), `add_chart` (`add_multi_series_chart`).
- **Runtime `ui_call` Helpers:**
  `open_drawer`, `close_drawer`, `toggle_drawer`, `show_backdrop`, `hide_backdrop`, `start_tour`, `stop_tour`, `set_node_graph_status`, `set_pin_code_value`, `get_pin_code_value`, `set_pagination_page`, `set_badge_count`, `set_breadcrumbs`.

### 4.2 All 28 Mid-Tier Controls (Safe HTML + `sgEmit`)

- `add_audio_waveform`
- `add_browser_view`
- `add_calendar_view`
- `add_carousel` / `add_slideshow`
- `add_command_palette` / `add_quick_open`
- `add_date_time_picker` / `add_date_range_picker`
- `add_drop_zone` / `add_form_drop_zone`
- `add_dropdown_menu` / `add_popup_menu`
- `add_env_vars`
- `add_filter_chips`
- `add_hotkey_badge`
- `add_http_request_card`
- `add_image_gallery`
- `add_knob`
- `add_masked_input`
- `add_media_player`
- `add_shortcut_recorder`
- `add_sidebar`
- `add_split_pane` / `add_splitter`
- `add_star_rating` / `add_rating`
- `add_feedback_mood`
- `add_tag_input` / `add_token_field` / `add_tag_input_field` / `add_tag_cloud`
- `add_timeline` + `add_timeline_item`
- `add_transfer_list`
- `add_user_profile_card` / `add_avatar_card`
- `add_accordion_group`
- `add_modal` / `add_modal_dialog`

### 4.3 Common Bun Control & Convenience Aliases

| Bun Method | Python Equivalent / Alias |
| :--- | :--- |
| `addTextField` | `add_text_field` -> `add_text_input` |
| `addSelect` / `addComboBox` / `addPullDown` | `add_select` / `add_combo_box` / `add_pull_down` -> `add_dropdown` |
| `addToggle` | `add_toggle` -> `add_switch` |
| `addProgress` / `addProgressIndicator` | `add_progress` / `add_progress_indicator` |
| `addNumberInput` / `addLevelIndicator` | `add_number_input` / `add_level_indicator` |
| `addMarkdown` / `addCodeBlock` | `add_markdown` / `add_code_block` |
| `addRadialGauge` / `addKpiCard` / `addMetricCard` | `add_radial_gauge` / `add_kpi_card` / `add_metric_card` |
| `addStatusIndicator` / `addCountBadge` | `add_status_indicator` / `add_count_badge` |
| `addColorPicker` / `addColorGrid` | `add_color_picker` / `add_color_grid` |
| `addMultiListBox` / `addTreeGrid` / `addFilePathBar` | `add_multi_list_box` / `add_tree_grid` / `add_file_path_bar` |
| `addW3AnimatedInput`, `addW3Badge`, ..., `addW3Tooltip` | Full `add_w3_*` family supported |
| `setChecked`, `setManyTexts`, `setManyChecked`, `setManyEnabled`, `setManyVisibility`, `setManyErrors`, `setManyPlaceholders`, `setManyTooltips` | Full batch update & `validate_form(rules)` support |
| `exportTableCsv`, `exportTableJson`, `getTableHeaders`, `getTableRows`, `getTableObjects`, `bindMasterDetail`, `bindTabViews`, `bindTableFilter` | Full table inspection, CSV/JSON export & reactive view bindings |
| `SimpleControlRef`: `.hover()`, `.bindDetail()`, `.bindViews()`, `.filterTable()`, `.on()`, `.checked()`, `.setChecked()`, `.isChecked()`, `.isEnabled()`, `.isVisible()`, `.toggleEnabled()`, `.toggleVisible()`, `.setHtml()`, `.html()`, `.clear()`, `.cursor()`, `.triggerClick()`, `.triggerChange()`, `.triggerEnter()` | **Full** |

---

## 5. System Utilities (`py_simplegui.system` & `simplegui`)

Every Bun `simplegui_system.ts` capability is ported in Python:

- **Directories & Places:** `home_dir`, `desktop_dir`, `downloads_dir`, `documents_dir`, `temp_dir`, `demo_workspace_dir`, `expand_path`, `get_app_state_dir`, `get_system_places`
- **Atomic JSON Files:** `save_state_to_file`, `load_state_from_file`, `write_file_atomic`
- **Clipboard (`clipboard.*`):** `copy_to_clipboard`, `read_clipboard_text`, `clear_clipboard`, `write_clipboard_image`, `read_clipboard_image`
- **Launchers & Trash:** `open_url`, `open_path`, `reveal_in_folder`, `open_in_terminal`, `open_in_editor`, `move_to_trash` (`trash_item`)
- **Keychain (`secrets.*`):** `is_keychain_available`, `get_secret`, `set_secret`, `delete_secret` *(backed by macOS `security` / Linux `secret-tool`; returns `False`/`None` when no CLI store is available — never writes secrets in plaintext)*
- **Watchers, Appearance & Power:** `watch_path`, `get_system_appearance`, `watch_system_appearance`, `request_single_instance_lock`, `prevent_sleep`, `set_dock_badge`, `notify`, `get_displays`, `get_primary_display`, `get_env_info`, `is_screenshot_mode`, `redact_system_info`
- **Standalone File Pickers:** `pick_file`, `pick_files`, `pick_folder`, `save_file_dialog`

---

## 6. Headless Test Triggers

Bun-style test simulation helpers now work directly on both `SimpleWindow` and `SimpleControlRef`:

```python
from py_simplegui import create_window

win = create_window("Test", 640, 420, auto_save_state=False)
win.add_text_input("Name").id("txt_name").on_enter(lambda w, v: w.set_text("lbl_out", f"Hi {v}"))
win.add_label("lbl_out", "Idle")

win.trigger_change("txt_name", "Alex")
win.trigger_enter("txt_name", "Alex")
assert win.get_text("lbl_out") == "Hi Alex"
```

---

## 7. Side-by-Side Migration Example

**Bun SimpleGUI (`TypeScript`):**

```typescript
import { createWindow } from "./src/simplegui";

const win = createWindow("Quick Notes", 760, 480, { theme: "nord" });
win.drawer("Folders", { id: "drwFolders", items: ["Inbox", "Archive"] });
win.card("Note Editor", () => {
  win.addTextField("Title...").id("txtTitle");
  win.addTextarea("Write note...").id("txtBody");
  win.row(() => {
    win.addButton("Menu", (w) => w.openDrawer("drwFolders"));
    win.addButton("Save", (w) => {
      w.toast(`Saved: ${w.getText("txtTitle")}`, "success");
    }).bg("#0284c7").bold();
  });
});
if (import.meta.main) await win.run();
```

**`py_simplegui` (`Python`):**

```python
from py_simplegui import create_window

win = create_window("Quick Notes", 760, 480, theme="nord")
win.drawer("Folders", id="drwFolders", items=["Inbox", "Archive"])
with win.card("Note Editor"):
    win.add_text_field("Title...").id("txtTitle")
    win.add_textarea("Write note...").id("txtBody")
    with win.row():
        win.add_button("Menu", lambda w: w.open_drawer("drwFolders"))
        win.add_button(
            "Save",
            lambda w: w.toast(f"Saved: {w.get_text('txtTitle')}", icon="success"),
        ).bg("#0284c7").bold()

if __name__ == "__main__":
    win.run()
```
