// Flight recorder replay demo. Reads a redacted replay file (same origin only)
// and steps through it. Every string from the file is inserted with textContent,
// never as HTML.
(function () {
  "use strict";

  var box = document.getElementById("replay");
  if (!box) { return; }

  var lang = (document.documentElement.getAttribute("lang") || "en").toLowerCase();
  var $ = function (id) { return document.getElementById(id); };
  var label = function (name, fallback) { return box.getAttribute("data-" + name) || fallback; };

  var ui = {
    controls: $("replay-controls"),
    play: $("replay-play"),
    prev: $("replay-prev"),
    next: $("replay-next"),
    reset: $("replay-reset"),
    speed: $("replay-speed"),
    scrub: $("replay-scrub"),
    phase: $("replay-phase"),
    clock: $("replay-clock"),
    readyText: $("replay-ready-text"),
    readyFill: $("replay-ready-fill"),
    limitText: $("replay-limit-text"),
    limitFill: $("replay-limit-fill"),
    goal: $("replay-goal"),
    log: $("replay-log"),
    live: $("replay-live"),
    error: $("replay-error"),
    notice: $("replay-notice")
  };

  var pick = function (obj) {
    if (obj === null || obj === undefined) { return ""; }
    if (typeof obj === "string") { return obj; }
    if (Object.prototype.hasOwnProperty.call(obj, lang)) { return String(obj[lang]); }
    var base = lang.split("-")[0];
    if (Object.prototype.hasOwnProperty.call(obj, base)) { return String(obj[base]); }
    return obj.en !== undefined ? String(obj.en) : "";
  };

  var fmtTime = function (s) {
    s = Math.max(0, Math.floor(Number(s) || 0));
    var h = Math.floor(s / 3600);
    var m = Math.floor((s % 3600) / 60);
    return "+" + h + ":" + (m < 10 ? "0" : "") + m;
  };

  var clamp = function (n, lo, hi) {
    n = Number(n);
    if (!isFinite(n)) { return lo; }
    return Math.min(hi, Math.max(lo, n));
  };

  var data = null;
  var items = [];
  var idx = 0;
  var timer = null;

  var kindLabel = function (kind) {
    return data.kinds && data.kinds[kind] ? pick(data.kinds[kind]) : String(kind);
  };

  var announce = function () {
    var ev = data.events[idx];
    ui.live.textContent = (idx + 1) + "/" + data.events.length + " · " + fmtTime(ev.t) + " · " +
      kindLabel(ev.kind) + ": " + pick(ev.text);
  };

  var show = function (i, speak) {
    var n = data.events.length;
    idx = clamp(Math.round(i), 0, n - 1);
    var ev = data.events[idx];
    items.forEach(function (li, k) {
      li.hidden = k > idx;
      li.classList.toggle("current", k === idx);
      if (k === idx) { li.setAttribute("aria-current", "step"); } else { li.removeAttribute("aria-current"); }
    });
    var total = clamp(data.run && data.run.bar_total, 1, 1000);
    var ready = clamp(ev.readiness, 0, total);
    var pct = Math.round((ready / total) * 100);
    ui.readyText.textContent = ready + "/" + total + " · " + pct + "%";
    ui.readyFill.style.width = pct + "%";
    var lim = clamp(ev.limit5h, 0, 100);
    ui.limitText.textContent = Math.round(lim) + "%";
    ui.limitFill.style.width = lim + "%";
    ui.phase.textContent = kindLabel(ev.kind);
    ui.clock.textContent = fmtTime(ev.t);
    ui.scrub.value = String(idx);
    ui.scrub.setAttribute("aria-valuetext", (idx + 1) + "/" + n + " · " + fmtTime(ev.t) + " · " + kindLabel(ev.kind));
    ui.prev.disabled = idx === 0;
    ui.next.disabled = idx === n - 1;
    var current = items[idx];
    if (current && ui.log.scrollHeight > ui.log.clientHeight) {
      ui.log.scrollTop = Math.max(0, current.offsetTop - ui.log.offsetTop - ui.log.clientHeight + current.offsetHeight + 8);
    }
    if (speak) { announce(); }
  };

  var stop = function () {
    if (timer !== null) { window.clearInterval(timer); timer = null; }
    ui.play.setAttribute("aria-pressed", "false");
    ui.play.textContent = label("play", "Play");
  };

  var start = function () {
    if (idx >= data.events.length - 1) { show(0, false); }
    var speed = clamp(ui.speed.value, 1, 8);
    ui.play.setAttribute("aria-pressed", "true");
    ui.play.textContent = label("pause", "Pause");
    timer = window.setInterval(function () {
      if (idx >= data.events.length - 1) { stop(); announce(); return; }
      show(idx + 1, false);
    }, 1600 / speed);
  };

  var build = function () {
    ui.goal.textContent = pick(data.run && data.run.goal);
    ui.notice.textContent = pick(data.notice);
    ui.log.textContent = "";
    items = data.events.map(function (ev) {
      var li = document.createElement("li");
      var time = document.createElement("span");
      time.className = "replay-time";
      time.textContent = fmtTime(ev.t);
      var body = document.createElement("span");
      var kind = document.createElement("span");
      kind.className = "kind kind-" + String(ev.kind).replace(/[^a-z0-9-]/gi, "");
      kind.textContent = kindLabel(ev.kind);
      body.appendChild(kind);
      body.appendChild(document.createTextNode(pick(ev.text)));
      li.appendChild(time);
      li.appendChild(body);
      ui.log.appendChild(li);
      return li;
    });
    ui.scrub.max = String(data.events.length - 1);
    ui.controls.hidden = false;
    show(0, false);
  };

  ui.play.addEventListener("click", function () {
    if (timer !== null) { stop(); announce(); } else { start(); }
  });
  ui.prev.addEventListener("click", function () { stop(); show(idx - 1, true); });
  ui.next.addEventListener("click", function () { stop(); show(idx + 1, true); });
  ui.reset.addEventListener("click", function () { stop(); show(0, true); });
  ui.scrub.addEventListener("input", function () { stop(); show(Number(ui.scrub.value), true); });
  ui.speed.addEventListener("change", function () {
    if (timer !== null) { stop(); start(); }
  });

  var src = box.getAttribute("data-src");
  if (!window.fetch || !src) {
    ui.error.hidden = false;
    return;
  }
  window.fetch(src, { credentials: "omit", cache: "no-store" })
    .then(function (r) {
      if (!r.ok) { throw new Error("HTTP " + r.status); }
      return r.json();
    })
    .then(function (json) {
      if (!json || !Array.isArray(json.events) || json.events.length === 0) {
        throw new Error("no events");
      }
      data = json;
      build();
    })
    .catch(function () {
      ui.error.hidden = false;
    });
})();
