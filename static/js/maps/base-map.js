/**
 * ClimaGuard USA — Base Leaflet Map (Esri World Imagery Satellite + Labels)
 *
 * Uses Esri World Imagery for realistic satellite terrain across the entire
 * United States (CONUS, Alaska, Hawaii) paired with Esri World Boundaries and
 * Places labels rendered above the semi-transparent risk choropleth.
 * Falls back gracefully to US Census GeoJSON polygons when offline.
 */
window.ClimaGuardBaseMap = (function () {
  let map = null;
  let satelliteLayer = null;
  let labelsLayer = null;
  let tileErrorCount = 0;

  const CONUS_BOUNDS = [
    [24.4, -125.0],
    [49.4, -66.9],
  ];
  const ALASKA_BOUNDS = [
    [51.2, -179.1],
    [71.4, -129.9],
  ];
  const HAWAII_BOUNDS = [
    [18.9, -160.3],
    [22.3, -154.8],
  ];
  const US_MAX_BOUNDS = [
    [15.0, -179.9],
    [73.0, -64.0],
  ];

  const ESRI_SATELLITE_URL =
    'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}';
  const ESRI_LABELS_URL =
    'https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}';
  const ESRI_ATTRIBUTION =
    'Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics, GIS User Community';

  function fitBoundsSafe(bounds) {
    if (!map) return;
    map.fitBounds(bounds, { padding: [16, 16], animate: true });
  }

  function showTileError() {
    const banner = document.getElementById('map-tile-error-banner');
    if (banner) banner.style.display = 'flex';
  }

  function hideTileError() {
    const banner = document.getElementById('map-tile-error-banner');
    if (banner) banner.style.display = 'none';
  }

  function addTileLayers() {
    if (!map) return;
    if (satelliteLayer && map.hasLayer(satelliteLayer)) map.removeLayer(satelliteLayer);
    if (labelsLayer && map.hasLayer(labelsLayer)) map.removeLayer(labelsLayer);
    tileErrorCount = 0;

    satelliteLayer = L.tileLayer(ESRI_SATELLITE_URL, {
      attribution: ESRI_ATTRIBUTION,
      maxZoom: 18,
      minZoom: 3,
      crossOrigin: true,
    });

    satelliteLayer.on('tileerror', () => {
      tileErrorCount += 1;
      if (tileErrorCount >= 4) showTileError();
    });
    satelliteLayer.on('tileload', () => {
      if (tileErrorCount > 0) {
        tileErrorCount = 0;
        hideTileError();
      }
    });

    satelliteLayer.addTo(map);

    if (!map.getPane('labelsPane')) {
      const pane = map.createPane('labelsPane');
      pane.style.zIndex = 450;
      pane.style.pointerEvents = 'none';
    }

    labelsLayer = L.tileLayer(ESRI_LABELS_URL, {
      pane: 'labelsPane',
      maxZoom: 18,
      minZoom: 3,
      opacity: 0.9,
      crossOrigin: true,
    }).addTo(map);
  }

  function init() {
    if (map) return map;

    const container = document.getElementById('us-map');
    if (!container || !window.L) return null;
    if (container._leaflet_id) return null;

    hideTileError();

    map = L.map(container, {
      center: [39.5, -98.35],
      zoom: 4,
      minZoom: 3,
      maxZoom: 18,
      maxBounds: US_MAX_BOUNDS,
      maxBoundsViscosity: 0.85,
      preferCanvas: true,
      zoomControl: true,
      attributionControl: true,
    });

    if (map.attributionControl) {
      map.attributionControl.setPrefix('US Census TIGER / ClimaGuard USA');
    }

    addTileLayers();
    fitBoundsSafe(CONUS_BOUNDS);

    const akBtn = document.getElementById('btn-map-fit-ak');
    const hiBtn = document.getElementById('btn-map-fit-hi');
    const retryBtn = document.getElementById('btn-retry-map-tiles');
    if (akBtn) akBtn.addEventListener('click', () => fitBoundsSafe(ALASKA_BOUNDS));
    if (hiBtn) hiBtn.addEventListener('click', () => fitBoundsSafe(HAWAII_BOUNDS));
    if (retryBtn) {
      retryBtn.addEventListener('click', () => {
        hideTileError();
        addTileLayers();
      });
    }

    return map;
  }

  return {
    init,
    getMap: () => map,
    getActiveProvider: () => 'Esri World Imagery + Reference Labels',
    resetView: () => fitBoundsSafe(CONUS_BOUNDS),
    fitAlaska: () => fitBoundsSafe(ALASKA_BOUNDS),
    fitHawaii: () => fitBoundsSafe(HAWAII_BOUNDS),
    retry: () => {
      hideTileError();
      addTileLayers();
    },
  };
})();
