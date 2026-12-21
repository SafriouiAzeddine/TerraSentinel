/**
 * US State GeoJSON boundary layer with choropleth styling for Observed, Risk, and 7-Day Predicted modes.
 */
window.ClimaGuardStateLayer = (function () {
  let geoJsonData = null;
  let layer = null;
  let statsByAbbr = {};
  let predByAbbr = {};
  let winterAlertsByAbbr = {};
  const NEUTRAL_COLOR = '#D4D2C3';

  function getCurrentScores() {
    const mode = window.ClimaGuardState.mapMode;
    if (mode === 'predicted') {
      return Object.values(predByAbbr).map((state) => ({
        state_abbr: state.state_abbr,
        state_name: state.state_name || state.state_abbr,
        score: state.peak_risk_score,
      }));
    }
    return Object.values(statsByAbbr).map((state) => ({
      state_abbr: state.state_abbr,
      state_name: state.state_name || state.state_abbr,
      score: mode === 'risk' ? state.high_risk_rate : state.avg_severity,
    }));
  }

  function getScale() {
    const scores = getCurrentScores()
      .map((state) => Number(state.score))
      .filter((score) => Number.isFinite(score) && score > 0);
    return {
      mode: window.ClimaGuardState.mapMode,
      max: scores.length ? Math.max(...scores) : 0,
      noData: scores.length === 0,
    };
  }

  function getLevelForScore(score, mode) {
    const value = Number(score);
    if (!Number.isFinite(value) || value <= 0) return null;
    if (mode === 'predicted') {
      return window.ClimaGuardColors.levelFromScore(value);
    }
    const scale = getScale();
    if (scale.noData) return null;
    const fraction = Math.min(value / scale.max, 1);
    if (fraction >= 0.75) return 'critical';
    if (fraction >= 0.5) return 'high';
    if (fraction >= 0.25) return 'moderate';
    return 'low';
  }

  function getColorForScore(score, mode) {
    const value = Number(score);
    if (!Number.isFinite(value) || value <= 0 || getScale().noData) return NEUTRAL_COLOR;
    const category = window.ClimaGuardState.category || 'drought';
    const level = getLevelForScore(value, mode);
    return level ? window.ClimaGuardColors.getRiskColor(category, level) : NEUTRAL_COLOR;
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
        hasData = Number.isFinite(Number(score)) && Number(score) > 0;
      }
    } else if (mode === 'risk') {
      const s = statsByAbbr[abbr];
      if (s) {
        score = s.high_risk_rate;
        fillColor = getColorForScore(score, 'risk');
        hasData = Number.isFinite(Number(score)) && Number(score) > 0;
      }
    } else {
      const s = statsByAbbr[abbr];
      if (s) {
        score = s.avg_severity;
        fillColor = getColorForScore(score, 'observed');
        hasData = Number.isFinite(Number(score)) && Number(score) > 0;
      }
    }

    // Keep satellite terrain visible beneath semi-transparent risk overlays.
    const level = getLevelForScore(score, mode);
    const isHighOrCritical = level === 'high' || level === 'critical';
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
        : (level === 'critical')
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
    const safeName = escapeHtml(name);
    const safeAbbr = escapeHtml(abbr);
    const alertHtml = winterAlert
      ? `<br><strong style="color:${winterAlert.level === 'red' ? '#D83A32' : '#B45309'}">NWS: ` +
        `${(winterAlert.events || []).map(escapeHtml).join(', ')}</strong>`
      : '';
    const mode = window.ClimaGuardState.mapMode;
    if (mode === 'predicted') {
      const p = predByAbbr[abbr];
      if (!p) return `<strong>${safeName} (${safeAbbr})</strong><br>No 7-day prediction data${alertHtml}`;
      const scoreText = p.peak_risk_score !== null
        ? `${(p.peak_risk_score * 100).toFixed(1)}% (${escapeHtml(p.peak_risk_level)})`
        : 'Forecast Risk Unavailable';
      return `<strong>${safeName} (${safeAbbr}) — 7-Day Outlook</strong><br>Peak Risk: ${scoreText}` +
        `<br>Avg Max Temp: ${escapeHtml(p.avg_temp_max_c)}°C • Precip: ${escapeHtml(p.total_precip_7d_mm)} mm${alertHtml}`;
    }
    const s = statsByAbbr[abbr];
    if (!s) return `<strong>${safeName} (${safeAbbr})</strong><br>No observations for selected filter${alertHtml}`;
    const score = mode === 'risk' ? Number(s.high_risk_rate) : Number(s.avg_severity);
    const level = getLevelForScore(score, mode);
    const metric = mode === 'risk' ? 'High-risk rate' : 'Average severity';
    const scale = getScale();
    const relative = scale.noData ? 'No events' : `${(score / scale.max * 100).toFixed(1)}% of filtered maximum`;
    const value = mode === 'risk' ? `${(score * 100).toFixed(2)}%` : score.toFixed(4);
    return `<strong>${safeName} (${safeAbbr})</strong><br>Records: ${Number(s.total_records).toLocaleString()}` +
      `<br>High-Risk Events: ${Number(s.high_risk_events).toLocaleString()}` +
      `<br>${metric}: ${value}${level ? ` (${level})` : ''} — ${relative}${alertHtml}`;
  }

  function escapeHtml(value) {
    const element = document.createElement('div');
    element.textContent = value == null ? '' : String(value);
    return element.innerHTML;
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
      window.dispatchEvent(new Event('climaguard:mapDataChanged'));
    },
    updatePredictions: (stateOutlook) => {
      predByAbbr = {};
      (stateOutlook || []).forEach((p) => { predByAbbr[p.state_abbr] = p; });
      repaintLayer();
      window.dispatchEvent(new Event('climaguard:mapDataChanged'));
    },
    getScale,
    getLevelForScore,
    getCurrentScores,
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
