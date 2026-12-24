/* Shared probe plumbing. No exploitation, no spraying - reporting only. */
(function () {
  "use strict";

  var UA = navigator.userAgent || "";
  var m = UA.match(/PlayStation 5\/(\d+\.\d+)/);

  var pending = [];
  var timer = null;

  function post(payload) {
    var body = JSON.stringify(payload);
    try {
      if (navigator.sendBeacon) {
        var blob = new Blob([body], { type: "application/json" });
        if (navigator.sendBeacon("/api/beacon", blob)) return;
      }
    } catch (e) {}
    try {
      var x = new XMLHttpRequest();
      x.open("POST", "/api/beacon", false);   /* sync: the view may die on the next statement */
      x.setRequestHeader("Content-Type", "application/json");
      x.send(body);
      return;
    } catch (e) {}
    try {
      fetch("/api/beacon", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: body,
        keepalive: true
      });
    } catch (e) {}
  }

  function flush() {
    timer = null;
    if (!pending.length) return;
    var batch = pending.slice();
    pending.length = 0;
    post({ probe: batch[0].probe, event: "batch", data: batch });
  }

  var R = {
    ua: UA,
    firmware: m ? m[1] : "unknown",
    probe: "unset",

    init: function (name) {
      this.probe = name;
      this.event("boot", { href: location.href, fw: this.firmware });
      return this;
    },

    /* Force everything held in the batch out right now. Call before a step
       that might take the web view down. */
    flushNow: function () {
      if (timer) { clearTimeout(timer); timer = null; }
      flush();
    },

    event: function (name, data) {
      /* One POST per event, sent immediately. A crash 10ms later must not take
         the observation with it, so there is nothing held in a queue. */
      this.probe = this.probe || "unset";
      post({ probe: this.probe, event: name, data: data || null, t: Date.now() });
      var el = document.getElementById("log");
      if (el) {
        var line = document.createElement("div");
        line.textContent = name + (data ? " " + safe(data) : "");
        el.appendChild(line);
      }
    },

    /* Run fn, record pass/fail plus the exception text. */
    t: function (name, fn) {
      var t0 = performance.now();
      try {
        var v = fn();
        this.event(name, { ok: true, value: brief(v), ms: +(performance.now() - t0).toFixed(2) });
        return v;
      } catch (e) {
        this.event(name, { ok: false, err: String(e && e.name) + ": " + String(e && e.message).slice(0, 120) });
        return undefined;
      }
    }
  };

  function brief(v) {
    if (v === undefined) return "undefined";
    if (v === null) return null;
    var t = typeof v;
    if (t === "number" || t === "boolean" || t === "string") return String(v).slice(0, 160);
    if (t === "function") return "function";
    try { return Object.prototype.toString.call(v); } catch (e) { return t; }
  }

  function safe(o) {
    try { return JSON.stringify(o).slice(0, 200); } catch (e) { return "[unserialisable]"; }
  }

  window.addEventListener("error", function (e) {
    R.event("js-error", { msg: String(e.message).slice(0, 160), line: e.lineno });
  });

  window.R = R;
})();
