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
    all: {
      low: '#E2E8F0',
      moderate: '#94A3B8',
      high: '#475569',
      critical: '#174D36',
    },
    earthquake: {
      low: '#FDE68A',
      moderate: '#F59E0B',
      high: '#B45309',
      critical: '#7C2D12',
    },
    other: {
      low: '#E2E8F0',
      moderate: '#94A3B8',
      high: '#475569',
      critical: '#334155',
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

/**
 * Central mapping between map category slugs and community hazard_type values.
 */
window.ClimaGuardCategoryMap = (function () {
  const CATEGORY_TO_HAZARD_TYPE = {
    all: null,
    snowfall: 'heavy_snowfall',
    storms: 'storm',
    drought: 'drought',
    floods: 'flood',
    heatwaves: 'heatwave',
    precipitation: 'heavy_rainfall',
    earthquake: 'earthquake',
    other: 'other',
  };

  const HAZARD_TYPE_TO_CATEGORY = Object.fromEntries(
    Object.entries(CATEGORY_TO_HAZARD_TYPE)
      .filter(([, v]) => v !== null)
      .map(([k, v]) => [v, k])
  );

  const CATEGORY_LABELS = {
    all: 'All',
    snowfall: 'Heavy Snowfall',
    storms: 'Storms',
    drought: 'Drought',
    floods: 'Floods',
    heatwaves: 'Heatwaves',
    precipitation: 'Extreme Precipitation',
    earthquake: 'Earthquake',
    other: 'Other',
  };

  const OFFICIAL_CATEGORIES = new Set([
    'snowfall',
    'storms',
    'drought',
    'floods',
    'heatwaves',
    'precipitation',
  ]);

  function toHazardType(categorySlug) {
    return Object.prototype.hasOwnProperty.call(CATEGORY_TO_HAZARD_TYPE, categorySlug)
      ? CATEGORY_TO_HAZARD_TYPE[categorySlug]
      : null;
  }

  function toMapCategory(hazardType) {
    return HAZARD_TYPE_TO_CATEGORY[hazardType] || 'other';
  }

  function hasOfficialData(categorySlug) {
    return OFFICIAL_CATEGORIES.has(categorySlug);
  }

  function matchesCategory(hazardType, categorySlug) {
    if (!categorySlug || categorySlug === 'all') return true;
    return hazardType === toHazardType(categorySlug);
  }

  function getLabel(categorySlug) {
    return CATEGORY_LABELS[categorySlug] || categorySlug || 'All';
  }

  return {
    CATEGORY_TO_HAZARD_TYPE,
    HAZARD_TYPE_TO_CATEGORY,
    OFFICIAL_CATEGORIES,
    toHazardType,
    toMapCategory,
    hasOfficialData,
    matchesCategory,
    getLabel,
  };
})();
