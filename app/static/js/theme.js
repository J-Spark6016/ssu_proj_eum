// Load synchronously before stylesheets to apply the theme before first paint.
(function () {
  "use strict";
  var key = "eum-theme";
  var preference = null;
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  function valid(value) { return value === "light" || value === "dark"; }
  try {
    var saved = window.localStorage.getItem(key);
    if (valid(saved)) preference = saved;
  } catch (_) { /* Storage may be unavailable; keep the selection in memory. */ }

  function current() { return preference || (media && media.matches ? "dark" : "light"); }
  function syncControls() {
    document.querySelectorAll("img[data-theme-light][data-theme-dark]").forEach(function (img) {
      var src = img.getAttribute(current() === "dark" ? "data-theme-dark" : "data-theme-light");
      if (img.getAttribute("src") !== src) img.setAttribute("src", src);
    });
    document.querySelectorAll("[data-theme-toggle]").forEach(function (button) {
      var dark = current() === "dark";
      button.setAttribute("aria-label", dark ? "라이트 모드로 전환" : "다크 모드로 전환");
      button.setAttribute("title", dark ? "라이트 모드로 전환" : "다크 모드로 전환");
    });
  }
  function apply() {
    var theme = current();
    var previous = document.documentElement.getAttribute("data-theme");
    document.documentElement.setAttribute("data-theme", theme);
    document.documentElement.style.colorScheme = theme;
    syncControls();
    if (previous !== theme) {
      window.dispatchEvent(new CustomEvent("eum:themechange", { detail: { theme: theme } }));
    }
  }
  function setPreference(value) {
    if (value !== null && !valid(value)) return;
    preference = value;
    try {
      if (value === null) window.localStorage.removeItem(key);
      else window.localStorage.setItem(key, value);
    } catch (_) { /* Rendering and toggling do not depend on persistent storage. */ }
    apply();
  }
  window.EUMTheme = {
    getTheme: current,
    getPreference: function () { return preference; },
    setPreference: setPreference,
    sync: syncControls
  };
  apply();
  if (media) {
    var onSystemChange = function () { if (preference === null) apply(); };
    if (media.addEventListener) media.addEventListener("change", onSystemChange);
    else if (media.addListener) media.addListener(onSystemChange);
  }
  window.addEventListener("storage", function (event) {
    if (event.key !== key && event.key !== null) return;
    // sessionStorage events must not overwrite the site's theme preference.
    try { if (event.storageArea && event.storageArea !== window.localStorage) return; } catch (_) { return; }
    preference = valid(event.newValue) ? event.newValue : null;
    apply();
  });
  document.addEventListener("DOMContentLoaded", syncControls);
  if (window.MutationObserver) {
    new window.MutationObserver(syncControls).observe(document.documentElement, { childList: true, subtree: true });
  }
  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-theme-toggle]");
    if (button && !button.disabled) setPreference(current() === "dark" ? "light" : "dark");
  });
})();
