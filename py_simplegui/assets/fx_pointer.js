(function (win) {
  var doc = win.document;
  if (doc.__fxPointer) return doc.__fxPointer;
  var TARGETS = ".fx-button,button.rad-button,button.rad-dropdown-btn,.designer-control[data-ctype=\"button\"],.fx-card,.rad-card,.rad-kpi-card,.sg-kpi-card,.designer-control[data-ctype=\"card\"],.fx-panel,fieldset,.simplegui-card,[data-card],.designer-control[data-ctype=\"panel\"],.designer-control[data-ctype=\"groupbox\"]";
  var TILT = ".fx-card,.rad-card,.rad-kpi-card,.sg-kpi-card,.designer-control[data-ctype=\"card\"]";
  var MAGNET = ".fx-nav > *,.fx-toolbar > *,.rad-toolbar > *";
  var BARS = ".fx-nav,.rad-tabs-bar";
  var root = doc.documentElement, nav = win.navigator || {};
  var ua = ((nav.userAgent || "") + " " + (nav.platform || "")).toLowerCase().replace(/like\s+android/g, "");
  if ((/\blinux\b|\bx11\b|\bwayland\b|\bubuntu\b/.test(ua) && !/\bandroid\b/.test(ua))) { if (!root.hasAttribute("data-platform")) root.setAttribute("data-platform", "linux"); if (root.classList) root.classList.add("rad-linux"); }
  else if (/\bwin(dows|32|64)\b/.test(ua)) { if (!root.hasAttribute("data-platform")) root.setAttribute("data-platform", "windows"); if (root.classList) root.classList.add("rad-windows"); }
  else if (/\bmac(intosh|os|\s+os\s+x)\b/.test(ua)) { if (!root.hasAttribute("data-platform")) root.setAttribute("data-platform", "macos"); if (root.classList) root.classList.add("rad-macos"); }
  var pending = null, raf = 0, current = null, cur = {};
  var mm = function (q) { try { return !!(win.matchMedia && win.matchMedia(q).matches); } catch (_) { return false; } };
  var forced = mm("(forced-colors: active)");
  var low = forced || mm("(prefers-reduced-transparency: reduce)") || !!(nav.connection && nav.connection.saveData) || (nav.hardwareConcurrency > 0 && nav.hardwareConcurrency <= 2) || (nav.deviceMemory > 0 && nav.deviceMemory <= 2) || root.getAttribute("data-fx-tier") === "low";
  function downgrade(off) {
    low = true; root.setAttribute("data-fx-tier", "low");
    if (root.getAttribute("data-fx") === "on") root.setAttribute("data-fx", off ? "off" : "reduced");
  }
  if (low && root.hasAttribute("data-fx")) downgrade(forced);
  // The page switch is <html data-fx="on">; the Designer turns it on for single regions instead.
  function on(t) { return !low && (root.getAttribute("data-fx") === "on" || !!(t && t.closest && t.closest('[data-fx="on"]'))); }
  function clear(el) {
    if (!el) return;
    var s = el.style;
    s.removeProperty("--fx-pointer-x"); s.removeProperty("--fx-pointer-y");
    s.removeProperty("--fx-tilt-x"); s.removeProperty("--fx-tilt-y");
    s.removeProperty("--fx-mag-x"); s.removeProperty("--fx-mag-y");
  }
  function put(el, name, value) {
    if (cur[name] === value) return;
    cur[name] = value;
    el.style.setProperty(name, value);
  }
  function frame() {
    raf = 0;
    var e = pending; pending = null;
    if (!e || !on(e.target)) return;
    var t = e.target;
    var el = t && t.closest ? (t.closest(MAGNET) || t.closest(TARGETS)) : null;
    if (el !== current) { clear(current); current = el; cur = {}; }
    if (!el) return;
    var r = el.getBoundingClientRect();
    if (!r.width || !r.height) return;
    var x = e.clientX - r.left, y = e.clientY - r.top;
    put(el, "--fx-pointer-x", (Math.round(x * 10) / 10) + "px");
    put(el, "--fx-pointer-y", (Math.round(y * 10) / 10) + "px");
    if (el.matches(TILT)) {
      put(el, "--fx-tilt-x", (Math.round((0.5 - y / r.height) * 8 * 10) / 10) + "deg");
      put(el, "--fx-tilt-y", (Math.round((x / r.width - 0.5) * 8 * 10) / 10) + "deg");
    }
    if (el.matches(MAGNET)) {
      var mx = Math.max(-1, Math.min(1, (x - r.width / 2) / (r.width / 2)));
      var my = Math.max(-1, Math.min(1, (y - r.height / 2) / (r.height / 2)));
      put(el, "--fx-mag-x", (Math.round(mx * 6 * 2) / 2) + "px");
      put(el, "--fx-mag-y", (Math.round(my * 6 * 2) / 2) + "px");
    }
  }
  function move(e) {
    if (e.pointerType === "touch" || !on(e.target)) return;
    pending = e;
    if (!raf) raf = win.requestAnimationFrame(frame);
  }
  function leave(e) {
    if (e.target === current || e.target === doc || e.target === root) { clear(current); current = null; cur = {}; }
  }
  function pill(bar) {
    var active = bar.querySelector('[aria-selected="true"],[data-active="true"],.is-active,.active');
    if (!active && bar.getAttribute("data-value") != null) {
      var kids = bar.children;
      for (var i = 0; i < kids.length; i++) if (kids[i].getAttribute("data-tab") === bar.getAttribute("data-value")) { active = kids[i]; break; }
    }
    if (!active) active = bar.firstElementChild;
    if (!active) return;
    bar.style.setProperty("--fx-pill-x", active.offsetLeft + "px");
    bar.style.setProperty("--fx-pill-w", String(active.offsetWidth));
    bar.setAttribute("data-fx-pill", "");
  }
  function pills() {
    var bars = doc.querySelectorAll(BARS);
    for (var i = 0; i < bars.length; i++) if (on(bars[i])) pill(bars[i]);
  }
  function click(e) {
    var bar = e.target && e.target.closest ? e.target.closest(BARS) : null;
    if (bar && on(bar)) win.requestAnimationFrame(function () { pill(bar); });
  }
  var opts = { passive: true };
  doc.addEventListener("pointermove", move, opts);
  doc.addEventListener("pointerleave", leave, { passive: true, capture: true });
  doc.addEventListener("click", click, opts);
  if (doc.readyState === "loading") doc.addEventListener("DOMContentLoaded", pills, { once: true }); else pills();
  var api = {
    refresh: pills,
    dispose: function () {
      doc.removeEventListener("pointermove", move, opts);
      doc.removeEventListener("pointerleave", leave, { passive: true, capture: true });
      doc.removeEventListener("click", click, opts);
      doc.removeEventListener("DOMContentLoaded", pills);
      if (raf) win.cancelAnimationFrame(raf);
      clear(current); current = null; pending = null; raf = 0;
      delete doc.__fxPointer;
    }
  };
  doc.__fxPointer = api;
  return api;
})(window);
