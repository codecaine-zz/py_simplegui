"""SweetAlert2-style native <dialog>, popover, toast, and file picker engine for py_simplegui."""

from __future__ import annotations

import asyncio
import json
import os
import queue
import re
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .controls import camel_to_snake, invoke_callback
from .system import demo_workspace_dir, home_dir, is_screenshot_mode


@dataclass
class DialogResult:
    """Result returned by `fire`, `confirm`, `prompt`, `input_dialog`, and `select_dialog`."""

    is_confirmed: bool = False
    is_denied: bool = False
    is_dismissed: bool = False
    value: Any = None
    dismiss: str = ""

    @property
    def isConfirmed(self) -> bool:
        return self.is_confirmed

    @property
    def isDenied(self) -> bool:
        return self.is_denied

    @property
    def isDismissed(self) -> bool:
        return self.is_dismissed

    def to_dict(self) -> dict[str, Any]:
        return {
            "isConfirmed": self.is_confirmed,
            "isDenied": self.is_denied,
            "isDismissed": self.is_dismissed,
            "value": self.value,
            "dismiss": self.dismiss,
        }

    @classmethod
    def from_payload(cls, raw: Any) -> DialogResult:
        if isinstance(raw, DialogResult):
            return raw
        if not isinstance(raw, dict):
            return cls(is_confirmed=bool(raw), value=raw)
        return cls(
            is_confirmed=bool(raw.get("isConfirmed", False)),
            is_denied=bool(raw.get("isDenied", False)),
            is_dismissed=bool(raw.get("isDismissed", False)),
            value=raw.get("value"),
            dismiss=str(raw.get("dismiss", "")),
        )


DIALOG_CLIENT_HTML = r"""
<style id="sg-dialog-styles">
dialog.sg-dialog {
  border: 1px solid var(--card-border, rgba(255,255,255,0.16));
  border-radius: 14px;
  padding: 0;
  margin: auto;
  width: min(460px, calc(100vw - 32px));
  max-width: calc(100vw - 32px);
  max-height: calc(100vh - 32px);
  background: var(--card-bg, #1e293b);
  color: var(--fg, #f8fafc);
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.52);
  font-family: inherit;
  overflow: hidden;
}
dialog.sg-dialog[open] {
  display: flex;
  flex-direction: column;
}
dialog.sg-dialog:modal {
  overscroll-behavior: contain;
}
dialog.sg-dialog::backdrop {
  background: rgba(2, 6, 23, 0.64);
  backdrop-filter: blur(4px);
  overflow: hidden;
  overscroll-behavior: contain;
}
dialog.sg-dialog[popover] {
  position: fixed;
  inset: auto 20px 20px auto;
  margin: 0;
  width: min(380px, calc(100vw - 32px));
}
.sg-dlg-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 18px 20px 8px 20px;
}
.sg-dlg-title-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.sg-dlg-icon {
  width: 34px;
  height: 34px;
  border-radius: 999px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 auto;
  font-size: 17px;
  font-weight: 700;
}
.sg-dlg-icon--success { background: var(--success-soft, rgba(16,185,129,0.18)); color: var(--success-text, #34d399); border: 1px solid var(--success-border, rgba(16,185,129,0.4)); }
.sg-dlg-icon--error   { background: var(--danger-soft, rgba(239,68,68,0.18)); color: var(--danger-text, #f87171); border: 1px solid var(--danger-border, rgba(239,68,68,0.4)); }
.sg-dlg-icon--warning { background: var(--warning-soft, rgba(245,158,11,0.18)); color: var(--warning-text, #fbbf24); border: 1px solid var(--warning-border, rgba(245,158,11,0.4)); }
.sg-dlg-icon--info    { background: var(--info-soft, rgba(56,189,248,0.18)); color: var(--info-text, #38bdf8); border: 1px solid var(--info-border, rgba(56,189,248,0.4)); }
.sg-dlg-icon--question{ background: color-mix(in srgb, var(--accent, #38bdf8) 18%, transparent); color: var(--accent, #38bdf8); border: 1px solid color-mix(in srgb, var(--accent, #38bdf8) 40%, transparent); }
.sg-dlg-title {
  margin: 0;
  font-size: 17px;
  font-weight: 700;
  line-height: 1.3;
}
.sg-dlg-close {
  background: transparent;
  border: 1px solid transparent;
  color: inherit;
  opacity: 0.7;
  cursor: pointer;
  border-radius: 6px;
  width: 28px;
  height: 28px;
  font-size: 18px;
  line-height: 1;
}
.sg-dlg-close:hover { opacity: 1; background: rgba(128,128,128,0.15); }
.sg-dlg-body {
  padding: 6px 20px 14px 20px;
  overflow-y: auto;
  font-size: 13.5px;
  line-height: 1.5;
}
.sg-dlg-text {
  white-space: pre-wrap;
  margin: 0 0 10px 0;
  opacity: 0.92;
}
.sg-dlg-input {
  width: 100%;
  box-sizing: border-box;
  margin-top: 6px;
  padding: 9px 11px;
  border-radius: 8px;
  border: 1px solid var(--card-border, rgba(255,255,255,0.18));
  background: var(--input-bg, rgba(15,23,42,0.45));
  color: var(--fg, #f8fafc);
  font-size: 13.5px;
  font-family: inherit;
}
.sg-dlg-radio-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}
.sg-dlg-radio-item {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
}
.sg-dlg-validation {
  margin-top: 8px;
  padding: 7px 10px;
  border-radius: 6px;
  background: var(--danger-soft, rgba(239,68,68,0.16));
  color: var(--danger-text, #f87171);
  border: 1px solid var(--danger-border, rgba(239,68,68,0.4));
  font-size: 12px;
  display: none;
}
.sg-dlg-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 20px 18px 20px;
  border-top: 1px solid var(--card-border, rgba(255,255,255,0.08));
}
.sg-dlg-btn {
  padding: 8px 16px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  border: 1px solid var(--card-border, rgba(255,255,255,0.16));
  background: transparent;
  color: inherit;
}
.sg-dlg-btn--confirm {
  background: var(--accent, #0284c7);
  color: var(--accent-fg, #ffffff);
  border-color: transparent;
}
.sg-dlg-btn--deny {
  background: var(--danger, #dc2626);
  color: var(--danger-on, #ffffff);
  border-color: transparent;
}
.sg-dlg-spinner {
  width: 24px;
  height: 24px;
  border: 3px solid rgba(128,128,128,0.28);
  border-top-color: var(--accent, #38bdf8);
  border-radius: 50%;
  animation: sg-spin 0.8s linear infinite;
}
@keyframes sg-spin { to { transform: rotate(360deg); } }
.sg-toast-stack {
  position: fixed;
  z-index: 99999;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: min(360px, calc(100vw - 24px));
  pointer-events: none;
}
.sg-toast-stack[data-pos="top-end"]    { top: 16px; right: 16px; }
.sg-toast-stack[data-pos="top-start"]  { top: 16px; left: 16px; }
.sg-toast-stack[data-pos="top"]        { top: 16px; left: 50%; transform: translateX(-50%); }
.sg-toast-stack[data-pos="bottom-end"] { bottom: 38px; right: 16px; }
.sg-toast-stack[data-pos="bottom-start"]{ bottom: 38px; left: 16px; }
.sg-toast-stack[data-pos="bottom"]     { bottom: 38px; left: 50%; transform: translateX(-50%); }
.sg-toast {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 10px;
  background: var(--card-bg, #1e293b);
  color: var(--fg, #f8fafc);
  border: 1px solid var(--card-border, rgba(255,255,255,0.16));
  box-shadow: 0 10px 28px rgba(0, 0, 0, 0.36);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}
.sg-picker-list {
  max-height: 240px;
  overflow-y: auto;
  border: 1px solid var(--card-border, rgba(255,255,255,0.14));
  border-radius: 8px;
  margin-top: 8px;
}
.sg-picker-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 7px 10px;
  cursor: pointer;
  border-bottom: 1px solid var(--card-border, rgba(255,255,255,0.06));
  font-size: 12.5px;
}
.sg-picker-row:hover { background: rgba(128,128,128,0.12); }
.sg-picker-row[data-selected="true"] {
  background: color-mix(in srgb, var(--accent, #38bdf8) 20%, transparent);
}
</style>
<script>
(function() {
  if (window.SimpleDialogClient) return;

  var activeDialog = null;
  var activeReqId = "";
  var outsideBackdropWired = false;

  function ensureDialogEl() {
    var dlg = document.getElementById("sg-native-dialog");
    if (!dlg) {
      dlg = document.createElement("dialog");
      dlg.id = "sg-native-dialog";
      dlg.className = "sg-dialog";
      dlg.setAttribute("aria-labelledby", "sg-dlg-title");
      document.body.appendChild(dlg);
      dlg.addEventListener("close", function() {
        var ret = dlg.returnValue || "";
        dlg.returnValue = "";
        if (activeReqId && !dlg._sgResolved) {
          dlg._sgResolved = true;
          sendResult(activeReqId, {
            isConfirmed: ret === "confirm",
            isDenied: ret === "deny",
            isDismissed: ret !== "confirm" && ret !== "deny",
            value: null,
            dismiss: ret || "close"
          });
        }
      });
      if (!("closedBy" in HTMLDialogElement.prototype) && !outsideBackdropWired) {
        outsideBackdropWired = true;
        var pressedOutside = false;
        var isOutside = function(e) {
          var r = dlg.getBoundingClientRect();
          return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
        };
        dlg.addEventListener("pointerdown", function(e) {
          pressedOutside = dlg.hasAttribute("open") && dlg.dataset.allowOutside === "true" && isOutside(e);
        });
        dlg.addEventListener("pointerup", function(e) {
          if (pressedOutside && dlg.hasAttribute("open") && dlg.dataset.allowOutside === "true" && isOutside(e)) {
            dlg.close("backdrop");
          }
          pressedOutside = false;
        });
      }
    }
    return dlg;
  }

  function sendResult(reqId, payload) {
    if (!reqId) return;
    if (typeof window.__sgInvoke === "function") {
      window.__sgInvoke("handleDialogResultIPC", reqId, payload);
    } else if (typeof window.handleDialogResultIPC === "function") {
      window.handleDialogResultIPC(reqId, payload);
    }
  }

  function iconHtmlFor(icon, loading) {
    if (loading) return '<div class="sg-dlg-spinner" aria-hidden="true"></div>';
    var map = {
      success: "✓",
      error: "✕",
      warning: "!",
      info: "i",
      question: "?"
    };
    if (!icon || !map[icon]) return "";
    return '<span class="sg-dlg-icon sg-dlg-icon--' + icon + '" aria-hidden="true">' + map[icon] + '</span>';
  }

  function validateValue(val, opts) {
    var v = opts && opts.validate;
    if (!v) return "";
    var s = val === null || val === undefined ? "" : String(val).trim();
    if (v === "required" && !s) return "Please enter a value.";
    if (v === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s)) return "Please enter a valid email address.";
    if (v === "url" && !/^https?:\/\/\S+$/i.test(s)) return "Please enter a valid URL starting with http:// or https://.";
    if (v === "number" && (s === "" || isNaN(Number(s)))) return "Please enter a valid number.";
    if (v === "integer" && !/^-?\d+$/.test(s)) return "Please enter a whole integer.";
    if (typeof v === "object") {
      if (v.required && !s) return v.message || "This field is required.";
      if (v.minLength && s.length < v.minLength) return v.message || ("Must be at least " + v.minLength + " characters.");
      if (v.maxLength && s.length > v.maxLength) return v.message || ("Must be at most " + v.maxLength + " characters.");
      if (v.min !== undefined && Number(s) < v.min) return v.message || ("Value must be at least " + v.min + ".");
      if (v.max !== undefined && Number(s) > v.max) return v.message || ("Value must be at most " + v.max + ".");
      if (v.pattern) {
        try {
          var re = new RegExp(v.pattern, v.flags || "");
          if (!re.test(s)) return v.message || "Invalid format.";
        } catch (err) {}
      }
    }
    return "";
  }

  function showToast(opts) {
    var pos = opts.position || "top-end";
    var stack = document.getElementById("sg-toast-stack-" + pos);
    if (!stack) {
      stack = document.createElement("div");
      stack.id = "sg-toast-stack-" + pos;
      stack.className = "sg-toast-stack";
      stack.setAttribute("data-pos", pos);
      stack.setAttribute("role", "status");
      stack.setAttribute("aria-live", "polite");
      document.body.appendChild(stack);
    }
    var toast = document.createElement("div");
    toast.className = "sg-toast";
    var icon = opts.icon ? iconHtmlFor(opts.icon, false) : "";
    var title = document.createElement("span");
    title.textContent = opts.title || opts.text || "";
    if (icon) {
      var ic = document.createElement("span");
      ic.innerHTML = icon;
      toast.appendChild(ic);
    }
    toast.appendChild(title);
    var timerMs = opts.timer !== undefined ? Number(opts.timer) : 2600;
    var remove = function() {
      if (toast.parentNode) toast.parentNode.removeChild(toast);
    };
    if (opts.dismissOnClick !== false) {
      toast.addEventListener("click", remove);
    }
    stack.appendChild(toast);
    if (timerMs > 0) {
      setTimeout(remove, timerMs);
    }
  }

  function openDialog(reqId, opts) {
    opts = opts || {};
    if (opts.toast) {
      showToast(opts);
      sendResult(reqId, { isConfirmed: true, isDenied: false, isDismissed: false, value: true, dismiss: "" });
      return;
    }

    var dlg = ensureDialogEl();
    if (dlg.hasAttribute("open")) {
      var prevReq = activeReqId;
      dlg._sgResolved = true;
      try { dlg.close(""); } catch (e) {}
      if (prevReq) {
        activeReqId = null;
        sendResult(prevReq, { isConfirmed: false, isDenied: false, isDismissed: true, value: null, dismiss: "replaced" });
      }
    }
    dlg.removeAttribute("popover");
    dlg._sgResolved = false;
    activeReqId = reqId;
    activeDialog = dlg;

    var allowOutside = opts.allowOutsideClick === true;
    dlg.dataset.allowOutside = allowOutside ? "true" : "false";
    if (!dlg._sgCancelWired) {
      dlg._sgCancelWired = true;
      dlg.addEventListener("cancel", function(ev) {
        if (dlg.dataset.allowEscape === "false") {
          ev.preventDefault();
        }
      });
    }
    dlg.dataset.allowEscape = opts.allowEscapeKey === false ? "false" : "true";
    if ("closedBy" in HTMLDialogElement.prototype) {
      if (opts.allowEscapeKey === false) dlg.setAttribute("closedby", "none");
      else if (allowOutside) dlg.setAttribute("closedby", "any");
      else dlg.setAttribute("closedby", "closerequest");
    }

    dlg.innerHTML = "";
    var header = document.createElement("div");
    header.className = "sg-dlg-header";

    var titleWrap = document.createElement("div");
    titleWrap.className = "sg-dlg-title-wrap";
    var icHtml = iconHtmlFor(opts.icon, opts.loading);
    if (icHtml) {
      var icBox = document.createElement("span");
      icBox.innerHTML = icHtml;
      titleWrap.appendChild(icBox);
    }
    var h1 = document.createElement("h1");
    h1.id = "sg-dlg-title";
    h1.className = "sg-dlg-title";
    h1.textContent = opts.title || "Notice";
    titleWrap.appendChild(h1);
    header.appendChild(titleWrap);

    if (opts.showCloseButton !== false) {
      var closeBtn = document.createElement("button");
      closeBtn.type = "button";
      closeBtn.className = "sg-dlg-close";
      closeBtn.setAttribute("aria-label", "Close dialog");
      closeBtn.textContent = "×";
      closeBtn.addEventListener("click", function() {
        dlg._sgResolved = true;
        dlg.close("close");
        sendResult(reqId, { isConfirmed: false, isDenied: false, isDismissed: true, value: null, dismiss: "close" });
      });
      header.appendChild(closeBtn);
    }
    dlg.appendChild(header);

    var body = document.createElement("div");
    body.className = "sg-dlg-body";
    if (opts.html) {
      var htmlWrap = document.createElement("div");
      htmlWrap.innerHTML = opts.html;
      body.appendChild(htmlWrap);
    } else if (opts.text) {
      var p = document.createElement("p");
      p.className = "sg-dlg-text";
      p.textContent = opts.text;
      body.appendChild(p);
    }

    var inputEl = null;
    if (opts.input) {
      var itype = String(opts.input).toLowerCase();
      if (itype === "textarea") {
        inputEl = document.createElement("textarea");
        inputEl.rows = 4;
        inputEl.className = "sg-dlg-input";
        inputEl.value = opts.inputValue != null ? String(opts.inputValue) : "";
        inputEl.placeholder = opts.inputPlaceholder || "";
        body.appendChild(inputEl);
      } else if (itype === "select") {
        inputEl = document.createElement("select");
        inputEl.className = "sg-dlg-input";
        var rawOpts = opts.inputOptions || [];
        var pairs = Array.isArray(rawOpts)
          ? rawOpts.map(function(x) { return Array.isArray(x) ? x : (typeof x === "object" ? [x.value, x.label] : [String(x), String(x)]); })
          : Object.keys(rawOpts).map(function(k) { return [k, String(rawOpts[k])]; });
        pairs.forEach(function(pair) {
          var opt = document.createElement("option");
          opt.value = String(pair[0]);
          opt.textContent = String(pair[1]);
          if (opts.inputValue !== undefined && String(opts.inputValue) === String(pair[0])) opt.selected = true;
          inputEl.appendChild(opt);
        });
        body.appendChild(inputEl);
      } else if (itype === "radio") {
        var rgroup = document.createElement("div");
        rgroup.className = "sg-dlg-radio-group";
        var rawR = opts.inputOptions || [];
        var rpairs = Array.isArray(rawR)
          ? rawR.map(function(x) { return Array.isArray(x) ? x : (typeof x === "object" && x ? [x.value, x.label] : [String(x), String(x)]); })
          : Object.keys(rawR).map(function(k) { return [k, String(rawR[k])]; });
        rpairs.forEach(function(pair, idx) {
          var lbl = document.createElement("label");
          lbl.className = "sg-dlg-radio-item";
          var rad = document.createElement("input");
          rad.type = "radio";
          rad.name = "sg-dlg-radio";
          rad.value = String(pair[0]);
          if (String(opts.inputValue || "") === String(pair[0]) || (opts.inputValue === undefined && idx === 0)) rad.checked = true;
          lbl.appendChild(rad);
          var sp = document.createElement("span");
          sp.textContent = String(pair[1]);
          lbl.appendChild(sp);
          rgroup.appendChild(lbl);
        });
        body.appendChild(rgroup);
        inputEl = rgroup;
      } else if (itype === "checkbox") {
        var clbl = document.createElement("label");
        clbl.className = "sg-dlg-radio-item";
        inputEl = document.createElement("input");
        inputEl.type = "checkbox";
        inputEl.checked = Boolean(opts.inputValue);
        clbl.appendChild(inputEl);
        var csp = document.createElement("span");
        csp.textContent = opts.inputPlaceholder || "Confirm";
        clbl.appendChild(csp);
        body.appendChild(clbl);
      } else {
        inputEl = document.createElement("input");
        inputEl.type = itype;
        inputEl.className = "sg-dlg-input";
        inputEl.value = opts.inputValue != null ? String(opts.inputValue) : "";
        inputEl.placeholder = opts.inputPlaceholder || "";
        body.appendChild(inputEl);
      }
    }

    var valBox = document.createElement("div");
    valBox.className = "sg-dlg-validation";
    body.appendChild(valBox);
    dlg.appendChild(body);

    var showConfirm = opts.showConfirmButton !== false && !opts.loading;
    var showCancel = Boolean(opts.showCancelButton);
    var showDeny = Boolean(opts.showDenyButton);
    var destructiveConfirm = showCancel && (opts.icon === "warning" || opts.icon === "error");

    if (showConfirm || showCancel || showDeny) {
      var actions = document.createElement("div");
      actions.className = "sg-dlg-actions";

      if (showCancel) {
        var cancelBtn = document.createElement("button");
        cancelBtn.type = "button";
        cancelBtn.className = "sg-dlg-btn";
        cancelBtn.textContent = opts.cancelButtonText || "Cancel";
        if (destructiveConfirm && !inputEl) cancelBtn.autofocus = true;
        cancelBtn.addEventListener("click", function() {
          dlg._sgResolved = true;
          dlg.close("cancel");
          sendResult(reqId, { isConfirmed: false, isDenied: false, isDismissed: true, value: null, dismiss: "cancel" });
        });
        actions.appendChild(cancelBtn);
      }

      if (showDeny) {
        var denyBtn = document.createElement("button");
        denyBtn.type = "button";
        denyBtn.className = "sg-dlg-btn sg-dlg-btn--deny";
        denyBtn.textContent = opts.denyButtonText || "No";
        denyBtn.addEventListener("click", function() {
          dlg._sgResolved = true;
          dlg.close("deny");
          sendResult(reqId, { isConfirmed: false, isDenied: true, isDismissed: false, value: false, dismiss: "" });
        });
        actions.appendChild(denyBtn);
      }

      if (showConfirm) {
        var confirmBtn = document.createElement("button");
        confirmBtn.type = "button";
        confirmBtn.className = "sg-dlg-btn sg-dlg-btn--confirm";
        confirmBtn.textContent = opts.confirmButtonText || "OK";
        if (opts.confirmButtonColor) confirmBtn.style.backgroundColor = opts.confirmButtonColor;
        if (!destructiveConfirm && !inputEl) confirmBtn.autofocus = true;
        var doConfirm = function() {
          var outVal = true;
          if (inputEl) {
            var curType = String(opts.input || "").toLowerCase();
            if (curType === "radio") {
              var checked = inputEl.querySelector('input[type="radio"]:checked');
              outVal = checked ? checked.value : null;
            } else if (curType === "checkbox") {
              outVal = Boolean(inputEl.checked);
            } else {
              outVal = inputEl.value;
            }
            var err = validateValue(outVal, opts);
            if (err) {
              valBox.textContent = err;
              valBox.style.display = "block";
              return;
            }
          }
          dlg._sgResolved = true;
          dlg.close("confirm");
          sendResult(reqId, { isConfirmed: true, isDenied: false, isDismissed: false, value: outVal, dismiss: "" });
        };
        confirmBtn.addEventListener("click", doConfirm);
        if (inputEl && inputEl.tagName === "INPUT") {
          inputEl.addEventListener("keydown", function(ev) {
            if (ev.key === "Enter") {
              ev.preventDefault();
              doConfirm();
            }
          });
        }
        actions.appendChild(confirmBtn);
      }
      dlg.appendChild(actions);
    }

    if (opts.modal === false) {
      dlg.setAttribute("popover", "manual");
      if (typeof dlg.showPopover === "function") dlg.showPopover();
      else dlg.show();
    } else {
      dlg.showModal();
    }
    if (inputEl && typeof inputEl.focus === "function") {
      setTimeout(function() { try { inputEl.focus(); } catch (e) {} }, 20);
    }
    if (opts.timer && Number(opts.timer) > 0 && !opts.loading) {
      setTimeout(function() {
        if (activeReqId === reqId && dlg.hasAttribute("open")) {
          dlg._sgResolved = true;
          dlg.close("timer");
          sendResult(reqId, { isConfirmed: false, isDenied: false, isDismissed: true, value: null, dismiss: "timer" });
        }
      }, Number(opts.timer));
    }
  }

  function openFilePickerFallback(reqId, opts) {
    opts = opts || {};
    var dlg = ensureDialogEl();
    if (dlg.hasAttribute("open")) {
      var prevReq = activeReqId;
      dlg._sgResolved = true;
      try { dlg.close(""); } catch (e) {}
      if (prevReq) {
        activeReqId = null;
        sendResult(prevReq, { isConfirmed: false, isDenied: false, isDismissed: true, value: null, dismiss: "replaced" });
      }
    }
    dlg._sgResolved = false;
    activeReqId = reqId;
    var mode = opts.mode || "open_file";
    var curDir = opts.directory || "/tmp/demo";
    var selectedPath = opts.defaultName ? (curDir.replace(/\/$/, "") + "/" + opts.defaultName) : "";

    dlg.innerHTML = "";
    var header = document.createElement("div");
    header.className = "sg-dlg-header";
    var h1 = document.createElement("h1");
    h1.id = "sg-dlg-title";
    h1.className = "sg-dlg-title";
    h1.textContent = opts.title || (mode === "save_file" ? "Save File" : mode === "open_folder" ? "Select Folder" : "Select File");
    header.appendChild(h1);
    dlg.appendChild(header);

    var body = document.createElement("div");
    body.className = "sg-dlg-body";
    var pathInput = document.createElement("input");
    pathInput.type = "text";
    pathInput.className = "sg-dlg-input";
    pathInput.value = selectedPath || curDir;
    body.appendChild(pathInput);

    var listBox = document.createElement("div");
    listBox.className = "sg-picker-list";
    var sampleItems = [
      { name: "📄 main.py", path: curDir.replace(/\/$/, "") + "/main.py" },
      { name: "📄 config.json", path: curDir.replace(/\/$/, "") + "/config.json" },
      { name: "📄 notes.md", path: curDir.replace(/\/$/, "") + "/notes.md" },
      { name: "📁 assets/", path: curDir.replace(/\/$/, "") + "/assets" }
    ];
    sampleItems.forEach(function(item) {
      var row = document.createElement("div");
      row.className = "sg-picker-row";
      row.textContent = item.name;
      row.addEventListener("click", function() {
        listBox.querySelectorAll(".sg-picker-row").forEach(function(r) { r.removeAttribute("data-selected"); });
        row.setAttribute("data-selected", "true");
        pathInput.value = item.path;
      });
      listBox.appendChild(row);
    });
    body.appendChild(listBox);
    dlg.appendChild(body);

    var actions = document.createElement("div");
    actions.className = "sg-dlg-actions";
    var cancelBtn = document.createElement("button");
    cancelBtn.type = "button";
    cancelBtn.className = "sg-dlg-btn";
    cancelBtn.textContent = "Cancel";
    cancelBtn.addEventListener("click", function() {
      dlg._sgResolved = true;
      dlg.close("cancel");
      sendResult(reqId, { isConfirmed: false, isDenied: false, isDismissed: true, value: null, dismiss: "cancel" });
    });
    var okBtn = document.createElement("button");
    okBtn.type = "button";
    okBtn.className = "sg-dlg-btn sg-dlg-btn--confirm";
    okBtn.textContent = mode === "save_file" ? "Save" : "Select";
    okBtn.addEventListener("click", function() {
      var v = pathInput.value.trim();
      var out = mode === "open_files" ? (v ? [v] : []) : (v || null);
      dlg._sgResolved = true;
      dlg.close("confirm");
      sendResult(reqId, { isConfirmed: true, isDenied: false, isDismissed: false, value: out, dismiss: "" });
    });
    actions.appendChild(cancelBtn);
    actions.appendChild(okBtn);
    dlg.appendChild(actions);
    dlg.showModal();
  }

  function closeDialog() {
    var dlg = document.getElementById("sg-native-dialog");
    if (dlg && dlg.hasAttribute("open")) {
      var prevReq = activeReqId;
      dlg._sgResolved = true;
      dlg.close("programmatic");
      if (prevReq) {
        activeReqId = null;
        sendResult(prevReq, { isConfirmed: false, isDenied: false, isDismissed: true, value: null, dismiss: "programmatic" });
      }
    }
  }

  function closeAllDialogs() {
    closeDialog();
    document.querySelectorAll(".sg-toast-stack").forEach(function(st) {
      st.innerHTML = "";
    });
  }

  function updateDialog(opts) {
    opts = opts || {};
    var dlg = document.getElementById("sg-native-dialog");
    if (!dlg || !dlg.hasAttribute("open")) return;
    if (opts.title !== undefined) {
      var t = dlg.querySelector("#sg-dlg-title");
      if (t) t.textContent = String(opts.title);
    }
    if (opts.text !== undefined || opts.html !== undefined) {
      var b = dlg.querySelector(".sg-dlg-body");
      if (b) {
        if (opts.html !== undefined) {
          b.innerHTML = String(opts.html);
        } else {
          var p = b.querySelector(".sg-dlg-text");
          if (p) p.textContent = String(opts.text);
          else {
            p = document.createElement("p");
            p.className = "sg-dlg-text";
            p.textContent = String(opts.text);
            b.prepend(p);
          }
        }
      }
    }
    if (opts.confirmButtonText !== undefined) {
      var cb = dlg.querySelector(".sg-dlg-btn--confirm");
      if (cb) cb.textContent = String(opts.confirmButtonText);
    }
  }

  window.SimpleDialogClient = {
    open: openDialog,
    toast: showToast,
    close: closeDialog,
    closeAll: closeAllDialogs,
    update: updateDialog,
    openFilePicker: openFilePickerFallback
  };
})();
</script>
"""


def psq(s: str) -> str:
    """Escape single quotes (including curly variants) for PowerShell single-quoted strings."""
    return re.sub(r"['\u2018\u2019\u201a\u201b]", "''", str(s))


def run_native_file_dialog(mode: str = "open_file", opts: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run the platform's native OS file/folder picker synchronously without requiring a `SimpleWindow`."""
    from .system import pick_file, pick_files, pick_folder, save_file_dialog

    cfg = dict(opts or {})
    m = str(mode or "open_file").strip().lower()
    title = str(cfg.get("title") or ("Select Folder" if m in ("folder", "open_folder") else "Save File" if m in ("save", "save_file") else "Open File"))
    try:
        if m in ("folder", "open_folder"):
            res = pick_folder(title=title)
            return {"status": "ok", "paths": [res]} if res else {"status": "cancel"}
        if m in ("save", "save_file"):
            res = save_file_dialog(title=title, default_name=str(cfg.get("defaultName") or "untitled.txt"))
            return {"status": "ok", "paths": [res]} if res else {"status": "cancel"}
        if m == "open_files" or (m == "open" and cfg.get("multiple")):
            res_list = pick_files(title=title)
            return {"status": "ok", "paths": res_list} if res_list else {"status": "cancel"}
        res = pick_file(title=title)
        return {"status": "ok", "paths": [res]} if res else {"status": "cancel"}
    except Exception:
        return {"status": "unavailable"}


class SimpleDialogs:
    """SweetAlert2-style dialogs, prompts, toasts, and native/fallback file pickers."""

    def __init__(self, window: Any, defaults: dict[str, Any] | None = None) -> None:
        self._window = window
        self._defaults: dict[str, Any] = dict(defaults or {})
        self._pending: dict[str, tuple[threading.Event, list[DialogResult], Callable[[DialogResult], Any] | None]] = {}
        self._lock = threading.Lock()
        self._is_visible: bool = False

    def __getattr__(self, name: str) -> Any:
        snake = camel_to_snake(name)
        if snake != name and hasattr(self, snake):
            return getattr(self, snake)
        raise AttributeError(f"{type(self).__name__!r} has no attribute {name!r}")

    def mixin(self, **defaults: Any) -> SimpleDialogs:
        """Create a child SimpleDialogs pre-configured with reusable option defaults."""
        merged = {**self._defaults, **defaults}
        return SimpleDialogs(self._window, merged)

    def resolve_ipc(self, req_id: str, raw_payload: Any) -> None:
        res = DialogResult.from_payload(raw_payload)
        with self._lock:
            entry = self._pending.pop(str(req_id), None)
            if not self._pending:
                self._is_visible = False
        if not entry:
            return
        ev, box, cb = entry
        box.append(res)
        ev.set()
        if cb is not None:
            invoke_callback(cb, self._window, res)

    def cancel_all_pending(self) -> None:
        with self._lock:
            items = list(self._pending.items())
            self._pending.clear()
            self._is_visible = False
        if getattr(self._window, "is_window_running", False):
            self._window.eval_js("window.SimpleDialogClient && window.SimpleDialogClient.closeAll && window.SimpleDialogClient.closeAll()")
        for _, (ev, box, cb) in items:
            res = DialogResult(is_dismissed=True, dismiss="window_closed")
            box.append(res)
            ev.set()
            if cb is not None:
                invoke_callback(cb, self._window, res)

    close_all = cancel_all_pending

    def _can_block_wait(self) -> bool:
        if not getattr(self._window, "is_window_running", False):
            return False
        ui_tid = getattr(self._window, "_ui_thread_id", None)
        if ui_tid is not None and threading.get_ident() == ui_tid:
            return False
        return True

    def fire(
        self,
        title_or_opts: str | dict[str, Any],
        text: str | Callable[[DialogResult], Any] | None = None,
        icon: str | Callable[[DialogResult], Any] | None = None,
        callback: Callable[[DialogResult], Any] | None = None,
        **extra_opts: Any,
    ) -> DialogResult:
        if callable(text) and callback is None:
            callback = text
            text = None
        if callable(icon) and callback is None:
            callback = icon
            icon = None

        if isinstance(title_or_opts, dict):
            opts = {**self._defaults, **title_or_opts, **extra_opts}
        else:
            opts = {**self._defaults, "title": str(title_or_opts), **extra_opts}
            if text is not None:
                opts["text"] = str(text)
            if icon is not None:
                opts["icon"] = str(icon)

        if not getattr(self._window, "is_window_running", False):
            res = DialogResult(is_confirmed=True, value=opts.get("inputValue", True))
            if callback:
                invoke_callback(callback, self._window, res)
            return res

        req_id = f"dlg_{uuid.uuid4().hex[:12]}"
        ev = threading.Event()
        box: list[DialogResult] = []
        with self._lock:
            self._pending[req_id] = (ev, box, callback)
            if not opts.get("toast"):
                self._is_visible = True

        self._window.eval_js(
            f"window.SimpleDialogClient && window.SimpleDialogClient.open({json.dumps(req_id)}, {json.dumps(opts)})"
        )

        if callback is not None or not self._can_block_wait():
            if opts.get("toast"):
                with self._lock:
                    self._pending.pop(req_id, None)
                    if not self._pending:
                        self._is_visible = False
            return DialogResult(is_confirmed=True, value=opts.get("inputValue", True))

        if ev.wait(timeout=300.0) and box:
            with self._lock:
                if not self._pending:
                    self._is_visible = False
            return box[0]
        with self._lock:
            self._pending.pop(req_id, None)
            if not self._pending:
                self._is_visible = False
        return DialogResult(is_dismissed=True, dismiss="timeout")

    def success(self, title: str, message: str = "", callback: Callable[..., Any] | None = None) -> DialogResult:
        return self.fire({"title": title, "text": message, "icon": "success"}, callback=callback)

    def info(self, title: str, message: str = "", callback: Callable[..., Any] | None = None) -> DialogResult:
        return self.fire({"title": title, "text": message, "icon": "info"}, callback=callback)

    def warn(self, title: str, message: str = "", callback: Callable[..., Any] | None = None) -> DialogResult:
        return self.fire({"title": title, "text": message, "icon": "warning"}, callback=callback)

    warning = warn

    def error(self, title: str, message: str = "", callback: Callable[..., Any] | None = None) -> DialogResult:
        return self.fire({"title": title, "text": message, "icon": "error"}, callback=callback)

    def show_alert(self, message: str, title: str = "Notice", callback: Callable[..., Any] | None = None) -> DialogResult:
        return self.fire({"title": title, "text": message, "icon": "info"}, callback=callback)

    def ask(
        self,
        message: str,
        title: str = "Confirm",
        callback: Callable[[bool], Any] | None = None,
    ) -> bool:
        wrapped_cb = (lambda _w, r: invoke_callback(callback, self._window, bool(r.is_confirmed))) if callback else None
        res = self.fire(
            {
                "title": title,
                "text": message,
                "icon": "question",
                "showCancelButton": True,
                "confirmButtonText": "Yes",
                "cancelButtonText": "Cancel",
            },
            callback=wrapped_cb,
        )
        return bool(res.is_confirmed)

    confirm = ask
    question = ask

    def confirm_delete(
        self,
        what: str = "this item",
        opts: dict[str, Any] | None = None,
        callback: Callable[[bool], Any] | None = None,
    ) -> bool:
        wrapped_cb = (lambda _w, r: invoke_callback(callback, self._window, bool(r.is_confirmed))) if callback else None
        payload = {
            "icon": "warning",
            "title": "Are you sure?",
            "text": f"You are about to delete {what}. This cannot be undone.",
            "showCancelButton": True,
            "confirmButtonText": "Yes, delete it",
            "confirmButtonColor": "#dc3741",
            **(opts or {}),
        }
        res = self.fire(payload, callback=wrapped_cb)
        return bool(res.is_confirmed)

    def prompt(
        self,
        message: str,
        default: str = "",
        title: str = "Input",
        callback: Callable[[str | None], Any] | None = None,
    ) -> str | None:
        wrapped_cb = (
            (lambda _w, r: invoke_callback(callback, self._window, r.value if r.is_confirmed else None))
            if callback
            else None
        )
        res = self.fire(
            {
                "title": title,
                "text": message,
                "input": "text",
                "inputValue": default,
                "showCancelButton": True,
            },
            callback=wrapped_cb,
        )
        return str(res.value) if res.is_confirmed and res.value is not None else None

    show_prompt = prompt

    def input_dialog(
        self,
        input_type: str = "text",
        title: str = "Enter Value",
        opts: dict[str, Any] | None = None,
        callback: Callable[[Any], Any] | None = None,
    ) -> Any:
        merged = {**(opts or {}), "title": title, "input": input_type, "showCancelButton": True}
        wrapped_cb = (
            (lambda _w, r: invoke_callback(callback, self._window, r.value if r.is_confirmed else None))
            if callback
            else None
        )
        res = self.fire(merged, callback=wrapped_cb)
        return res.value if res.is_confirmed else None

    def select_dialog(
        self,
        title: str,
        options: dict[str, str] | list[Any],
        callback: Callable[[Any], Any] | None = None,
    ) -> Any:
        return self.input_dialog("select", title, {"inputOptions": options}, callback=callback)

    def queue_dialogs(
        self,
        steps: list[dict[str, Any]],
        callback: Callable[[list[DialogResult]], Any] | None = None,
    ) -> list[DialogResult]:
        results: list[DialogResult] = []
        for step in steps:
            res = self.fire(step)
            results.append(res)
            if res.is_dismissed:
                break
        if callback:
            invoke_callback(callback, self._window, results)
        return results

    queue = queue_dialogs

    def toast(
        self,
        title_or_opts: str | dict[str, Any],
        timer: int | str = 2600,
        icon: str | None = None,
    ) -> None:
        if isinstance(timer, str):
            if icon is None:
                icon = timer
            timer = 2600
        if isinstance(title_or_opts, dict):
            opts = {"toast": True, "position": "top-end", "timer": timer, **title_or_opts}
        else:
            opts = {"toast": True, "title": str(title_or_opts), "position": "top-end", "timer": int(timer)}
            if icon:
                opts["icon"] = icon
        if getattr(self._window, "is_window_running", False):
            self._window.eval_js(
                f"window.SimpleDialogClient && window.SimpleDialogClient.toast({json.dumps(opts)})"
            )

    def show_loading(self, title: str = "Loading...", text: str = "") -> None:
        if getattr(self._window, "is_window_running", False):
            with self._lock:
                self._is_visible = True
            self._window.eval_js(
                f"window.SimpleDialogClient && window.SimpleDialogClient.open('loading', {json.dumps({'title': title, 'text': text, 'loading': True, 'showConfirmButton': False, 'allowEscapeKey': False})})"
            )

    def close_dialog(self) -> None:
        with self._lock:
            self._is_visible = False
        if getattr(self._window, "is_window_running", False):
            self._window.eval_js("window.SimpleDialogClient && window.SimpleDialogClient.close()")

    close = close_dialog

    def is_visible(self) -> bool:
        with self._lock:
            return bool(self._is_visible or len(self._pending) > 0)

    def update(self, opts: dict[str, Any]) -> SimpleDialogs:
        if getattr(self._window, "is_window_running", False):
            self._window.eval_js(
                f"window.SimpleDialogClient && window.SimpleDialogClient.update && window.SimpleDialogClient.update({json.dumps(opts)})"
            )
        return self

    def safe_bind(self, name: str, fn: Callable[..., Any], target: Any = None) -> bool:
        tgt = target if target is not None else getattr(self._window, "_webview_window", None)
        try:
            if tgt is not None and hasattr(tgt, "bind"):
                tgt.bind(name, fn)
                return True
            if hasattr(self._window, "_event_handlers"):
                self._window._event_handlers[f"ipc_{name}"] = fn
                return True
        except Exception:
            return False
        return False

    def bind_ipc(self, target: Any = None) -> SimpleDialogs:
        self.safe_bind("handleDialogResultIPC", lambda req_id, payload=None: self.resolve_ipc(str(req_id), payload), target=target)
        return self

    def file_dialog(
        self,
        mode: str = "open_file",
        opts: dict[str, Any] | None = None,
        callback: Callable[[Any], Any] | None = None,
    ) -> Any:
        m = str(mode or "open_file").strip().lower()
        cfg = dict(opts or {})
        if m == "open":
            norm = "open_files" if cfg.get("multiple") else "open_file"
        elif m == "save":
            norm = "save_file"
        elif m == "folder":
            norm = "open_folder"
        else:
            norm = m
        return self._run_file_dialog(norm, cfg, callback)

    def _run_file_dialog(
        self,
        mode: str,
        opts: dict[str, Any] | None = None,
        callback: Callable[[Any], Any] | None = None,
    ) -> Any:
        cfg = dict(opts or {})
        native_pref = str(cfg.get("native", "auto")).lower()
        wv = getattr(self._window, "_webview_window", None)
        directory = cfg.get("directory") or (demo_workspace_dir() if is_screenshot_mode() else home_dir())

        if wv is not None and native_pref != "never" and not getattr(self._window, "_is_hosted", False):
            try:
                import webview  # type: ignore

                if mode == "open_file":
                    res = wv.create_file_dialog(webview.OPEN_DIALOG, directory=directory, allow_multiple=False)
                    val = res[0] if res else None
                elif mode == "open_files":
                    res = wv.create_file_dialog(webview.OPEN_DIALOG, directory=directory, allow_multiple=True)
                    val = list(res) if res else []
                elif mode == "save_file":
                    res = wv.create_file_dialog(
                        webview.SAVE_DIALOG,
                        directory=directory,
                        save_filename=cfg.get("defaultName", "untitled.txt"),
                    )
                    val = res[0] if isinstance(res, (list, tuple)) and res else (res or None)
                else:
                    res = wv.create_file_dialog(webview.FOLDER_DIALOG, directory=directory)
                    val = res[0] if res else None
                if callback:
                    invoke_callback(callback, self._window, val)
                return val
            except Exception:
                pass

        if not getattr(self._window, "is_window_running", False):
            default_val: Any = [] if mode == "open_files" else None
            if callback:
                invoke_callback(callback, self._window, default_val)
            return default_val

        req_id = f"fdlg_{uuid.uuid4().hex[:12]}"
        ev = threading.Event()
        box: list[DialogResult] = []
        wrapped_cb = (
            (lambda _w, r: invoke_callback(callback, self._window, r.value if r.is_confirmed else ([] if mode == "open_files" else None)))
            if callback
            else None
        )
        with self._lock:
            self._pending[req_id] = (ev, box, wrapped_cb)
            self._is_visible = True

        self._window.eval_js(
            f"window.SimpleDialogClient && window.SimpleDialogClient.openFilePicker({json.dumps(req_id)}, {json.dumps({'mode': mode, 'title': cfg.get('title', ''), 'directory': directory, 'defaultName': cfg.get('defaultName', '')})})"
        )
        if callback is not None or not self._can_block_wait():
            return [] if mode == "open_files" else None
        if ev.wait(timeout=300.0) and box:
            with self._lock:
                if not self._pending:
                    self._is_visible = False
            r = box[0]
            if r.is_confirmed:
                return r.value
        with self._lock:
            self._pending.pop(req_id, None)
            if not self._pending:
                self._is_visible = False
        return [] if mode == "open_files" else None

    def open_file(self, opts: dict[str, Any] | None = None, callback: Callable[[str | None], Any] | None = None) -> str | None:
        return self._run_file_dialog("open_file", opts, callback)

    def open_files(self, opts: dict[str, Any] | None = None, callback: Callable[[list[str]], Any] | None = None) -> list[str]:
        return self._run_file_dialog("open_files", opts, callback)

    def save_file(self, opts: dict[str, Any] | None = None, callback: Callable[[str | None], Any] | None = None) -> str | None:
        return self._run_file_dialog("save_file", opts, callback)

    def open_folder(self, opts: dict[str, Any] | None = None, callback: Callable[[str | None], Any] | None = None) -> str | None:
        return self._run_file_dialog("open_folder", opts, callback)

    async def ask_async(self, message: str, title: str = "Confirm") -> bool:
        return await asyncio.to_thread(self.ask, message, title)

    async def prompt_async(self, message: str, default: str = "", title: str = "Input") -> str | None:
        return await asyncio.to_thread(self.prompt, message, default, title)
