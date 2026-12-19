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

    let fillColor = 'rgba(203, 213, 225, 0.25)';
    let score = null;
    let hasData = false;
    if (mode === 'predicted') {
      const p = predByAbbr[abbr];
      if (p) {
        score = p.peak_risk_score;
        fillColor = getColorForScore(score, 'predicted');
        hasData = score !== null && score !== undefined;
      }
    } else if (mode === 'risk') {
      const s = statsByAbbr[abbr];
      if (s) {
        score = s.high_risk_rate;
        fillColor = getColorForScore(score, 'risk');
        hasData = true;
      }
    } else {
      const s = statsByAbbr[abbr];
      if (s) {
        score = s.avg_severity;
        fillColor = getColorForScore(score, 'observed');
        hasData = true;
      }
    }

    // Keep satellite terrain visible beneath semi-transparent risk overlays.
    const isHighOrCritical = score !== null && score >= 0.40;
    const fillOpacity = !hasData
      ? 0.14
      : isSelected
        ? 0.58
        : isHighOrCritical
          ? 0.48
          : 0.36;

    // Active NWS winter alert states get a crisp warning border.
    const winterAlert = winterAlertsByAbbr[abbr];
    const borderColor = winterAlert
      ? (winterAlert.level === 'red' ? '#FF4D4F' : '#FFA940')
      : isSelected
        ? '#FFFFFF'
        : (score !== null && score >= 0.65)
          ? '#E0F2FE'
          : 'rgba(255, 255, 255, 0.82)';

    return {
      fillColor,
      weight: winterAlert ? 2.8 : (isSelected ? 2.6 : 1.15),
      opacity: 0.95,
      color: borderColor,
      dashArray: mode === 'predicted' ? '4 3' : null,
      fillOpacity,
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
            e.target.setStyle({ weight: 2.4, color: '#FFFFFF', fillOpacity: 0.62 });
          },
          mouseout: (e) => {
            if (e.target.feature) e.target.setStyle(styleFeature(e.target.feature));
          },
          click: () => {
            map.fitBounds(featureLayer.getBounds(), { padding: [24, 24], maxZoom: 7 });
            if (onStateClick) onStateClick(abbr, name);
          },
        });

        featureLayer.bindTooltip(() => buildTooltipHtml(abbr, name), { sticky: true });
        featureLayer.bindPopup(() => `<div class="cg-map-popup">${buildTooltipHtml(abbr, name)}</div>`);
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
