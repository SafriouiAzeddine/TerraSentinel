/**
 * US State GeoJSON boundary layer with choropleth styling for Observed, Risk, and 7-Day Predicted modes.
 */
window.ClimaGuardStateLayer = (function () {
  let geoJsonData = null;
  let layer = null;
  let statsByAbbr = {};
  let predByAbbr = {};
  let winterAlertsByAbbr = {};

  function getColorForScore(score, mode) {
    if (score === null || score === undefined) return '#D4D2C3';
    const category = window.ClimaGuardState.category || 'drought';
    return window.ClimaGuardColors.getRiskColorByScore(category, score);
  }

  function styleFeature(feature) {
    const abbr = feature.properties.state_abbr;
    const mode = window.ClimaGuardState.mapMode;
    const isSelected = window.ClimaGuardState.state === abbr;

    let fillColor = '#cbd5e1';
    if (mode === 'predicted') {
      const p = predByAbbr[abbr];
      fillColor = p ? getColorForScore(p.peak_risk_score, 'predicted') : '#cbd5e1';
    } else if (mode === 'risk') {
      const s = statsByAbbr[abbr];
      fillColor = s ? getColorForScore(s.high_risk_rate, 'risk') : '#e2e8f0';
    } else {
      const s = statsByAbbr[abbr];
      fillColor = s ? getColorForScore(s.avg_severity, 'observed') : '#e2e8f0';
    }

    // States under an active NWS winter alert get a red/amber outline,
    // whatever the fill mode is.
    const winterAlert = winterAlertsByAbbr[abbr];
    return {
      fillColor,
      weight: winterAlert ? 3.2 : (isSelected ? 2.8 : 1.1),
      opacity: 1,
      color: winterAlert
        ? (winterAlert.level === 'red' ? '#D83A32' : '#EF8B28')
        : (isSelected ? '#0f172a' : '#ffffff'),
      dashArray: mode === 'predicted' ? '4 2' : null,
      fillOpacity: isSelected ? 0.8 : 0.68,
    };
  }

  async function ensureLoaded() {
    if (!geoJsonData) {
      const resp = await fetch('/api/geospatial/states/');
      geoJsonData = await resp.json();
    }
    return geoJsonData;
  }

  async function render(map, onStateClick) {
    const data = await ensureLoaded();
    if (layer) {
      map.removeLayer(layer);
    }

    layer = L.geoJSON(data, {
      style: styleFeature,
      onEachFeature: (feature, featureLayer) => {
        const props = feature.properties;
        const abbr = props.state_abbr;
        const name = props.state_name || props.name;

        featureLayer.on({
          mouseover: (e) => {
            e.target.setStyle({ weight: 2.5, color: '#0f172a', fillOpacity: 0.85 });
          },
          mouseout: (e) => {
            layer.resetStyle(e.target);
          },
          click: () => {
            map.fitBounds(featureLayer.getBounds(), { padding: [20, 20], maxZoom: 7 });
            if (onStateClick) onStateClick(abbr, name);
          },
        });

        featureLayer.bindTooltip(() => buildTooltipHtml(abbr, name), { sticky: true });
      },
    }).addTo(map);
  }

  function buildTooltipHtml(abbr, name) {
    const winterAlert = winterAlertsByAbbr[abbr];
    const alertHtml = winterAlert
      ? `<br><strong style="color:${winterAlert.level === 'red' ? '#D83A32' : '#B45309'}">` +
        `NWS: ${winterAlert.events.join(', ')}</strong>`
      : '';
    const mode = window.ClimaGuardState.mapMode;
    if (mode === 'predicted') {
      const p = predByAbbr[abbr];
      if (!p) return `<strong>${name} (${abbr})</strong><br>No 7-day prediction data${alertHtml}`;
      const scoreText = p.peak_risk_score !== null ? `${(p.peak_risk_score * 100).toFixed(1)}% (${p.peak_risk_level})` : 'Forecast Risk Unavailable';
      return `<strong>${name} (${abbr}) — 7-Day Outlook</strong><br>Peak Risk: ${scoreText}<br>Avg Max Temp: ${p.avg_temp_max_c}°C • Precip: ${p.total_precip_7d_mm} mm${alertHtml}`;
    }
    const s = statsByAbbr[abbr];
    if (!s) return `<strong>${name} (${abbr})</strong><br>No observations for selected filter${alertHtml}`;
    return `<strong>${name} (${abbr})</strong><br>Records: ${s.total_records.toLocaleString()}<br>High-Risk Events: ${s.high_risk_events.toLocaleString()}<br>Avg Severity: ${s.avg_severity}${alertHtml}`;
  }

  function repaintLayer() {
    if (!layer) return;
    layer.eachLayer((fl) => {
      if (fl.feature && typeof fl.setStyle === 'function') {
        fl.setStyle(styleFeature(fl.feature));
      }
    });
  }

  return {
    render,
    updateStats: (mapStates) => {
      statsByAbbr = {};
      (mapStates || []).forEach((s) => { statsByAbbr[s.state_abbr] = s; });
      repaintLayer();
    },
    updatePredictions: (stateOutlook) => {
      predByAbbr = {};
      (stateOutlook || []).forEach((p) => { predByAbbr[p.state_abbr] = p; });
      repaintLayer();
    },
    updateWinterAlerts: (byState) => {
      winterAlertsByAbbr = byState || {};
      repaintLayer();
    },
    setVisible: (map, visible) => {
      if (!layer) return;
      if (visible && !map.hasLayer(layer)) map.addLayer(layer);
      if (!visible && map.hasLayer(layer)) map.removeLayer(layer);
    },
  };
})();
