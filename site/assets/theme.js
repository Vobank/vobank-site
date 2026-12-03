// Applies the saved theme before first paint. Stored only in this browser; no cookies.
(function () {
  try {
    var t = window.localStorage.getItem("vobank-theme");
    if (t === "light" || t === "dark" || t === "classic") {
      document.documentElement.setAttribute("data-theme", t);
    }
  } catch (e) { /* storage blocked: follow the system theme */ }
})();
