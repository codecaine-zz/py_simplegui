# 🎛️ Controls & Layouts Reference

This guide covers every layout container, every fluent modifier on `SimpleControlRef`, and all control builders on `SimpleWindow`.

> **Convention tip:** Every `win.add_*` method works in both `snake_case` (`add_text_input`) and `camelCase` (`addTextInput`), and returns a `SimpleControlRef` so you can chain `.id(...)`, `.width(...)`, `.bg(...)`, `.on_click(...)`, etc.

---

## 1. Layout & Container Systems

By default, controls added directly to `win` stack vertically from top to bottom. To organize interfaces cleanly, use Python `with` context managers (recommended) or matching `begin_*()` / `end_*()` pairs.

### 1.1 Horizontal Row — `with win.row():`

Places child controls side-by-side in a flex row:

```python
with win.row():
    win.add_text_input("Search files...").id("txt_q").expand_fill()
    win.add_button("Search", lambda w: w.toast(f"Searching {w.get_text('txt_q')}"))
    win.add_button("Clear", lambda w: w.set_text("txt_q", ""))
```

Procedural form: `win.begin_row()` ... `win.end_row()`.

### 1.2 Multi-Column Grid — `with win.grid(cols=2, gap=16):`

Arranges direct child controls or cards into equal-width CSS grid columns:

```python
with win.grid(cols=3, gap=16):
    with win.card("CPU"):
        win.add_gauge("g_cpu", "Load", 42)
    with win.card("Memory"):
        win.add_gauge("g_mem", "RAM", 68)
    with win.card("Disk"):
        win.add_gauge("g_disk", "SSD", 54)
```

Procedural form: `win.begin_grid(cols=2, gap=16)` ... `win.end_grid()`.

### 1.3 Titled Card — `with win.card(title="", subtitle=""):`

Wraps content in a themed card panel with optional heading and subtitle. Rows, grids, and tabs can be nested inside cards:

```python
with win.card("Server Settings", "Changes take effect on next restart"):
    win.add_form_field("Host:", "txt_host", "127.0.0.1")
    win.add_form_number("Port:", "num_port", 8080)
```

Procedural form: `win.begin_card(title="", subtitle="")` ... `win.end_card()`.

### 1.4 Accessible Tabs — `with win.tabs(selected_index=0):` + `with win.tab(title):`

Creates an ARIA-compliant multi-tab container where each `tab(...)` holds its own stacked controls, rows, cards, or grids:

```python
with win.tabs(selected_index=0):
    with win.tab("Overview"):
        win.add_banner("All services nominal", "success")
        win.add_stat_grid([
            {"label": "Uptime", "value": "99.98%"},
            {"label": "Latency", "value": "14 ms"},
        ])
    with win.tab("Logs"):
        win.add_log_viewer("log_main", entries=["[INFO] Boot complete"], height=200)
```

Procedural form: `win.begin_tabs(selected_index=0)`, `win.begin_tab(title)` ... `win.end_tab()`, `win.end_tabs()`.

Additional container & layout helpers:
- Procedural aliases: `win.row_start()` / `win.row_end()`, `win.box_start(title)` / `win.box_end()`, `win.begin_flex()` / `win.end_flex()`, `win.begin_group_box(title)` / `win.end_group_box()`, `win.card_with_title(name_or_title, title_or_cb=None, maybe_cb=None)`, `win.group(name, title, cb=None)`.
- Standalone visual layout elements: `win.add_grid(columns=2, gap=12)`, `win.add_group_box(title="", width=None, height=180)`, and `win.add_scroll_view(width=None, height=240)`.

### 1.5 Absolute Positioning, Docking & Expand Fill

- `.at(x, y)` / `.pos(x, y)` — Places a control at absolute `(x, y)` coordinates inside the window.
- `.dock(side)` — Records dock preference (`"top"`, `"bottom"`, `"left"`, `"right"`, `"fill"`; used natively by `menu_bar`/`toolbar` `"top"` and `status_bar` `"bottom"`).
- `.expand_fill(True)` — Stretches the control to fill remaining space inside a `row` or container (`flex: 1 1 auto; width: 100%`).

---

## 2. Fluent Control Builder (`SimpleControlRef`)

Every `add_*` method returns a `SimpleControlRef`. Most setters update `control.spec` before startup **and** push live DOM patches when `win.is_running()` is `True`.

| Category | Methods | Notes |
| :--- | :--- | :--- |
| **Identity** | `.id(new_id)`, `.control_id` (property) | Renames the control across layout sections, state stores, and event handlers |
| **Geometry** | `.at(x, y)` / `.pos(x, y)`, `.size(w, h)`, `.width(w)`, `.height(h)`, `.expand_fill(True)`, `.dock(side)` | Pixel dimensions and flex/dock behavior |
| **Appearance** | `.bg(color)` / `.background_color(color)`, `.color(color)` / `.font_color(color)`, `.font(size, color=None, weight=None)`, `.font_size(size)`, `.bold(True)`, `.italic(True)`, `.align(alignment)`, `.opacity(percent)`, `.border(width=1, color="", style="solid")`, `.radius(px)`, `.shadow(level="medium")`, `.style(**css_props)` | `opacity(percent)` accepts `0..1` or `0..100`; `.style(...)` merges arbitrary camelCase CSS props |
| **Behavior & State** | `.tooltip(hint)`, `.placeholder(ph)`, `.enabled(True)`, `.disabled(True)`, `.enable()`, `.disable()`, `.visible(True)`, `.show()`, `.hide()`, `.read_only(True)` | Live toggles push `disabled` / `hidden` / `readOnly` DOM updates |
| **Focus & Effects** | `.focus()`, `.flash()`, `.highlight(duration_ms=900)` | Visual feedback on running controls |
| **Numeric & Selection** | `.min(val)`, `.max(val)`, `.step(val)`, `.multi_select(True)`, `.checkbox_selection(True)`, `.closable(True)`, `.sortable(True)`, `.resizable(True)`, `.options(items)` | `.options(items)` also updates live `<select>` elements |
| **Data Helpers** | `.value(val=...)`, `.get_value()`, `.set_value(val)`, `.text(txt=...)`, `.get_text()`, `.set_text(txt)`, `.append_text(text)`, `.append_line(line)`, `.increment(delta=1)`, `.toggle_checked()`, `.get_selected_items()`, `.get_selected_rows()` | Calling `.value()` or `.text()` with no argument reads; passing an argument writes and returns `self` |
| **Widget Actions** | `.open_modal()`, `.close_modal()`, `.expand_all()`, `.collapse_all()` | Live DOM hints |
| **Binding & Menus** | `.bind_state(state_key)`, `.context_menu(items, on_select=None)` | `items` can be a `list[str]` or `"Item 1 | Item 2"` pipe string |
| **Events** | `.on_click(cb)`, `.on_double_click(cb)` / `.on_dbl_click(cb)`, `.on_right_click(cb)`, `.on_change(cb)`, `.on_enter(cb)`, `.on_hover(cb)`, `.on_hover_exit(cb)`, `.on_toggle(cb)`, `.on_selection_change(cb)`, `.on_command(cb)`, `.on_tab_close(cb)`, `.on_card_move(cb)` | All return `self` for chaining |

---

## 3. Complete Controls Reference (13 Categories)

Many controls accept **kwargs or `opts={...}`** to pass extra spec keys (for example `persist=False`, custom widths, etc.).

### 3.1 Typography & Spacing

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_label` | `add_label(text_or_id, text_arg=None, opts=None, **kwargs)` | **Dual overload:** `add_label("Hello")` OR `add_label("lbl_out", "Hello")` |
| `add_heading` | `add_heading(title, subtitle="", opts=None, **kwargs)` | Large H1 page title + optional subtitle |
| `add_subheading` | `add_subheading(title, opts=None, **kwargs)` | Section H2 subheading |
| `add_caption` | `add_caption(text, opts=None, **kwargs)` | Muted small helper text |
| `add_section_header` | `add_section_header(title, subtitle="", opts=None, **kwargs)` | Bold section divider header |
| `add_divider` | `add_divider(opts=None, **kwargs)` | Horizontal rule (`alias: add_separator`) |
| `add_vertical_spacer` | `add_vertical_spacer(height=12)` | Vertical blank gap in px |
| `add_horizontal_spacer` | `add_horizontal_spacer(width=12)` | Horizontal blank gap inside a `row()` |

```python
win.add_heading("Deployment Console", "Manage release targets")
win.add_label("lbl_env", "Environment: Staging")
win.add_caption("Last synced 2 minutes ago")
win.add_divider()
```

---

### 3.2 Buttons & Toolbars

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_button` | `add_button(text_or_id, text_or_cb=None, on_click=None, opts=None, **kwargs)` | **Dual overload:** `add_button("Run", cb)` OR `add_button("btn_run", "Run", cb)` |
| `add_loading_button` | `add_loading_button(text, on_click=None, opts=None, **kwargs)` | Button supporting spinner/loading styling |
| `add_copy_button` | `add_copy_button(text, copy_text=None, opts=None, **kwargs)` | Copies `copy_text` (defaults to `text`) to clipboard when clicked |
| `add_help_button` | `add_help_button(tooltip_text="Help", on_click=None, opts=None, **kwargs)` | Compact `?` icon button with tooltip |
| `add_badge_button` | `add_badge_button(caption, badge_count=0, on_click=None, opts=None, **kwargs)` | Button with numeric pill badge |
| `add_split_button` | `add_split_button(caption, menu_items=None, on_click=None, opts=None, **kwargs)` | Primary button paired with secondary items |
| `add_image_button` | `add_image_button(src, caption="", on_click=None, opts=None, **kwargs)` | Clickable image/icon button |
| `add_button_group` | `add_button_group(buttons, on_click=None, opts=None, **kwargs)` | Grouped row of action buttons (`val` is clicked button label) |
| `add_quick_action_bar` | `add_quick_action_bar(actions, on_select=None, opts=None, **kwargs)` | Horizontal quick-action strip |
| `add_floating_toolbar` | `add_floating_toolbar(tools, on_select=None, opts=None, **kwargs)` | Compact tool pill bar |
| `add_toolbar_item` | `add_toolbar_item(label, icon="", on_click=None, opts=None, **kwargs)` | Single clickable toolbar action button |
| `add_app_launcher_tile` | `add_app_launcher_tile(title, icon="⚡", description="", on_click=None, opts=None, **kwargs)` | Rich clickable app launcher tile with icon and subtitle |

```python
with win.row():
    win.add_button("btn_deploy", "Deploy", lambda w: w.toast("Deploying...")).bg("#0284c7").color("#ffffff").bold()
    win.add_copy_button("Copy Token", copy_text="demo-token-123")
    win.add_badge_button("Alerts", badge_count=3, on_click=lambda w: w.info("Alerts", "3 open alerts"))
```

---

### 3.3 Text & Specialized Inputs

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_text_input` | `add_text_input(placeholder="", initial_val="", opts=None, **kwargs)` | Standard single-line text input |
| `add_input` | `add_input(control_id, initial_val="", placeholder="", opts=None, **kwargs)` | Single-line text input with leading explicit `control_id` |
| `add_password_input` | `add_password_input(placeholder="••••••••", opts=None, **kwargs)` | Masked password field (auto-excluded from disk persistence) |
| `add_password` | `add_password(id_or_placeholder="", placeholder="••••••••", initial_val="", opts=None, **kwargs)` | Flexible placeholder-first or ID-first password input |
| `add_text_area` | `add_text_area(placeholder="", initial_val="", opts=None, **kwargs)` | Multi-line textarea (`alias: add_textarea`) |
| `add_search_input` | `add_search_input(placeholder="Search...", on_change=None, opts=None, **kwargs)` | Search box (`aliases: add_search`, `add_search_field`) |
| `add_animated_input` | `add_animated_input(placeholder="Search...", value="", on_change=None, opts=None, **kwargs)` | Styled animated focus input |
| `add_inline_editable_label` | `add_inline_editable_label(control_id=None, text="", opts=None, **kwargs)` | Editable label/heading text |
| `add_file_picker_field` | `add_file_picker_field(control_id, placeholder="/tmp/demo/file.txt", opts=None, **kwargs)` | Path field + Browse button automatically wired to `win.open_file()` |
| `add_pin_code` | `add_pin_code(control_id, digits=4, on_change=None, opts=None, **kwargs)` | Multi-digit OTP / PIN entry |
| `add_fields_row` | `add_fields_row(fields, opts=None, **kwargs)` | Inline row of labeled inputs (`[{"label": ..., "id": ..., "placeholder": ..., "value": ...}]`) with registered IDs and `change` emission |

```python
win.add_search_input("Filter users...", on_change=lambda w, q: filter_rows(w, q)).id("txt_filter")
win.add_file_picker_field("txt_import", "/tmp/demo/data.csv")
win.add_pin_code("pin_2fa", digits=6, on_change=lambda w, code: w.set_status(f"PIN length: {len(code)}"))
```

---

### 3.4 Selection, Toggles & Pickers

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_checkbox` | `add_checkbox(label, checked=False, on_change=None, opts=None, **kwargs)` | Checkbox (`win.get_bool(id)` / `win.toggle_checked(id)`) |
| `add_switch` | `add_switch(label, checked=False, on_change=None, opts=None, **kwargs)` | Modern toggle switch |
| `add_radio` | `add_radio(label, group_name, checked=False, opts=None, **kwargs)` | Single radio item in `group_name` |
| `add_radio_group` | `add_radio_group(group_name, options, selected=None, on_change=None, opts=None, **kwargs)` | Mutual-exclusion radio group |
| `add_segmented_control` | `add_segmented_control(items, selected_index=0, on_change=None, opts=None, **kwargs)` | Segmented multi-option bar |
| `add_pill_toggle` | `add_pill_toggle(control_id, options, selected_index=0, on_change=None, opts=None, **kwargs)` | Pill switcher |
| `add_mode_control` | `add_mode_control(control_id, modes, selected_index=0, on_change=None, opts=None, **kwargs)` | Mode toggle wrapper around `add_pill_toggle` |
| `add_dropdown` | `add_dropdown(items_or_id, selected_or_items=None, on_change_or_selected=None, on_change=None, opts=None, **kwargs)` | **Dual overload:** `add_dropdown(["A", "B"], "A", cb)` OR `add_dropdown("dd_pick", ["A", "B"], "A", cb)` (`aliases: add_combo_box`, `add_pull_down`). Supports index or substring default match! |
| `add_theme_selector` | `add_theme_selector(control_id="dd_theme", label="Theme:", on_change=None)` | Live switcher preloaded with themes + auto-persists selection |
| `add_list_box` | `add_list_box(items_or_id, selected_or_items=None, on_change_or_selected=None, on_change=None, opts=None, **kwargs)` | **Dual overload:** `add_list_box(items, ...)` OR `add_list_box("lst_id", items, ...)` (`alias: add_listbox`) |
| `add_color_well` | `add_color_well(initial_color="#38bdf8", on_change=None, opts=None, **kwargs)` | Color input swatch |
| `add_color_palette` | `add_color_palette(control_id, colors=None, selected="#0284c7", on_change=None, opts=None, **kwargs)` | Clickable preset color swatches |
| `add_color_swatch` | `add_color_swatch(id_or_colors, colors_or_selected=None, selected_or_opts=None, opts=None, **kwargs)` | Clickable circular color swatch bar (`alias: color_swatch`) |
| `add_date_picker` | `add_date_picker(initial_date="", on_change=None, opts=None, **kwargs)` | Date picker (`YYYY-MM-DD`) |
| `add_time_picker` | `add_time_picker(initial_time="", on_change=None, opts=None, **kwargs)` | Time picker (`HH:MM`) |

---

### 3.5 Sliders, Numbers & Progress

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_slider` | `add_slider(min_val=0, max_val=100, value=50, on_change=None, opts=None, **kwargs)` | Horizontal slider with live readout |
| `add_vertical_slider` | `add_vertical_slider(control_id, min_val=0, max_val=100, value=50, opts=None, **kwargs)` | Vertical slider control |
| `add_range_slider` | `add_range_slider(control_id, min_val=0, max_val=100, low=20, high=80, opts=None, **kwargs)` | Dual-bound range control (`value` is `[low, high]`) |
| `add_stepper` | `add_stepper(min_val=0, max_val=100, value=0, on_change=None, opts=None, **kwargs)` | Numeric `-` / `+` stepper input |
| `add_unit_input` | `add_unit_input(control_id, value=0, unit="ms", opts=None, **kwargs)` | Number input labeled with a unit badge (`ms`, `MB`, `km`, etc.) |
| `add_progress_bar` | `add_progress_bar(value=0, max_val=100, opts=None, **kwargs)` | Horizontal progress bar (`win.set_value(id, 75)`) |
| `add_segment_distribution_bar` | `add_segment_distribution_bar(control_id, segments, opts=None, **kwargs)` | Stacked proportional horizontal color bar + legend (`alias: add_segmented_progress`) |
| `add_spinner` | `add_spinner(size=28, text="Loading...", opts=None, **kwargs)` | Animated loading spinner with optional caption |

---

### 3.6 Badges, Banners, Callouts & Links

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_badge` | `add_badge(text, badge_type="info", opts=None, **kwargs)` | Pill badge (`"info"`, `"success"`, `"warning"`, `"danger"`) |
| `add_banner` | `add_banner(message, style="info", opts=None, **kwargs)` | Alert banner (`alias: add_status_banner`) |
| `add_info_callout` | `add_info_callout(title, body="", alert_type="info", opts=None, **kwargs)` | Framed title + message callout (`alias: add_callout_panel`) |
| `add_hero_banner` | `add_hero_banner(title, subtitle="", badge="", opts=None, **kwargs)` | Prominent hero display panel (`aliases: add_hero_display, add_display_container`) |
| `add_link` | `add_link(text, url="#", opts=None, **kwargs)` | Clickable hyperlink (opens external `http(s)` / `mailto:` safely via OS browser) |
| `add_tooltip_box` | `add_tooltip_box(id_or_trigger="Hover Me ℹ️", trigger_or_tooltip=None, tooltip_or_opts=None, opts=None, **kwargs)` | Hoverable dashed badge with tooltip hint |
| `hover_card` | `hover_card(label="Details", opts=None, **kwargs)` | Hover-triggered SimpleUI `popover` card (`trigger="hover"`, `variant="text"`) |
| `anchor` | `anchor(links=None, opts=None, **kwargs)` | Sticky/section anchor navigation (`aliases: add_anchor, anchor_links`) |
| `watermark` | `watermark(mark="CONFIDENTIAL", content="", opts=None, **kwargs)` | SimpleUI watermark overlay (`alias: add_watermark`) |

---

### 3.7 Navigation, Menus & Window Bars

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_breadcrumbs` | `add_breadcrumbs(control_id, items, on_click=None, opts=None, **kwargs)` | Clickable breadcrumb trail |
| `add_pagination` | `add_pagination(control_id, total_pages=5, current_page=1, on_change=None, opts=None, **kwargs)` | Page selector control |
| `add_nav_rail` | `add_nav_rail(items, on_select=None, opts=None, **kwargs)` | Compact navigation rail items |
| `add_disclosure` | `add_disclosure(title, content, expanded=False, opts=None, **kwargs)` | Expandable/collapsible `<details>` panel (`alias: add_collapsible_section`) |
| `add_tabs` | `add_tabs(tab_names, selected_index=0, panels=None, opts=None, **kwargs)` | Self-contained simple text-panel tabs (for arbitrary child widgets, use `with win.tabs():`) |
| `add_list_group` | `add_list_group(items, on_select=None, opts=None, **kwargs)` | Clickable list of items |
| `add_menu_bar` | `add_menu_bar(control_id, menus, on_click=None)` | Docked top menu bar (`menus=[{"label": "File", "items": ["New", "---", "Quit"]}]`) |
| `add_toolbar` | `add_toolbar(control_id, items, on_click=None)` | Docked top icon/action bar (`alias: add_tool_bar`) |
| `add_status_bar` | `add_status_bar(text="Ready", control_id="status_bar")` | Docked bottom status bar; update via `win.set_status_bar_text(txt)` or `win.set_status(txt)` |
| `add_status_dock` | `add_status_dock(items=None, opts=None, **kwargs)` | Pill strip showing status items (`[{"icon": "🟢", "label": "Backend", "value": "Online"}]`) |

---

### 3.8 Tables, Trees, Properties & Boards

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_table` | `add_table(headers_or_id, rows_or_headers, on_select_or_rows=None, on_select=None, opts=None, **kwargs)` | **Dual overload:** sortable data table (`aliases: add_grid_table, add_data_table`) |
| `spreadsheet_grid` | `spreadsheet_grid(columns_or_id, rows_or_columns=None, opts_or_rows=None, opts=None, **kwargs)` | Interactive inline-editable SimpleUI `spreadsheetGrid` (`aliases: add_spreadsheet_grid, editable_table`); supports `(columns, rows)` or `(control_id, columns, rows)` |
| `add_tree_view` | `add_tree_view(nodes, on_select=None, opts=None, **kwargs)` | Collapsible hierarchical tree |
| `add_tree_node` | `add_tree_node(label, children=None, opts=None, **kwargs)` | Single expandable tree node (`<details>`) with child items |
| `add_property_grid` | `add_property_grid(control_id, properties, opts=None, **kwargs)` | Key/value inspector table |
| `add_key_value_card` | `add_key_value_card(control_id, title, keys, values, opts=None, **kwargs)` | Titled key/value card built from parallel `keys` and `values` lists |
| `add_json_tree` | `add_json_tree(data, opts=None, **kwargs)` | Formatted collapsible JSON inspector |
| `add_kanban_board` | `add_kanban_board(columns, on_click=None, opts=None, **kwargs)` | Multi-column Kanban cards (`columns=[{"title": "Todo", "cards": [...]}]`) |

**Live Table, Grid & ListBox Helpers on `SimpleWindow`:**

- `win.set_table_rows(control_id, rows)` / `win.append_table_row(control_id, row)` / `win.get_selected_rows(control_id)` — Live table mutations and selection.
- `win.grid_add_row(control_id, row)` / `win.grid_delete_row(control_id, index)` — Live row mutations for both `spreadsheet_grid` and standard tables.
- `win.add_list_item(control_id, item)`, `win.get_list_selected_text(control_id)`, `win.remove_selected_list_item(control_id)`, `win.clear_list_items(control_id)` — Live ListBox mutations.

---

### 3.9 Code, Logs, Markdown & Media

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_console` | `add_console(control_id, height=160, lines=None, opts=None, **kwargs)` | Monospace console log viewer (auto-excluded from disk persistence) |
| `add_terminal_view` | `add_terminal_view(lines=None, width=None, height=160, opts=None, **kwargs)` | Styled terminal output box |
| `add_log_viewer` | `add_log_viewer(control_id, entries=None, height=180, opts=None, **kwargs)` | Log panel (`win.append_log_entry(id, "INFO", msg)`) |
| `add_code_view` | `add_code_view(code, language="python", opts=None, **kwargs)` | Read-only code block (`alias: add_code_snippet`) |
| `add_code_editor` | `add_code_editor(code, language="python", width=None, height=180, opts=None, **kwargs)` | Editable monospace code textarea |
| `add_code_studio` | `add_code_studio(title, code, language="python", opts=None, **kwargs)` | Titled code viewer + panel |
| `add_diff_view` | `add_diff_view(original, modified, opts=None, **kwargs)` | Side-by-side / inline text diff (`wrapper: add_diff_editor`) |
| `add_markdown_view` | `add_markdown_view(control_id, markdown_text="", opts=None, **kwargs)` | Built-in safe Markdown renderer (headings, bold, code, lists, links) |
| `add_html_view` | `add_html_view(html_or_id, html_body=None, opts=None, **kwargs)` | **Dual overload:** custom HTML block (`add_html_view("<b>Hi</b>")` OR `add_html_view("hv_id", "<b>Hi</b>")`; live-update via `win.set_html(id, html)`) |
| `add_image` | `add_image(src, width=160, height=120, opts=None, **kwargs)` | Image from path, URL, or data URI |
| `add_qr_code` | `add_qr_code(control_id, text, size=140, opts=None, **kwargs)` | Crisp inline SVG matrix QR graphic powered by `encode_qr_svg` |

---

### 3.10 Charts, Gauges & Telemetry

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_chart` | `add_chart(control_id, chart_type="line", height=160, series=None, labels=None, opts=None, **kwargs)` | Pure SVG `"line"` or `"bar"` chart |
| `multi_series_chart` | `multi_series_chart(series_or_id, opts_or_chart_type=None, height=None, series=None, labels=None, opts=None, **kwargs)` | Interactive SimpleUI `multiSeriesChart` with crosshair & legend (`alias: add_multi_series_chart`) |
| `add_resource_monitor` | `add_resource_monitor(control_id="sys_res", cpu=38, ram=54, disk=68, opts=None, **kwargs)` | CPU / RAM / Disk utilization progress bars |
| `add_rating_breakdown` | `add_rating_breakdown(control_id="rating_bd", score=4.5, reviews=120, percentages=None, opts=None, **kwargs)` | Star rating summary with 5★–1★ distribution bars |
| `add_sparkline` | `add_sparkline(control_id, values, height=34, opts=None, **kwargs)` | Compact inline trend SVG |
| `add_circular_progress` | `add_circular_progress(control_id, value=0, title="Progress", subtitle="", opts=None, **kwargs)` | Ring progress indicator |
| `add_donut_chart` | `add_donut_chart(control_id, title, percent=50, subtitle="", opts=None, **kwargs)` | SVG donut ring chart |
| `add_gauge` | `add_gauge(control_id, title, value=50, opts=None, **kwargs)` | Radial gauge readout |
| `add_stat_grid` | `add_stat_grid(stats, opts=None, **kwargs)` | Responsive row of metric cards (`[{"label": "Users", "value": "1,240", "delta": "+12%"}]`) |
| `add_score_card` | `add_score_card(title, score, subtitle="", grade="", opts=None, **kwargs)` | KPI / score summary card |
| `add_activity_feed` | `add_activity_feed(control_id, height=160, items=None, opts=None, **kwargs)` | Live feed (`win.add_activity_feed_item(id, "12:04", "Job finished")`) |

---

### 3.11 AI & Chat Controls

| Method | Signature | Description |
| :--- | :--- | :--- |
| `add_chat_thread` | `add_chat_thread(control_id, messages=None, opts=None, **kwargs)` | Conversational message list (`alias: add_chat_view`) |
| `add_prompt_composer` | `add_prompt_composer(control_id, placeholder="Type a prompt...", on_send=None, opts=None, **kwargs)` | Prompt input + Send button |

Live streaming helpers on `SimpleWindow`:

- `win.append_chat_message(control_id, role, content, msg_id=None)` — Appends a `"user"` or `"assistant"` bubble (returns `msg_id`).
- `win.append_stream_chunk(control_id, msg_id, chunk)` — Streams tokens into an existing bubble in real time.
- `win.finish_chat_stream(control_id, msg_id)` — Marks stream complete.

---

### 3.12 Compound Labeled Form Builders (10 Builders)

Each builder renders a neat aligned **label + control** pair and requires an explicit `control_id`:

- `add_form_field(label, control_id, initial_val="", placeholder="")`
- `add_form_password(label, control_id, initial_val="")`
- `add_form_textarea(label, control_id, initial_val="")`
- `add_form_dropdown(label, control_id, options, selected="")`
- `add_form_slider(label, control_id, value=50, min_val=0, max_val=100)`
- `add_form_number(label, control_id, value=0)`
- `add_form_date_picker(label, control_id, initial_date="")`
- `add_form_progress(label, control_id, value=0, max_val=100)`
- `add_form_switch(label, control_id, switch_label="", checked=False)`
- `add_form_link(label, control_id, text, url)`

---

### 3.13 Nameless Shorthand Helpers (11 Shorthands)

Great for quick dashboards when you don't need to pick an ID manually (remember you can always append `.id("...")`):

| Shorthand | Signature | Maps to |
| :--- | :--- | :--- |
| `donut` | `win.donut(title, percent=50, subtitle="")` | `add_donut_chart` |
| `score_card` | `win.score_card(title, score, subtitle="", grade="")` | `add_score_card` |
| `search_field` | `win.search_field(placeholder="Search...", on_change=None)` | `add_search_input` |
| `code_box` | `win.code_box(code, language="python")` | `add_code_view` |
| `banner` | `win.banner(message, style="info")` | `add_banner` |
| `stat_card` | `win.stat_card(label, value)` | `add_score_card(label, value)` |
| `stat_grid` | `win.stat_grid(stats)` | `add_stat_grid` |
| `radial_gauge` | `win.radial_gauge(title, value=50)` | `add_gauge` |
| `nav_rail` | `win.nav_rail(items, on_select=None)` | `add_nav_rail` |
| `floating_toolbar` | `win.floating_toolbar(tools, on_select=None)` | `add_floating_toolbar` |
| `password` | `win.password(placeholder="••••••••")` | `add_password_input` |

---

## 4. Control Lookup & Inspection Helpers on `SimpleWindow`

- `win.find_control(control_id)` / `win.get_control_spec(control_id)` -> `dict | None` (raw spec dict)
- `win.has_control(control_id)` / `win.require_control(control_id)`
- `win.get_control(control_id)` / `win.get_ref(control_id)` / `win.control(control_id)` / `win.ref(control_id)` -> `SimpleControlRef`
- `win.add(spec_or_type, **kwargs)` — Register a control from a raw spec dict or `control_type` string
- `win.get_controls()`, `win.get_non_visual_controls()`, `win.list_controls()`, `win.get_control_kind(control_id)`
- `win.get_form_spec()` / `win.build_form_spec()` -> `dict` (full window + theme + controls JSON spec)
- `win.set_control_width(width, control_id)` / `win.set_control_height(height, control_id)`
