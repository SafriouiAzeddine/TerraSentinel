/**
 * Zoom-based hierarchical boundary manager:
 * Zoom 4-6: States | Zoom 7-9: Counties | Zoom 10+: Cities & Municipalities
 */
window.ClimaGuardBoundaryManager = (function () {
  let map = null;
  let onSelectGeo = null;

  function getThresholds() {
    return (window.CLIMAGUARD_CONFIG && window.CLIMAGUARD_CONFIG.zoomThresholds) || {
      state_max: 6,
      county_min: 7,
      county_max: 9,
      city_min: 10,
    };
  }

  function updateBreadcrumb() {
    const bc = document.getElementById('geo-breadcrumb');
    const st = window.ClimaGuardState;
    let html = '<button type="button" data-level="us">United States</button>';
    if (st.state && st.state !== 'all') {
      html += ` <span>&rsaquo;</span> <button type="button" data-level="state">${st.state}</button>`;
    }
    if (st.county) {
      html += ` <span>&rsaquo;</span> <button type="button" data-level="county">${st.county} County</button>`;
    }
    if (st.city) {
      html += ` <span>&rsaquo;</span> <span><strong>${st.city}</strong></span>`;
    }
    bc.innerHTML = html;

    bc.querySelectorAll('button').forEach((btn) => {
      btn.addEventListener('click', () => {
        const lvl = btn.dataset.level;
        if (lvl === 'us') {
          window.ClimaGuardFilters.setStateSelection('all');
          window.ClimaGuardBaseMap.resetView();
        } else if (lvl === 'state') {
          window.ClimaGuardState.county = null;
          window.ClimaGuardState.city = null;
          updateBreadcrumb();
          if (onSelectGeo) onSelectGeo(window.ClimaGuardState.state, null);
        }
      });
    });
  }

  async function syncLayersToZoom() {
    if (!map) return;
    const zoom = map.getZoom();
    const t = getThresholds();
    const indicator = document.getElementById('map-layer-indicator');
    const notice = document.getElementById('map-boundary-notice');
    const stAbbr = window.ClimaGuardState.state;

    if (zoom <= t.state_max) {
      indicator.textContent = `Layer: US States (Zoom ${zoom})`;
      notice.textContent = 'Click any state to zoom in and view county boundaries.';
      const showOfficial = !window.ClimaGuardCommunityAlerts || window.ClimaGuardCommunityAlerts.shouldShowOfficialLayer();
      window.ClimaGuardStateLayer.setVisible(map, showOfficial);
      window.ClimaGuardCountyLayer.clear(map);
      window.ClimaGuardCityLayer.clear(map);
    } else if (zoom >= t.county_min && zoom <= t.county_max) {
      indicator.textContent = `Layer: Counties (Zoom ${zoom})`;
      window.ClimaGuardCityLayer.clear(map);
      if (stAbbr && stAbbr !== 'all') {
        await window.ClimaGuardCountyLayer.loadForState(map, stAbbr, (countyName, stateCode) => {
          window.ClimaGuardState.county = countyName;
          window.ClimaGuardState.city = null;
          updateBreadcrumb();
          if (onSelectGeo) onSelectGeo(stateCode, null);
        });
        notice.textContent = `Showing counties for ${stAbbr}. Zoom to ${t.city_min}+ for municipal boundaries.`;
      } else {
        notice.textContent = 'Click a state to load its county boundaries.';
      }
    } else if (zoom >= t.city_min) {
      indicator.textContent = `Layer: Cities / Municipalities (Zoom ${zoom})`;
      await window.ClimaGuardCityLayer.loadForViewport(map, stAbbr, (cityName, stateCode) => {
        window.ClimaGuardState.city = cityName;
        updateBreadcrumb();
        if (onSelectGeo) onSelectGeo(stateCode || stAbbr, cityName);
      });
    }
  }

  return {
    init: async function (leafletMap, selectGeoCallback) {
      map = leafletMap;
      onSelectGeo = selectGeoCallback;

      await window.ClimaGuardStateLayer.render(map, (stateAbbr) => {
        window.ClimaGuardFilters.setStateSelection(stateAbbr);
      });

      map.on('zoomend moveend', () => {
        syncLayersToZoom();
      });

      updateBreadcrumb();
    },
    syncLayersToZoom,
    updateBreadcrumb,
  };
})();
