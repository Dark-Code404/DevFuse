(function () {
  'use strict';

  var THEMES = { light: true, dark: true };
  var ICON_CLASSES = {
    light: 'fas fa-moon',
    dark:  'fas fa-sun'
  };

  function getSavedTheme() {
    try {
      var raw = localStorage.getItem('df-theme');
      return THEMES[raw] ? raw : 'light';
    } catch (e) {
      return 'light';
    }
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    var icon = document.getElementById('theme-icon');
    if (icon) {
      icon.className = ICON_CLASSES[theme];
    }
  }

  function saveTheme(theme) {
    try {
      localStorage.setItem('df-theme', theme);
    } catch (e) {}
  }

  // Apply theme immediately (html element exists even before DOM is ready)
  applyTheme(getSavedTheme());

  // Attach button listener once DOM is ready
  document.addEventListener('DOMContentLoaded', function () {
    applyTheme(getSavedTheme()); // sync icon now that #theme-icon exists

    var btn = document.getElementById('theme-toggle');
    if (!btn) return;

    btn.addEventListener('click', function () {
      var current = document.documentElement.getAttribute('data-theme');
      var next = (current === 'dark') ? 'light' : 'dark';
      applyTheme(next);
      saveTheme(next);
    });
  });

})();