/**
 * Chart.js visualizations for monthly trends and multi-year historical comparisons.
 */
window.ClimaGuardCharts = (function () {
  const MONTH_LABELS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  let monthlyChart = null;
  let yearlyChart = null;

  function renderMonthlyTrend(monthlyTrend, category) {
    const ctx = document.getElementById('chart-monthly-trend');
    if (monthlyChart) monthlyChart.destroy();

    const palette = window.ClimaGuardColors.getPalette(category || window.ClimaGuardState.category);
    const labels = (monthlyTrend || []).map((r) => MONTH_LABELS[r.month - 1] || `M${r.month}`);
    const highRisk = (monthlyTrend || []).map((r) => r.high_risk_events);
    const avgSeverity = (monthlyTrend || []).map((r) => r.avg_severity);

    monthlyChart = new Chart(ctx, {
      type: 'bar',
      data: {
        labels,
        datasets: [
          {
            label: 'High-Risk Events',
            data: highRisk,
            backgroundColor: palette.high,
            borderRadius: 4,
            yAxisID: 'y',
          },
          {
            label: 'Avg Severity (0-1)',
            data: avgSeverity,
            type: 'line',
            borderColor: palette.critical,
            backgroundColor: window.ClimaGuardColors.hexToRgba(palette.critical, 0.14),
            tension: 0.25,
            yAxisID: 'y1',
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { beginAtZero: true, title: { display: true, text: 'High-Risk Events' } },
          y1: { beginAtZero: true, max: 1, position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'Avg Severity' } },
        },
      },
    });
  }

  function renderYearlyTrend(yearlyTrend, category) {
    const ctx = document.getElementById('chart-yearly-trend');
    if (yearlyChart) yearlyChart.destroy();

    const palette = window.ClimaGuardColors.getPalette(category || window.ClimaGuardState.category);
    const labels = (yearlyTrend || []).map((r) => String(r.year));
    const highRisk = (yearlyTrend || []).map((r) => r.high_risk_events);

    yearlyChart = new Chart(ctx, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: 'Annual High-Risk Events',
            data: highRisk,
            borderColor: palette.critical,
            backgroundColor: window.ClimaGuardColors.hexToRgba(palette.moderate, 0.22),
            fill: true,
            tension: 0.25,
            pointRadius: 3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { beginAtZero: true, title: { display: true, text: 'High-Risk Events' } },
        },
      },
    });
  }

  return {
    renderMonthlyTrend,
    renderYearlyTrend,
  };
})();
