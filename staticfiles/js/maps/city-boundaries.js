/**
 * Lazy-loaded Municipal / City administrative polygon boundaries via US Census TIGERweb (Zoom 10+).
 * Never invents city boundaries; informs user if no incorporated municipal boundary exists in view.
 */
window.ClimaGuardCityLayer = (function () {
  let layer = null;

  async function loadForViewport(map, stateAbbr, onCityClick) {
    const bounds = map.getBounds();
    const params = new URLSearchParams({
      west: bounds.getWest().toFixed(4),
      south: bounds.getSouth().toFixed(4),
      east: bounds.getEast().toFixed(4),
      north: bounds.getNorth().toFixed(4),
    });
    if (stateAbbr && stateAbbr !== 'all') {
      params.set('state', stateAbbr);
    }

    const noticeEl = document.getElementById('map-boundary-notice');
    noticeEl.textContent = 'Loading municipal boundaries from US Census TIGERweb...';

    const resp = await fetch(`/api/geospatial/cities/?${params.toString()}`);
    const data = await resp.json();
    clear(map);

    if (!data.has_municipal_boundaries || !data.features || data.features.length === 0) {
      noticeEl.textContent = data.error || 'No incorporated city/municipal boundary polygons available in this zoomed area.';
      return;
    }

    const palette = window.ClimaGuardColors.getPalette(window.ClimaGuardState.category);
    layer = L.geoJSON(data, {
      style: {
        fillColor: palette.high,
        weight: 1.5,
        opacity: 0.9,
        dashArray: '4 3',
        color: '#E6F7FF',
        fillOpacity: 0.18,
      },
      onEachFeature: (feature, featureLayer) => {
        const p = feature.properties || {};
        const cityName = p.city_name || p.NAME || 'Municipality';
        const stAbbr = p.state_abbr || stateAbbr || '';
        featureLayer.bindTooltip(`<strong>${cityName}</strong> (${stAbbr})<br>Municipal Boundary`, { sticky: true });
        featureLayer.bindPopup(
          `<div class="cg-map-popup">` +
          `<strong>${cityName} (${stAbbr})</strong>` +
          `<div>Municipal Boundary (US Census TIGERweb)</div>` +
          `</div>`
        );
        featureLayer.on('click', () => {
          map.fitBounds(featureLayer.getBounds(), { padding: [24, 24], maxZoom: 12 });
          if (onCityClick) onCityClick(cityName, stAbbr);
        });
      },
    }).addTo(map);

    noticeEl.textContent = `Showing ${data.features.length} incorporated municipal boundaries (US Census TIGERweb).`;
  }

  function clear(map) {
    if (layer && map.hasLayer(layer)) {
      map.removeLayer(layer);
    }
    layer = null;
  }

  return {
    loadForViewport,
    clear,
  };
})();
