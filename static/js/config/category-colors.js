/**
 * Centralized, reusable category-specific risk color system for ClimaGuard USA.
 */
window.ClimaGuardColors = (function () {
  const CATEGORY_RISK_COLORS = {
    drought: {
      low: '#70A75A',
      moderate: '#F4C542',
      high: '#EF8B28',
      critical: '#D83A32',
    },
    snowfall: {
      low: '#B9E4F5',
      moderate: '#65BCE8',
      high: '#2879B9',
      critical: '#123B67',
    },
    floods: {
      low: '#A5EAF0',
      moderate: '#39C5C9',
      high: '#1686C5',
      critical: '#064A82',
    },
    precipitation: {
      low: '#C9D8FA',
      moderate: '#829BEA',
      high: '#7953C6',
      critical: '#40216F',
    },
    storms: {
      low: '#D6DCE2',
      moderate: '#8997A8',
      high: '#4D5B6D',
      critical: '#252D3A',
    },
    heatwaves: {
      low: '#FFE89A',
      moderate: '#FFC247',
      high: '#F28C28',
      critical: '#D83A32',
    },
  };

  const DEFAULT_PALETTE = CATEGORY_RISK_COLORS.drought;

  function getPalette(category) {
    return CATEGORY_RISK_COLORS[category] || DEFAULT_PALETTE;
  }

  function normalizeLevel(level) {
    const lvl = String(level || '').toLowerCase().trim();
    if (lvl === 'critical' || lvl === 'high' || lvl === 'moderate' || lvl === 'low') {
      return lvl;
    }
    return null;
  }

  function levelFromScore(score) {
    if (score === null || score === undefined || Number.isNaN(Number(score))) return 'low';
    const s = Number(score);
    if (s >= 0.65) return 'critical';
    if (s >= 0.40) return 'high';
    if (s >= 0.20) return 'moderate';
    return 'low';
  }

  function getRiskColor(category, level) {
    const palette = getPalette(category);
    const norm = normalizeLevel(level) || 'low';
    return palette[norm] || DEFAULT_PALETTE.low;
  }

  function getRiskColorByScore(category, score) {
    if (score === null || score === undefined) return '#D4D2C3';
    return getRiskColor(category, levelFromScore(score));
  }

  function getContrastTextColor(hex) {
    const clean = String(hex || '').replace('#', '');
    if (clean.length !== 6) return '#24352B';
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    // Relative luminance
    const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
    return luminance > 0.6 ? '#1F2D24' : '#FFFDF7';
  }

  function hexToRgba(hex, alpha) {
    const clean = String(hex || '').replace('#', '');
    if (clean.length !== 6) return `rgba(36, 107, 73, ${alpha})`;
    const r = parseInt(clean.slice(0, 2), 16);
    const g = parseInt(clean.slice(2, 4), 16);
    const b = parseInt(clean.slice(4, 6), 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  }

  function renderRiskBadge(category, levelOrScore) {
    let level = normalizeLevel(levelOrScore);
    if (!level && typeof levelOrScore === 'number') {
      level = levelFromScore(levelOrScore);
    }
    if (!level) {
      return '<span class="cg-badge badge-neutral">🌤️ Forecast</span>';
    }
    const bg = getRiskColor(category, level);
    const fg = getContrastTextColor(bg);
    const icons = { low: '✓', moderate: '●', high: '▲', critical: '⚠' };
    const icon = icons[level] || '';
    const label = level.charAt(0).toUpperCase() + level.slice(1);
    return `<span class="cg-badge" style="background-color: ${bg}; color: ${fg};">${icon} ${label}</span>`;
  }

  return {
    CATEGORY_RISK_COLORS,
    getPalette,
    levelFromScore,
    getRiskColor,
    getRiskColorByScore,
    getContrastTextColor,
    hexToRgba,
    renderRiskBadge,
  };
})();
