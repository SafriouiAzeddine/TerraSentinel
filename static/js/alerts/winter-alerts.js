/**
 * Live NWS winter alerts banner + map outlines.
 *
 * Fetches /api/alerts/winter/ once on load (the backend caches NWS for
 * 5 minutes). Red banner for warnings, amber for watches/advisories, and a
 * friendly "no active winter alerts" line when the country is quiet.
 */
window.ClimaGuardWinterAlerts = (function () {
  function esc(text) {
    const div = document.createElement('div');
    div.textContent = text == null ? '' : String(text);
    return div.innerHTML;
  }

  function render(data) {
    const banner = document.getElementById('winter-alerts-banner');
    if (!banner) return;
    banner.style.display = 'block';

    if (!data || data.available === false) {
      banner.className = 'cg-winter-banner cg-winter-banner-amber';
      banner.innerHTML =
        '<strong>Winter alerts unavailable.</strong> ' +
        esc((data && data.message) ||
            'Live NWS alerts could not be loaded. Check weather.gov for official warnings.');
      return;
    }

    if (!data.count) {
      banner.className = 'cg-winter-banner cg-winter-banner-calm';
      banner.innerHTML =
        '<strong>No active winter alerts</strong> from the National Weather ' +
        'Service right now. A good moment to build your storm plan before ' +
        'the next one.';
      return;
    }

    const redCount = data.alerts.filter((a) => a.level === 'red').length;
    const stateCount = Object.keys(data.by_state || {}).length;
    banner.className =
      'cg-winter-banner ' + (redCount ? 'cg-winter-banner-red' : 'cg-winter-banner-amber');

    const top = data.alerts.slice(0, 3).map((a) =>
      `<li><strong>${esc(a.event)}</strong> — ${esc(a.area)}` +
      (a.expires ? ` <span class="cg-winter-until">until ${esc(a.expires.slice(0, 16).replace('T', ' '))}</span>` : '') +
      '</li>'
    ).join('');

    banner.innerHTML =
      `<strong>${data.count} active NWS winter alert${data.count === 1 ? '' : 's'}` +
      `</strong> in ${stateCount} state${stateCount === 1 ? '' : 's'}` +
      (redCount ? ` (${redCount} warning${redCount === 1 ? '' : 's'})` : '') +
      '. Affected states are outlined on the map.' +
      `<ul class="cg-winter-list">${top}</ul>` +
      '<button type="button" class="cg-btn cg-btn-primary" data-jump-view="plan" ' +
      'style="height:32px;font-size:0.8rem;">Build My Storm Plan</button>';

    // The banner is rendered after app.js binds [data-jump-view], so bind
    // this button by switching the hash, which app.js already honours on
    // load; for in-page clicks, click the matching sidebar item instead.
    const btn = banner.querySelector('[data-jump-view="plan"]');
    if (btn) {
      btn.addEventListener('click', () => {
        const nav = document.querySelector('#sidebar-nav .cg-nav-item[data-view="plan"]');
        if (nav) nav.click();
      });
    }
  }

  async function load() {
    try {
      const resp = await fetch('/api/alerts/winter/');
      const data = await resp.json();
      render(data);
      if (window.ClimaGuardStateLayer && data.by_state) {
        window.ClimaGuardStateLayer.updateWinterAlerts(data.by_state);
      }
      return data;
    } catch (err) {
      render(null);
      return null;
    }
  }

  document.addEventListener('DOMContentLoaded', load);
  return { load, render };
})();
