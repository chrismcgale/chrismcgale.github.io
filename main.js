// Repository URLs. Change a URL here only. A link with data-repo="<key>" gets it.
// After a change, increase the ?v= value of main.js in the pages that use data-repo.
const REPOS = {
  voxelrake: "https://github.com/chrismcgale/voxelRake",
  oxide: "https://github.com/chrismcgale/oxideVpn",
  klens: "https://github.com/chrismcgale/kLens",
  parallax: "https://github.com/chrismcgale/parallax",
  acro: "https://github.com/chrismcgale/AcroEngine",
  dogfight: "https://github.com/chrismcgale/dogfight",
  pluck: "https://github.com/chrismcgale/pluck",
};
document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll("a[data-repo]").forEach(function (a) {
    a.href = REPOS[a.dataset.repo] || a.href;
  });
});

// Theme: warm-paper light is primary; dark honors saved choice or system preference.
(function () {
  const root = document.documentElement;

  function apply(theme) {
    root.setAttribute("data-theme", theme);
    const btn = document.querySelector(".theme-toggle");
    if (btn) btn.textContent = theme === "dark" ? "[light]" : "[dark]";
  }

  // Light is the site's default; dark only if the visitor chose it here.
  const saved = localStorage.getItem("theme");
  apply(saved || "light");

  document.addEventListener("DOMContentLoaded", function () {
    apply(root.getAttribute("data-theme"));
    const btn = document.querySelector(".theme-toggle");
    if (!btn) return;
    btn.addEventListener("click", function () {
      const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      localStorage.setItem("theme", next);
      apply(next);
    });
  });
})();
