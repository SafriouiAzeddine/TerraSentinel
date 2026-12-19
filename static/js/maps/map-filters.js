/**
 * Map mode switcher (Observed | Historical Risk | Next 7 Days Predicted).
 */
window.ClimaGuardMapFilters = (function () {
  function init(onModeChange) {
    const btns = document.querySelectorAll('[data-map-mode]');
    btns.forEach((btn) => {
      btn.addEventListener('click', () => {
        btns.forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        window.ClimaGuardState.mapMode = btn.dataset.mapMode;
        if (onModeChange) onModeChange(window.ClimaGuardState.mapMode);
      });
    });
  }

  return { init };
})();
