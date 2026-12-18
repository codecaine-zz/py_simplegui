# 🐣 Getting Started with py_simplegui

`py_simplegui` lets you build modern, themed desktop GUI apps in Python with almost zero boilerplate. You write clean top-to-bottom Python code, and `py_simplegui` renders a crisp web-powered UI inside either a native OS desktop window (`pywebview`) or any web browser (HTTP + SSE mode).

---

## 1. Requirements & Installation

- **Python:** 3.10 or newer
- **Dependency:** `pywebview >= 5.0` (uses WebKit on macOS, Edge WebView2 on Windows, GTK WebKit/QT on Linux)

### Install from source (editable)

```bash
cd /path/to/py_simplegui
python3 -m pip install -e .
```

Or install `pywebview` directly if running from the repository root:

```bash
python3 -m pip install "pywebview>=5.0"
```

### Verify your installation

```bash
python3 -m py_simplegui themes --filter nord
```

### Platform Notes & Running Without `pywebview`

- **macOS (multiple Pythons):** If you see `ModuleNotFoundError: No module named 'webview'` when running `python3`, you likely installed `pywebview` under a different Python interpreter (for example Homebrew Python vs python.org framework Python). Check with `which -a python3` and install `pywebview` into the Python you run, or launch in browser mode.
- **Linux headless / no GTK WebKit yet:** No problem! You can still run **every** app in your browser without `pywebview` by setting:
  ```bash
  SIMPLEGUI_BACKEND=browser python3 examples/hello_simplegui.py
  ```
  Or call `win.serve(port=8765, open_browser=True)` directly in code. See [Themes, System & Hosting](THEMES_SYSTEM_AND_HOSTING.md#4-browser-hosted-mode-winserve--simplegui_backendbrowser).

---

## 2. How `py_simplegui` Works in 60 Seconds

### The 4 Golden Rules

1. **Create a window:** Call `win = create_window("App Title", 900, 640, theme="apple_dark")`.
2. **Add containers and controls top-to-bottom:** Controls stack vertically by default. Use `with win.row():`, `with win.grid(cols=2):`, `with win.card("Title"):`, and `with win.tabs():` to organize layouts cleanly.
3. **Name interactive controls with `.id("...")`:**
   - Read text safely: `win.get_text("txt_name")` / write text safely: `win.set_text("lbl_out", "Saved!")` (plain text, HTML-escaped automatically).
   - Read/write booleans & numbers: `win.get_bool("chk_ok")`, `win.set_bool("chk_ok", True)`, `win.get_int("num_count")`, `win.get_float("num_rate")`.
   - Attach callbacks directly (`lambda w, val: ...`) or by ID (`win.on_click("btn_go", ...)`).
4. **Launch at the bottom inside `if __name__ == "__main__":`:** Calling `win.run()` inside an import guard allows tests and helper scripts to import your module headlessly without popping open a native window.

### Mental Model & Event Flow

```text
  1. Build Window Tree           2. Assign IDs & Handlers        3. Launch Native or Browser
  +-------------------------+    +-------------------------+    +---------------------------+
  | win = create_window()   | -> | .id("txt_user")         | -> | win.run()  (pywebview)    |
  | with win.card("Login"): |    | .on_change(cb)          |    |   or                      |
  |   win.add_text_input()  |    | form_values_store updated|    | win.serve() (HTTP + SSE)  |
  +-------------------------+    +-------------------------+    +---------------------------+
                                                                              |
  5. Clean Shutdown              4. Live UI Event & Push                      v
  +-------------------------+    +-------------------------+    User clicks / types / picks
  | on_lifecycle("close")   | <- | eval_js / SSE pushes    | <- Python handler updates:
  | auto_save -> disk       |    | live DOM patch to UI    |    w.set_text / w.set_value
  +-------------------------+    +-------------------------+    w.toast / w.info / w.ask
```

---

## 3. Three Ways to Import `py_simplegui`

Pick whichever style feels most natural:

```python
# Style 1: Standard Python import (recommended)
from py_simplegui import create_window

# Style 2: Namespace mirror (closest to Bun SimpleGUI's `import { simplegui }`)
from py_simplegui import simplegui
# win = simplegui.create_window("My App", 800, 600)

# Style 3: Convenience root script (`import simplegui` when running from repo root)
import simplegui
```

---

## 4. `snake_case` AND `camelCase` Both Work

If you are coming from Bun/TypeScript `bun_rad_studio`, your muscle memory already works! `SimpleWindow`, `SimpleControlRef`, and `SimpleDialogs` automatically translate `camelCase` method calls to their `snake_case` Python implementations via `__getattr__`:

```python
# Idiomatic Python (snake_case)
win = create_window("Demo", 800, 560, theme="nord")
win.add_button("Save", on_save).id("btn_save").bg("#0284c7").bold()

# Bun SimpleGUI style (camelCase) — works identically!
win = createWindow("Demo", 800, 560, {"theme": "nord"})
win.addButton("Save", on_save).id("btn_save").bg("#0284c7").bold()
```

Note on window factory overloads: `create_window`, `new_window`, `new_simple_window`, `createWindow`, `newWindow`, and `newSimpleWindow` all point to the same factory function (`SimpleWindow(title="SimpleGUI Application", width=860, height=620, options=None, **kwargs)`).

---

## 5. How Callbacks Work

Every event callback (`on_click`, `on_change`, `on_enter`, timers, dialog callbacks) is invoked through `invoke_callback`, which inspects your function's signature and supports:

1. **0 arguments:** `lambda: print("Clicked!")`
2. **1 argument (`win`):** `lambda w: w.toast("Saved!")`
3. **2 arguments (`win`, `value`):** `lambda w, val: w.set_text("lbl_out", f"Typed: {val}")`
4. **`async def` coroutines:** automatically awaited/scheduled cleanly.

---

## 6. Three Progressive Mini-Tutorials

### Tutorial 1: Hello World (8 lines)

```python
from py_simplegui import create_window

win = create_window("Hello py_simplegui", 620, 360, theme="apple_dark")
win.add_heading("Hello, World!", "Your first Python desktop app")
win.add_button("Say Hi", lambda w: w.toast("Hello from py_simplegui!", icon="success"))

if __name__ == "__main__":
    win.run()
```

### Tutorial 2: Interactive Login Form with Cards & Validation

```python
from py_simplegui import create_window


def handle_login(w):
    user = w.get_text("txt_user").strip()
    pw = w.get_text("txt_pass")
    remember = w.get_bool("chk_remember")

    if not user or not pw:
        w.warn("Missing Fields", "Please enter both a username and password.")
        return

    w.set_text("lbl_status", f"Signed in as {user} (remember={remember})")
    w.toast(f"Welcome back, {user}!", icon="success")


win = create_window("Sign In", 680, 460, theme="catppuccin")
win.add_heading("Team Workspace", "Enter your credentials to continue")

with win.card("Account Credentials"):
    win.add_form_field("Username:", "txt_user", placeholder="alex")
    win.add_form_password("Password:", "txt_pass")
    win.add_checkbox("Remember this session", True).id("chk_remember")

    with win.row():
        win.add_button("Sign In", handle_login).bg("#0284c7").color("#ffffff").bold()
        win.add_button("Clear", lambda w: w.clear_form())

win.add_label("lbl_status", "Waiting for sign in...")

if __name__ == "__main__":
    win.run()
```

> Notice why `txt_pass` won't leak to disk: `py_simplegui` automatically excludes password controls (and IDs containing `password`, `secret`, `token`, etc.) from `form_state.json` auto-save!

### Tutorial 3: Live Counter + Reactive Theme Switcher

```python
from py_simplegui import create_window

win = create_window("Counter & Themes", 760, 480, theme="tokyo_night")
win.set_state_int("count", 0)

win.add_heading("Reactive Counter", "Uses state_store + on_state_change")

with win.grid(cols=2, gap=16):
    with win.card("Controls"):
        win.add_label("lbl_count", "Current Count: 0").font_size(20).bold()
        with win.row():
            win.add_button("+1", lambda w: w.increment_state_int("count", 1)).bg("#10b981").color("#ffffff")
            win.add_button("-1", lambda w: w.increment_state_int("count", -1))
            win.add_button("Reset", lambda w: w.set_state_int("count", 0))

    with win.card("Appearance"):
        win.add_theme_selector("dd_theme", "Pick Theme:")
        win.add_button("Cycle Theme", lambda w: w.toast(f"Theme -> {w.cycle_theme()}"))

win.on_state_change("count", lambda w, val: w.set_text("lbl_count", f"Current Count: {val}"))
win.add_status_bar("Ready — try changing the theme!")

if __name__ == "__main__":
    win.run()
```

---

## 7. Next Steps

- Run the bundled demos: `python3 -m py_simplegui demos --list` or `python3 demos/02_all_controls_showcase.py`.
- Open the Visual RAD Form Designer (`python3 -m py_simplegui designer`) to design a layout interactively and export ready-to-run Python code.
- Read [Controls & Layouts](CONTROLS_AND_LAYOUTS.md) to explore every widget available on `SimpleWindow`.
