// Theme: light is the site default; dark only if the visitor chose it with the toggle.
// Loaded in <head> without defer so data-theme is set before first paint.
(function () {
  const root = document.documentElement;

  function saved() {
    try { return localStorage.getItem("theme"); } catch (e) { return null; }
  }

  function apply(theme) {
    root.setAttribute("data-theme", theme);
    const btn = document.querySelector(".theme-toggle");
    if (!btn) return;
    const dark = theme === "dark";
    btn.textContent = dark ? "[light]" : "[dark]";
    btn.setAttribute("aria-pressed", dark ? "true" : "false");
  }

  apply(saved() || "light");

  document.addEventListener("DOMContentLoaded", function () {
    apply(root.getAttribute("data-theme"));
    const btn = document.querySelector(".theme-toggle");
    if (!btn) return;
    btn.addEventListener("click", function () {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      try { localStorage.setItem("theme", next); } catch (e) { /* private mode */ }
      apply(next);
    });
  });
})();
