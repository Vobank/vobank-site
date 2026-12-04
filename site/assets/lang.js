// Root page: send the visitor to their browser's language if the site has it.
// Uses only navigator.languages (never leaves the browser). Opening
// index.html#choose shows the list instead, so "All languages" links work.
(function () {
  if (window.location.hash === "#choose") { return; }
  var go = function () {
    var links = document.querySelectorAll("a[data-lang]");
    var have = {};
    var base = {};  // "zh" -> zh-CN, "pt" -> pt-BR: a browser that says zh-TW or pt-PT still gets the closest page
    Array.prototype.forEach.call(links, function (a) {
      var code = a.getAttribute("data-lang").toLowerCase();
      have[code] = a.getAttribute("href");
      if (!base[code.split("-")[0]]) { base[code.split("-")[0]] = a.getAttribute("href"); }
    });
    var wanted = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language || "en"];
    for (var i = 0; i < wanted.length; i++) {
      var tag = String(wanted[i] || "").toLowerCase();
      var target = have[tag] || have[tag.split("-")[0]] || base[tag.split("-")[0]];
      if (target) { window.location.replace(target); return; }
    }
    if (have.en) { window.location.replace(have.en); }
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", go);
  } else {
    go();
  }
})();
