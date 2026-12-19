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
        weight: 0.9,
        opacity: 0.85,
        color: 'rgba(255, 255, 255, 0.72)',
        fillOpacity: 0.16,
      },
      onEachFeature: (feature, featureLayer) => {
        const p = feature.properties || {};
        const name = p.NAME || p.county_fips || 'County';
        const st = p.state_abbr || stateAbbr;
        const cat = window.ClimaGuardState.category || 'snowfall';
        featureLayer.bindTooltip(`<strong>${name} County</strong> (${st})`, { sticky: true });
        featureLayer.bindPopup(
          `<div class="cg-map-popup">` +
          `<strong>${name} County (${st})</strong>` +
          `<div>Layer: County Boundary</div>` +
          `<div>Phenomenon: ${cat}</div>` +
          `</div>`
        );
        featureLayer.on('click', () => {
          map.fitBounds(featureLayer.getBounds(), { padding: [24, 24], maxZoom: 10 });
          if (onCountyClick) onCountyClick(name, st);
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
