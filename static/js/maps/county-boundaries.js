/**
 * Lazy-loaded US County GeoJSON boundary layer for a selected state (Zoom 7-9).
 */
window.ClimaGuardCountyLayer = (function () {
  let layer = null;
  let loadedState = null;

  async function loadForState(map, stateAbbr, onCountyClick) {
    if (!stateAbbr || stateAbbr === 'all') {
      clear(map);
      return;
    }
    if (loadedState === stateAbbr && layer) {
      if (!map.hasLayer(layer)) map.addLayer(layer);
      return;
    }

    const resp = await fetch(`/api/geospatial/counties/?state=${encodeURIComponent(stateAbbr)}`);
    const geo = await resp.json();
    clear(map);

    const palette = window.ClimaGuardColors.getPalette(window.ClimaGuardState.category);
    layer = L.geoJSON(geo, {
      style: {
        fillColor: palette.moderate,
        weight: 1.2,
        color: palette.critical,
        fillOpacity: 0.24,
      },
      onEachFeature: (feature, featureLayer) => {
        const p = feature.properties || {};
        const name = p.NAME || p.county_fips || 'County';
        featureLayer.bindTooltip(`<strong>${name} County</strong> (${p.state_abbr || stateAbbr})`, { sticky: true });
        featureLayer.on('click', () => {
          map.fitBounds(featureLayer.getBounds(), { padding: [20, 20], maxZoom: 10 });
          if (onCountyClick) onCountyClick(name, p.state_abbr || stateAbbr);
        });
      },
    }).addTo(map);

    loadedState = stateAbbr;
  }

  function clear(map) {
    if (layer && map.hasLayer(layer)) {
      map.removeLayer(layer);
    }
    layer = null;
    loadedState = null;
  }

  return {
    loadForState,
    clear,
  };
})();
