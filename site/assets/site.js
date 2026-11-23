// Small progressive enhancements. The site works without this file.
// Labels come from data-* attributes in the HTML, so translators never edit JS.
(function () {
  "use strict";

  var root = document.documentElement;
  var body = document.body;

  // Theme toggle: auto -> light -> dark -> auto.
  var toggle = document.querySelector(".theme-toggle");
  if (toggle) {
    var order = ["auto", "light", "dark"];
    var current = function () {
      var t = root.getAttribute("data-theme");
      return t === "light" || t === "dark" ? t : "auto";
    };
    var render = function () {
      var t = current();
      var label = toggle.getAttribute("data-label-" + t) || t;
      toggle.textContent = label;
      toggle.setAttribute("aria-label", (toggle.getAttribute("data-label") || "Theme") + ": " + label);
    };
    toggle.hidden = false;
    render();
    toggle.addEventListener("click", function () {
      var next = order[(order.indexOf(current()) + 1) % order.length];
      if (next === "auto") {
        root.removeAttribute("data-theme");
      } else {
        root.setAttribute("data-theme", next);
      }
      try {
        if (next === "auto") {
          window.localStorage.removeItem("vobank-theme");
        } else {
          window.localStorage.setItem("vobank-theme", next);
        }
      } catch (e) { /* storage blocked: the choice lasts for this page only */ }
      render();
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
