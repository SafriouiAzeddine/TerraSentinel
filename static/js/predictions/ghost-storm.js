/**
 * Ghost Storm frontend: loads precomputed backtests from /api/predictions/ghost-storms/
 * and renders a Chart.js risk timeline for each historic winter disaster.
 */
(function () {
  const charts = [];
  let loaded = false;

  function esc(str) {
    const d = document.createElement('div');
    d.textContent = str == null ? '' : String(str);
    return d.innerHTML;
  }

  function renderStormChart(canvasId, storm) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === 'undefined') return;

    const tl = storm.timeline || [];
    const labels = tl.map((d) => d.date.slice(5));
    const scores = tl.map((d) => Math.round(d.risk_score * 1000) / 10);
    const thresholdPct = Math.round((storm.alert_threshold || 0.5) * 100);
    const stormIdx = tl.findIndex((d) => d.date === storm.storm_date);

    const pointRadii = tl.map((_, idx) => (idx === stormIdx ? 6 : 2.5));
    const pointColors = tl.map((_, idx) => (idx === stormIdx ? '#D83A32' : '#174D36'));

    const ch = new Chart(canvas, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: 'Daily Risk Score (%)',
            data: scores,
            borderColor: '#174D36',
            backgroundColor: 'rgba(23, 77, 54, 0.12)',
            fill: true,
            tension: 0.25,
            pointRadius: pointRadii,
            pointBackgroundColor: pointColors,
            borderWidth: 2.2,
          },
          {
            label: `Alert Threshold (${thresholdPct}%)`,
            data: tl.map(() => thresholdPct),
            borderColor: '#B45309',
            borderDash: [5, 4],
            pointRadius: 0,
            borderWidth: 1.5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            max: 100,
            title: { display: true, text: 'Risk Score (%)' },
          },
        },
        plugins: {
          tooltip: {
            callbacks: {
              afterLabel(ctx) {
                if (ctx.datasetIndex !== 0) return '';
                const row = tl[ctx.dataIndex];
                if (!row) return '';
                const marker = row.date === storm.storm_date ? ' [STORM DATE]' : '';
                return `Low: ${row.temp_min_c}°C · Snow: ${row.snowfall_cm} cm · Gusts: ${row.wind_gusts_kmh} km/h${marker}`;
              },
            },
          },
        },
      },
    });
    charts.push(ch);
  }

  async function loadGhostStorms() {
    if (loaded) return;
    const grid = document.getElementById('ghost-storm-grid');
    if (!grid) return;

    try {
      const resp = await fetch('/api/predictions/ghost-storms/');
      const data = await resp.json();
      const storms = data.storms || [];
      if (data.honesty_note) {
        const noteEl = document.getElementById('gs-honesty-note');
        if (noteEl) noteEl.textContent = data.honesty_note;
      }

      if (!storms.length) {
        grid.innerHTML = '<div class="cg-empty-state">No Ghost Storm backtests available yet.</div>';
        return;
      }

      const q = storms[0].model_quality || {};
      const qEl = document.getElementById('gs-quality-metrics');
      if (qEl && q.roc_auc != null) {
        qEl.textContent =
          `Snowfall prediction engine test metrics — ROC-AUC: ${Number(q.roc_auc).toFixed(2)}, ` +
          `Precision: ${Number(q.precision).toFixed(2)}, Recall: ${Number(q.recall).toFixed(2)} ` +
          `(class imbalance means false alarms occur; treat scores as risk indicators, not guarantees).`;
      }

      charts.forEach((c) => c.destroy());
      charts.length = 0;

      grid.innerHTML = storms
        .map((s, idx) => {
          const badgeClass = s.warned_before_storm ? 'badge-low' : 'badge-moderate';
          let statusLine = '⚠️ Weak warning';
          if (s.warned_before_storm && s.first_alert_date) {
            const diffDays = Math.round(
              (new Date(s.storm_date) - new Date(s.first_alert_date)) / 86400000
            );
            statusLine = diffDays > 0
              ? `✅ Warned ${diffDays} day${diffDays === 1 ? '' : 's'} before`
              : '✅ Warned on storm day';
          }
          return `
            <article class="cg-card">
              <div class="cg-card-header">
                <div>
                  <h3 class="cg-card-title">${esc(s.title)}</h3>
                  <div style="font-size:0.82rem;color:var(--cg-text-muted);">
                    ${esc(s.state_abbr)} · ${esc(s.storm_date)}
                  </div>
                </div>
                <span class="cg-badge ${badgeClass}">${esc(statusLine)}</span>
              </div>
              <div class="cg-card-body">
                <div style="height:210px;position:relative;">
                  <canvas id="chart-gs-${idx}"></canvas>
                </div>
                <details class="cg-more-info">
                  <summary>More info</summary>
                  <p style="margin:0.4rem 0 0;">${esc(s.what_this_means)}</p>
                  <p style="margin:0.35rem 0 0;font-size:0.78rem;">${esc(s.input_basis)} · ${esc(s.sample_status)}</p>
                </details>
              </div>
            </article>
          `;
        })
        .join('');

      storms.forEach((s, idx) => renderStormChart(`chart-gs-${idx}`, s));
      loaded = true;
    } catch (err) {
      grid.innerHTML = '<div class="cg-empty-state">Unable to load Ghost Storm backtests right now.</div>';
    }
  }

  window.ClimaGuardGhostStorm = { load: loadGhostStorms };

  document.addEventListener('DOMContentLoaded', () => {
    loadGhostStorms();
  });
})();
