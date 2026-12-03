// Small progressive enhancements. The site works without this file.
// Labels come from data-* attributes in the HTML, so translators never edit JS.
(function () {
  "use strict";

  var root = document.documentElement;
  var body = document.body;

  // Look menu: Colour (default, follows the system light/dark), Classic (the original warm palette), White, Black. The choice is remembered in this
  // browser only (localStorage "vobank-theme"; theme.js applies it before first paint).
  var toggle = document.querySelector(".theme-toggle");
  if (toggle) {
    var order = ["auto", "classic", "light", "dark"];
    var current = function () {
      var t = root.getAttribute("data-theme");
      return t === "light" || t === "dark" || t === "classic" ? t : "auto";
    };
    var label = function (t) { return toggle.getAttribute("data-label-" + t) || t; };
    var menu = document.createElement("div");
    menu.className = "theme-menu";
    menu.setAttribute("role", "menu");
    menu.hidden = true;
    var items = order.map(function (t) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "theme-opt theme-opt-" + t;
      b.setAttribute("role", "menuitemradio");
      b.textContent = label(t);
      b.addEventListener("click", function () { choose(t); close(); toggle.focus(); });
      menu.appendChild(b);
      return b;
    });
    var render = function () {
      var t = current();
      toggle.textContent = (toggle.getAttribute("data-label") || "Look") + ": " + label(t);
      toggle.setAttribute("aria-haspopup", "menu");
      items.forEach(function (b, i) { b.setAttribute("aria-checked", order[i] === t ? "true" : "false"); });
    };
    var choose = function (t) {
      if (t === "auto") { root.removeAttribute("data-theme"); } else { root.setAttribute("data-theme", t); }
      try {
        if (t === "auto") { window.localStorage.removeItem("vobank-theme"); } else { window.localStorage.setItem("vobank-theme", t); }
      } catch (e) { /* storage blocked: the choice lasts for this page only */ }
      render();
    };
    var open = function () { menu.hidden = false; toggle.setAttribute("aria-expanded", "true"); items[order.indexOf(current())].focus(); };
    var close = function () { menu.hidden = true; toggle.setAttribute("aria-expanded", "false"); };
    var wrap = document.createElement("div");
    wrap.className = "theme-wrap";
    toggle.parentNode.insertBefore(wrap, toggle);
    wrap.appendChild(toggle);
    wrap.appendChild(menu);
    toggle.hidden = false;
    toggle.setAttribute("aria-expanded", "false");
    render();
    toggle.addEventListener("click", function () { if (menu.hidden) { open(); } else { close(); } });
    document.addEventListener("click", function (e) { if (!wrap.contains(e.target)) { close(); } });
    wrap.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && !menu.hidden) { close(); toggle.focus(); return; }
      if (menu.hidden || (e.key !== "ArrowDown" && e.key !== "ArrowUp")) { return; }
      e.preventDefault();
      var i = items.indexOf(document.activeElement);
      var n = e.key === "ArrowDown" ? (i + 1) % items.length : (i - 1 + items.length) % items.length;
      items[n].focus();
    });
  }

  // Copy buttons for command blocks (only where the Clipboard API is available).
  if (navigator.clipboard && window.isSecureContext) {
    var copyLabel = body.getAttribute("data-copy") || "Copy";
    var copiedLabel = body.getAttribute("data-copied") || "Copied";
    var blocks = document.querySelectorAll(".codeblock");
    Array.prototype.forEach.call(blocks, function (block) {
      var pre = block.querySelector("pre");
      if (!pre) { return; }
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "copy-btn";
      btn.textContent = copyLabel;
      btn.addEventListener("click", function () {
        navigator.clipboard.writeText(pre.textContent.replace(/\n$/, "")).then(function () {
          btn.textContent = copiedLabel;
          window.setTimeout(function () { btn.textContent = copyLabel; }, 1800);
        }, function () { /* clipboard refused: the text is still selectable */ });
      });
      block.appendChild(btn);
    });
  }
})();
