"""Data validation and quality reporting utilities for ClimaGuard USA."""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
import pandas as pd


# Inclusive US bounding box covering Continental US, Alaska, and Hawaii
US_LAT_MIN, US_LAT_MAX = 17.0, 72.0
US_LON_MIN, US_LON_MAX = -180.0, -64.0


@dataclass
class DataQualityReport:
    category: str
    data_sources: list[str]
    original_record_count: int
    cleaned_record_count: int
    removed_duplicates: int
    invalid_records_removed: int
    missing_value_stats: dict[str, dict[str, int | float]]
    date_range: dict[str, str | None]
    geographic_coverage: dict[str, int | list[str]]
    final_feature_count: int
    final_columns: list[str]
    meets_100k_minimum: bool

    def to_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")


def validate_us_coordinates(df: pd.DataFrame, lat_col: str = "latitude", lon_col: str = "longitude") -> pd.Series:
    """Return boolean mask of rows with valid US geographical coordinates."""
    lat = pd.to_numeric(df[lat_col], errors="coerce")
    lon = pd.to_numeric(df[lon_col], errors="coerce")
    return (
        lat.notna()
        & lon.notna()
        & (lat >= US_LAT_MIN)
        & (lat <= US_LAT_MAX)
        & (lon >= US_LON_MIN)
        & (lon <= US_LON_MAX)
    )


def compute_missing_stats(df: pd.DataFrame) -> dict[str, dict[str, int | float]]:
    """Compute per-column missing count and percentage."""
    total = max(len(df), 1)
    stats: dict[str, dict[str, int | float]] = {}
    for col in df.columns:
        missing = int(df[col].isna().sum())
        if missing > 0:
            stats[col] = {
                "missing_count": missing,
                "missing_pct": round(missing * 100.0 / total, 3),
            }
    return stats


def clip_outliers_iqr(series: pd.Series, lower_q: float = 0.001, upper_q: float = 0.999) -> pd.Series:
    """Winsorize extreme sensor/reporting outliers while preserving genuine tail events."""
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.dropna().empty:
        return numeric
    lo = numeric.quantile(lower_q)
    hi = numeric.quantile(upper_q)
    return numeric.clip(lower=lo, upper=hi)


def parse_noaa_damage(val: object) -> float:
    """Convert NOAA damage strings like '10.5K', '2.3M', '1B' into numeric USD."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return 0.0
    s = str(val).strip().upper()
    if not s or s == "NAN":
        return 0.0
    mult = 1.0
    if s.endswith("K"):
        mult = 1_000.0
        s = s[:-1]
    elif s.endswith("M"):
        mult = 1_000_000.0
        s = s[:-1]
    elif s.endswith("B"):
        mult = 1_000_000_000.0
        s = s[:-1]
    elif s.endswith("H"):
        mult = 100.0
        s = s[:-1]
    try:
        return float(s) * mult
    except ValueError:
        return 0.0
