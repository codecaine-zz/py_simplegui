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
| `setTitle`, `getTitle`, `setAppId`, `getAppId`, `getSubtitle` | **Full** | Live `pywebview` title + `document.title` update |
| `setTheme`, `applyTheme`, `cycleTheme`, `restoreSavedTheme`, `followSystemTheme`, `toggleWindowTheme`, `setDarkTheme`, `isDarkTheme` | **Full** | **409 built-in themes** synced from `bun_rad_studio` (317 dark, 92 light, 187 FX) |
| `setEffects` | **Full** | `"full"`, `"reduced"`, `"off"` |
| `setAlwaysOnTop`, `toggleFullscreen`, `setFullscreen`, `minimize`, `maximize`, `unmaximize` / `restore` | **Full** | Delegates to `pywebview` window + stores state |
| `setSize` / `resize`, `setSizePreset`, `setPosition` / `getPosition`, `setPositionPreset` / `alignWindow`, `setBounds` / `getBounds`, `center` / `centerWindow`, `snapToEdge` | **Full** | Uses primary display work area (`get_primary_display`) for `center`, `snap_to_edge`, and position presets (`"top-left"`, `"center"`, etc.) |
| `setResizable`, `setMinSize`, `setMaxSize`, `setFixedSize`, `makeFixedDialog`, `makeFrameless`, `makeSplashScreen`, `makeUtilityPanel`, `setAspectRatio`, `resetAspectRatio`, `setTitlebarVisible`, `setTitleVisible`, `hideWindow`, `showWindow`, `focusWindow` | **Full** | Applied at `pywebview.create_window(...)` startup and via window handles |
| `setOpacity`, `setIgnoresMouseEvents`, `setBackgroundColor`, `setFontColor`, `shakeWindow` / `flashAndShake`, `flashControls`, `highlightControls`, `bounceDockIcon` | **Full** | Live DOM/CSS animation & style sync |
| Window Getters (`getWidth`, `getHeight`, `getX`, `getY`, `getFrame`, `getAvailableWidth`, `getPadding`, `getSpacing`, `getOpacity`, `getCursor`, `getWebview`, `isFullscreen`, `isMaximized`, `isMinimized`, `isVisible`, `isActive`, `isTitleVisible`, `isTitlebarVisible`, etc.) | **Full** | Direct state inspection on `SimpleWindow` |
| `setVibrancy`, `setBackgroundBlur`, `setCornerRadius`, `setHasShadow`, `setClosable`, `setMinimizable`, `setMaximizable`, `setMovable`, `setMovableByWindowBackground`, `addTrayIcon` | **Stored / Platform-Dependent** | Recorded cleanly on `SimpleWindow`; visual native chrome effects depend on OS/`pywebview` backend capabilities |
| `singleInstance` | **Full** | Cross-platform advisory file lock via `request_single_instance_lock` |
| `serve`, `hostInBrowser`, `isHostedInBrowser`, `generateHtml` / `toHtml`, `evalJs` / `eval`, `addScript` | **Full** | HTTP + SSE via `BrowserHostServer` / `HostedHub` / `HostedSession` |
| `close` / `quit` / `forceExit` / `handleClose`, `onClose` / `onLifecycle("close", cb)` | **Full** | Cleans timers, watchers, single-instance locks, pending dialogs, and auto-saved state |

---

## 3. Layout & Container Parity

| Bun SimpleGUI | Status | Python Equivalent |
| :--- | :--- | :--- |
| `beginRow` / `endRow` / `row` / `rowStart` / `rowEnd` | **Full** | `with win.row():`, `begin_row()`/`end_row()`, or `row_start()`/`row_end()` |
| `beginFlex` / `endFlex` / `flex` / `beginFlexBox` / `endFlexBox` | **Alias** | Maps cleanly to `begin_row` / `end_row` / `row` |
| `beginCard` / `endCard` / `card` / `boxStart` / `boxEnd` / `cardWithTitle` / `group` | **Full** | `with win.card(title, subtitle):`, `begin_card()`/`end_card()`, `box_start()`/`box_end()`, or `card_with_title(...)` |
| `beginGroupBox` / `endGroupBox` / `groupBox` / `addGroupBox` | **Full** | Context manager alias for `card` plus standalone `add_group_box` |
| `beginGrid` / `endGrid` / `grid` / `addGrid` | **Full** | `with win.grid(cols=2, gap=16):`, `begin_grid()`/`end_grid()`, and standalone `add_grid` |
| `addScrollView` | **Full** | `add_scroll_view(width=None, height=240)` scrollable container |
| `beginTabs` / `beginTab` / `endTab` / `endTabs` / `tabs` / `tab` | **Full** | `with win.tabs():` + `with win.tab(title):` |
| `addSpacer` / `addSpace` | **Full** | Maps to `add_vertical_spacer` (plus `add_horizontal_spacer`) |
| `addAccordionGroup` | **Full** | Built-in interactive expandable accordion group (`add_accordion_group`) |

---

## 4. Controls, 49 Enterprise/Pack Widgets & 28 Mid-Tier Controls

### 4.1 All 49 Enterprise & Extension Pack Components (`win.ui` / `win.ui_call`)

Synced directly from Bun's `UI_CLIENT_HTML` bundle and lazily injected **only** when a window renders a `data-sgu` component (so plain windows stay lightweight). Both short names (`win.drawer(...)`) and `add_*` names (`win.add_drawer(...)`) plus `camelCase` work:

- **33 Enterprise Components (`simplegui_components.ts`):**
  `skeleton`, `paper`, `empty_state`, `result`, `app_bar`, `bottom_nav`, `fab`, `speed_dial`, `back_to_top`, `drawer`, `backdrop`, `popover`, `hover_card`, `popconfirm`, `tour`, `autocomplete`, `cascader`, `tree_select`, `mentions`, `signature_pad`, `rich_text`, `avatar_group`, `descriptions`, `statistic`, `countdown`, `watermark` (`{"watermark", "text"}`), `masonry`, `image_compare`, `marquee`, `typography`, `chips`, `virtual_list`, `anchor` / `anchor_links` (`{"links"}`), `scroll_progress` *(plus `copy_button` and `loading_button` natively in `window.py`)*.
- **AI/Dev Pack (`simplegui_pack_ai_dev.ts`):**
  `query_builder` (`filter_builder`), `node_graph` (`flow_canvas`), `cron_builder` (`schedule_picker`), `hex_viewer` (`byte_inspector`), plus native `add_chat_thread`, `add_prompt_composer`, `add_log_viewer`.
- **Grid/Viz Pack (`simplegui_pack_grid_viz.ts`):**
  `gantt_timeline` (`gantt_chart`), `image_cropper`, `mic_recorder` (`audio_recorder`), real interactive SimpleUI `spreadsheet_grid` / `add_spreadsheet_grid` / `editable_table` (`spreadsheetGrid`), real interactive crosshair/legend `multi_series_chart` / `add_multi_series_chart` (`multiSeriesChart`), plus native `add_qr_code`, `add_unit_input`, `add_table`, `add_chart`.
- **Runtime `ui_call` Helpers:**
  `open_drawer`, `close_drawer`, `toggle_drawer`, `show_backdrop`, `hide_backdrop`, `start_tour`, `stop_tour`, `set_node_graph_status`, `set_pin_code_value`, `get_pin_code_value`, `set_pagination_page`, `set_badge_count`, `set_breadcrumbs`, `set_prompt_generating`, `grid_add_row`, `grid_delete_row`.

### 4.2 Mid-Tier & Additional Visual Parity Controls (Safe HTML + `sgEmit`)

- `add_app_launcher_tile`
- `add_audio_waveform`
- `add_browser_view`
- `add_calendar_view`
- `add_carousel` / `add_slideshow`
- `add_color_swatch` / `color_swatch`
- `add_command_palette` / `add_quick_open`
- `add_data_table`
- `add_date_time_picker` / `add_date_range_picker`
- `add_diff_editor`
- `add_display_container`
- `add_drop_zone` / `add_form_drop_zone`
- `add_dropdown_menu` / `add_popup_menu` / `popup_menu`
- `add_env_vars`
- `add_fields_row`
- `add_filter_chips`
- `add_grid`
- `add_group_box`
- `add_hotkey_badge`
- `add_http_request_card`
- `add_image_gallery`
- `add_key_value_card`
- `add_knob`
- `add_masked_input`
- `add_media_player`
- `add_rating_breakdown`
- `add_resource_monitor`
- `add_scroll_view`
- `add_segment_distribution_bar` / `add_segmented_progress`
- `add_shortcut_recorder`
- `add_sidebar`
- `add_spinner`
- `add_split_pane` / `add_splitter`
- `add_star_rating` / `add_rating`
- `add_status_dock`
- `add_feedback_mood`
- `add_tag_input` / `add_token_field` / `add_tag_input_field` / `add_tag_cloud`
- `add_timeline` + `add_timeline_item`
- `add_toolbar_item`
- `add_tooltip_box`
- `add_transfer_list`
- `add_tree_node`
- `add_user_profile_card` / `add_avatar_card`
- `add_accordion_group`
- `add_modal` / `add_modal_dialog` / `open_modal` / `close_modal`

### 4.3 Common Bun Control, Dialog, Batch & Top-Level Export Parity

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
| `addMultiListBox` / `addTreeGrid` / `addFilePathBar` | `add_multi_list_box` / `add_tree_grid` / `add_file_path_bar` (`file_path_bar`) |
| `addW3AnimatedInput`, `addW3Badge`, ..., `addW3Tooltip` | Full `add_w3_*` family supported |
| `setChecked`, `setManyTexts`, `setManyChecked`, `setManyEnabled`, `setManyVisibility`, `setManyErrors`, `setManyPlaceholders`, `setManyTooltips`, `getManyTexts`, `getManyChecked`, `getManyNumbers`, `getManyEnabled`, `getManyVisibility`, `resetMany`, `batchEnableControls`, `batchDisableControls`, `batchShowControls`, `batchHideControls` | Full batch read/update & `validate_form(rules)` support |
| `exportTableCsv`, `exportTableJson`, `getTableHeaders`, `getTableRows`, `getTableObjects`, `gridAddRow`, `gridDeleteRow`, `runFilter`, `bindMasterDetail`, `bindTabViews`, `bindTableFilter` | Full table/grid inspection, CSV/JSON export & reactive view bindings |
| `SimpleDialogs`: `success`, `warning`, `question`, `confirmDelete`, `queue`, `close`, `closeAll`, `fileDialog`, `isVisible`, `update`, `bindIpc`, `safeBind`, `hideLoading`, `openFilesDialog` | Full `SimpleDialogs` + `win.confirm_delete(...)` + `win.dialog` property |
| `SimpleControlRef`: `.hover()`, `.bindDetail()`, `.bindViews()`, `.filterTable()`, `.on()`, `.checked()`, `.setChecked()`, `.isChecked()`, `.isEnabled()`, `.isVisible()`, `.toggleEnabled()`, `.toggleVisible()`, `.setHtml()`, `.html()`, `.clear()`, `.cursor()`, `.triggerClick()`, `.triggerChange()`, `.triggerEnter()` | **Full** |
| **Top-level Exports (`py_simplegui` & `simplegui`)** | `UI_CLIENT_HTML`, `UI_DEFAULT_SIZES`, `PACK_AI_DEV_SIZES`, `PACK_GRID_VIZ_SIZES`, `DIALOG_CLIENT_HTML`, `psq`, `run_native_file_dialog`, `build_auto_form`, `attach_undo_redo`, `attach_shortcut_help_modal`, `attach_health_pill`, `MAX_HOST_MESSAGE`, `create_hosted_hub`, `hosted_page`, `FX_FALLBACK_THEMES`, `VLANG_THEME_NAMES`, `auto_short_theme_name`, `get_short_theme_name`, `list_short_themes`, `get_themes`, `get_theme_names`, `get_fallback_theme_key`, `detect_theme_hardware`, `resolve_theme_for_hardware`, `is_bright_color`, `is_bright_accent_color`, `srgb_to_display_p3` |

---

## 5. System Utilities (`py_simplegui.system` & `simplegui`)

Every Bun `simplegui_system.ts` capability is ported in Python:

- **Directories & Places:** `home_dir`, `desktop_dir`, `downloads_dir`, `documents_dir`, `temp_dir`, `demo_workspace_dir`, `expand_path`, `resolve_user_path`, `get_app_state_dir`, `get_app_state_file`, `get_app_config_dir`, `get_app_config_file`, `get_app_cache_dir`, `get_app_data_dir`, `get_app_log_dir`, `get_app_runtime_dir`, `get_system_places`
- **Atomic JSON Files:** `save_state_to_file`, `load_state_from_file`, `write_file_atomic`
- **Clipboard (`clipboard.*`):** `copy_to_clipboard`, `read_clipboard_text`, `clear_clipboard`, `write_clipboard_image`, `read_clipboard_image`
- **Launchers, Commands & Trash:** `open_url`, `open_path`, `open_external`, `open_external_target`, `reveal_in_folder`, `show_item_in_folder`, `open_in_terminal`, `open_in_editor`, `move_to_trash` (`trash_item`, `move_single_to_xdg_trash`), `build_notify_command`, `build_open_in_terminal_command`, `build_open_path_command`, `build_reveal_in_folder_command`, `force_exit`
- **Keychain (`secrets.*`):** `is_keychain_available`, `get_secret`, `set_secret`, `delete_secret` *(backed by macOS `security` / Linux `secret-tool`; returns `False`/`None` when no CLI store is available — never writes secrets in plaintext)*
- **Watchers, Appearance & Power:** `watch_path`, `get_system_appearance`, `watch_system_appearance`, `parse_mac_accent_color`, `parse_windows_dwm_accent`, `parse_linux_color_scheme`, `request_single_instance_lock`, `prevent_sleep`, `set_dock_badge`, `notify`, `send_notification`, `get_displays`, `get_primary_display`, `get_env_info`, `is_screenshot_mode`, `redact_system_info`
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

---

## 8. SimpleCLI & RAD Helper Stdlib Parity Example

Both `simple_cli` (port of `bun_rad_studio/src/simplecli/`) and `rad` (all 45 Bun RAD utilities + 13 Python 3.15 Stdlib Bible helpers + offline `rad.bible`) run 100% on Python's built-in standard library:

```python
import rad
from simple_cli import new_app, Stdlib

# 1. Build a CLI with flags (just like Bun SimpleCLI)
app = new_app("invoice-cli", "1.0.0")
app.command(
    "split",
    "Split a bill evenly",
    lambda sub: (
        sub.add_flag_string("total", "t", "100.00", "Total amount"),
        sub.add_flag_int("people", "p", 3, "Number of people"),
        sub.action(
            lambda flags, _args: print(
                rad.decimalutils.split_amount(flags["total"], flags["people"])
            )
        ),
    ),
)

app.run(["split", "--total", "100.00", "--people", "3"])
print("UUID v7:", Stdlib.uuid_v7())
print("Slug:   ", rad.strutils.slugify("Hello Bun -> Python!"))
```
