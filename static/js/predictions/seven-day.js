/**
 * Next 7 Days — Environmental Risk Outlook table, chart, and map prediction sync.
 */
window.ClimaGuardPredictions = (function () {
  let sevenDayChart = null;

  function riskBadge(category, level) {
    return window.ClimaGuardColors.renderRiskBadge(category, level);
  }

  async function refresh(category, state) {
    const params = new URLSearchParams({ category });
    if (state && state !== 'all') params.set('state', state);

    const resp = await fetch(`/api/predictions/seven-day/?${params.toString()}`);
    const data = await resp.json();

    const metaEl = document.getElementById('pred-meta-line');
    const modelBadge = document.getElementById('pred-model-badge');
    const banner = document.getElementById('pred-limitation-banner');
    const tbody = document.getElementById('pred-table-body');

    if (data.error) {
      metaEl.textContent = data.error;
      tbody.innerHTML = `<tr><td colspan="7" class="cg-empty-state">${data.error}</td></tr>`;
      return data;
    }

    const genTime = data.generated_at ? new Date(data.generated_at).toUTCString() : '—';
    metaEl.textContent = `Period: ${data.period_start} to ${data.period_end} • Generated: ${genTime} • Scope: ${data.state_filter || 'All US States'}`;

    if (data.ml_available && data.model_info && data.model_info.selected_model) {
      modelBadge.className = 'cg-badge badge-low';
      modelBadge.textContent = `Model: ${data.model_info.selected_model} (${data.model_info.version || 'trained'})`;
    } else {
      modelBadge.className = 'cg-badge badge-moderate';
      modelBadge.textContent = 'ML Model: Not Trained Yet';
    }

    if (data.limitation_note) {
      banner.style.display = 'block';
      banner.textContent = data.limitation_note;
    } else {
      banner.style.display = 'none';
    }

    const rows = data.daily_outlook || [];
    const stripEl = document.getElementById('pred-7d-strip');
    if (stripEl) {
      stripEl.innerHTML = rows
        .map((r) => {
          const ind = r.indicators || {};
          const scoreText = r.risk_score !== null ? `${(r.risk_score * 100).toFixed(0)}%` : '—';
          return `
            <div class="cg-7d-card">
              <div style="font-size: 0.72rem; font-weight: 700; color: var(--cg-forest);">Day ${r.day_number}</div>
              <div style="font-size: 0.7rem; color: var(--cg-text-muted); margin-bottom: 0.35rem;" class="tabular-nums">${r.date}</div>
              <div style="margin-bottom: 0.35rem;">${riskBadge(category, r.risk_level)}</div>
              <div style="font-size: 0.76rem; font-weight: 700;" class="tabular-nums">${scoreText}</div>
              <div style="font-size: 0.69rem; color: var(--cg-text-muted);" class="tabular-nums">${ind.temp_max_c}° / ${ind.precipitation_mm}mm</div>
            </div>
          `;
        })
        .join('');
    }
    if (rows.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" class="cg-empty-state">No 7-day forecast rows available.</td></tr>';
    } else {
      tbody.innerHTML = rows
        .map((r) => {
          const ind = r.indicators || {};
          const scoreText = r.risk_score !== null ? `${(r.risk_score * 100).toFixed(1)}%` : '—';
          return `
            <tr>
              <td><strong>Day ${r.day_number}</strong></td>
              <td class="tabular-nums">${r.date}</td>
              <td>${riskBadge(category, r.risk_level)}</td>
              <td class="tabular-nums">${scoreText}</td>
              <td class="tabular-nums">${ind.temp_max_c}° / ${ind.temp_min_c}°C</td>
              <td class="tabular-nums">${ind.precipitation_mm} mm / ${ind.snowfall_cm} cm</td>
              <td class="tabular-nums">${ind.wind_gusts_kmh} km/h</td>
            </tr>
          `;
        })
        .join('');
    }

    renderChart(rows, data.ml_available, category);
    window.ClimaGuardStateLayer.updatePredictions(data.state_outlook || []);
    return data;
  }

  function renderChart(rows, mlAvailable, category) {
    const ctx = document.getElementById('chart-seven-day');
    if (sevenDayChart) sevenDayChart.destroy();

    const palette = window.ClimaGuardColors.getPalette(category);
    const labels = rows.map((r) => r.date);
    const dataset = mlAvailable
      ? {
          label: 'Predicted ML Risk Probability (%)',
          data: rows.map((r) => (r.risk_score !== null ? +(r.risk_score * 100).toFixed(1) : 0)),
          borderColor: palette.critical,
          backgroundColor: window.ClimaGuardColors.hexToRgba(palette.high, 0.18),
          fill: true,
          tension: 0.25,
        }
      : {
          label: 'Forecast Max Temp (°C) — Open-Meteo',
          data: rows.map((r) => r.indicators.temp_max_c),
          borderColor: palette.high,
          backgroundColor: window.ClimaGuardColors.hexToRgba(palette.low, 0.24),
          fill: true,
          tension: 0.25,
        };

    sevenDayChart = new Chart(ctx, {
      type: 'line',
      data: { labels, datasets: [dataset] },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: !mlAvailable ? false : true } },
      },
    });
  }

  return { refresh };
})();
