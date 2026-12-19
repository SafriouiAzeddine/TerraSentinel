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

  function safeAlertUrl(value) {
    if (typeof value !== 'string' || !/^https?:\/\//i.test(value.trim())) return '';
    try {
      const url = new URL(value.trim());
      return url.protocol === 'http:' || url.protocol === 'https:' ? url.href : '';
    } catch (err) {
      return '';
    }
  }

  function render(data) {
    const banner = document.getElementById('winter-alerts-banner');
    if (!banner) return;

    if (!data || data.available === false) {
      banner.style.display = 'flex';
      banner.className = 'cg-winter-banner cg-winter-banner-amber';
      banner.innerHTML =
        '<span class="cg-winter-banner-icon" aria-hidden="true">⚠</span>' +
        '<span class="cg-winter-banner-text"><strong>Alerts unavailable</strong></span>';
      return;
    }

    if (!data.count) {
      banner.style.display = 'flex';
      banner.className = 'cg-winter-banner cg-winter-banner-calm';
      banner.innerHTML =
        '<span class="cg-winter-banner-icon" aria-hidden="true">✓</span>' +
        '<span class="cg-winter-banner-text"><strong>No alerts right now</strong></span>';
      return;
    }

    const first = data.alerts[0] || {};
    const redCount = data.alerts.filter((a) => a.level === 'red').length;
    const isRed = redCount > 0 || first.level === 'red';
    const extra = data.count > 1 ? ` (+${data.count - 1} more)` : '';
    const alertUrl = safeAlertUrl(first.url) || 'https://alerts.weather.gov/';

    banner.style.display = 'flex';
    banner.className =
      'cg-winter-banner ' + (isRed ? 'cg-winter-banner-red' : 'cg-winter-banner-amber');
    banner.innerHTML =
      `<a class="cg-winter-banner-link" href="${esc(alertUrl)}" target="_blank" rel="noopener noreferrer">` +
      `<span class="cg-winter-banner-icon" aria-hidden="true">${isRed ? '⚠' : '❄'}</span>` +
      `<span class="cg-winter-banner-text"><strong>${esc(first.event || 'Winter Alert')}</strong> — ${esc(first.area || 'United States')}${esc(extra)}</span></a>`;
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
