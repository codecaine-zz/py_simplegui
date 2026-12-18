"""Demo 01: Fluent User Registration & Account Setup Form (with context managers & camelCase/snake_case)."""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui import SimpleWindow, create_window


def create_fluent_form_demo() -> SimpleWindow:
    win = create_window("SimpleGUI - User Registration & Account Setup", 840, 660, theme="apple_dark")

    win.add_label("👤 User Account & Profile Setup").font(20, "#38bdf8", "700")
    win.add_label("Fill out your developer profile details below:").font(13, "#94a3b8")
    win.add_divider()

    with win.card("Personal Details"):
        with win.row():
            win.add_label("Full Name:").width(120)
            win.add_text_input("e.g. Alex Mercer").id("txtName").width(280)
        with win.row():
            win.add_label("Email Address:").width(120)
            win.add_text_input("alex@example.com").id("txtEmail").width(280)
        with win.row():
            win.add_label("Account Plan:").width(120)
            win.add_dropdown(["Developer (Free)", "Pro ($19/mo)", "Enterprise ($99/mo)"], "Pro").id("cmbPlan").width(280)
        with win.row():
            win.add_label("Notifications:").width(120)
            win.add_switch("Enable Email Alerts", True).id("swtNotify")

    with win.card("Preferences & Experience"):
        with win.row():
            win.add_label("Role / Title:").width(120)
            win.add_segmented_control(["Frontend", "Backend", "Fullstack", "DevOps"], 2).id("segRole")
        with win.row():
            win.add_label("Experience Level:").width(120)
            win.add_slider(1, 20, 5).id("sldExp").width(260)

    with win.card("Live Form Status"):
        win.add_label("Status: Ready for user input").id("lblStatus").font(13, "#38bdf8", "600")

    def _submit(w: SimpleWindow) -> None:
        vals = w.get_form_values()
        name = vals.get("txtName") or "Anonymous"
        email = vals.get("txtEmail") or "None"
        plan = vals.get("cmbPlan") or "Free"
        w.set_text("lblStatus", f"Submitted: {name} ({email}) - Plan: {plan}")
        w.show_alert(f"Profile Created Successfully!\nName: {name}\nEmail: {email}\nPlan: {plan}", "Registration Success")

    with win.row():
        win.add_button("🚀 Submit Profile", _submit).bg("#0284c7").color("#ffffff").bold()
        win.add_button("↺ Clear Inputs", lambda w: (w.clear_form(), w.set_text("lblStatus", "Status: Form reset."))).bg("#334155")
        win.add_button("🎨 Toggle Theme", lambda w: w.set_theme("apple_light" if w.theme == "apple_dark" else "apple_dark")).bg("#475569")

    return win


if __name__ == "__main__":
    create_fluent_form_demo().run()
