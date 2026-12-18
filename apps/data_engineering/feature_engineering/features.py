"""Feature engineering utilities shared across preprocessing and ML pipelines."""

from __future__ import annotations

import numpy as np
import pandas as pd


def add_temporal_features(df: pd.DataFrame, date_col: str = "date") -> pd.DataFrame:
    """Extract standard calendar and cyclical temporal features from date_col."""
    out = df.copy()
    dt = pd.to_datetime(out[date_col], errors="coerce")
    out["date"] = dt
    out["year"] = dt.dt.year.astype("int16")
    out["month"] = dt.dt.month.astype("int8")
    out["day"] = dt.dt.day.astype("int8")
    out["day_of_year"] = dt.dt.dayofyear.astype("int16")
    # Meteorological season: 1=Winter, 2=Spring, 3=Summer, 4=Fall
    out["season"] = ((out["month"] % 12) // 3 + 1).astype("int8")
    out["month_sin"] = np.sin(2 * np.pi * out["month"] / 12.0).astype("float32")
    out["month_cos"] = np.cos(2 * np.pi * out["month"] / 12.0).astype("float32")
    out["doy_sin"] = np.sin(2 * np.pi * out["day_of_year"] / 365.25).astype("float32")
    out["doy_cos"] = np.cos(2 * np.pi * out["day_of_year"] / 365.25).astype("float32")
    return out


def add_geographic_features(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure consistent numeric geographical features and state FIPS encoding."""
    out = df.copy()
    out["latitude"] = pd.to_numeric(out["latitude"], errors="coerce").astype("float32")
    out["longitude"] = pd.to_numeric(out["longitude"], errors="coerce").astype("float32")
    out["state_fips_num"] = pd.to_numeric(out["state_fips"], errors="coerce").fillna(0).astype("int16")
    return out


def engineer_drought_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute water balance deficit and rolling dry-spell indicators per state."""
    out = df.sort_values(["state_abbr", "date"]).copy()
    out["water_balance_mm"] = (
        out["precipitation_sum"].fillna(0) - out["et0_fao_evapotranspiration"].fillna(0)
    ).astype("float32")
    out["temp_range_c"] = (out["temperature_2m_max"] - out["temperature_2m_min"]).astype("float32")
    grp = out.groupby("state_abbr", sort=False)
    out["precip_30d_sum"] = grp["precipitation_sum"].transform(lambda s: s.rolling(30, min_periods=1).sum()).astype("float32")
    out["et0_30d_sum"] = grp["et0_fao_evapotranspiration"].transform(lambda s: s.rolling(30, min_periods=1).sum()).astype("float32")
    out["water_deficit_30d"] = (out["et0_30d_sum"] - out["precip_30d_sum"]).astype("float32")
    # Binary risk target: 1 if 30-day water deficit > 75 mm and precip_30d < 25 mm (significant drought stress)
    out["risk_label"] = ((out["water_deficit_30d"] > 75.0) & (out["precip_30d_sum"] < 25.0)).astype("int8")
    out["severity_score"] = np.clip(out["water_deficit_30d"] / 150.0, 0.0, 1.0).astype("float32")
    return out


def engineer_snowfall_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute winter snowfall, freezing-point, and blizzard wind-chill indicators."""
    out = df.sort_values(["state_abbr", "date"]).copy()
    out["freezing_flag"] = (out["temperature_2m_min"] <= 0.0).astype("int8")
    grp = out.groupby("state_abbr", sort=False)
    out["snowfall_3d_sum"] = grp["snowfall_sum"].transform(lambda s: s.rolling(3, min_periods=1).sum()).astype("float32")
    # Heavy snowfall event: >= 10 cm daily snowfall or >= 20 cm 3-day accumulation
    out["risk_label"] = ((out["snowfall_sum"] >= 10.0) | (out["snowfall_3d_sum"] >= 20.0)).astype("int8")
    out["severity_score"] = np.clip(out["snowfall_sum"] / 30.0, 0.0, 1.0).astype("float32")
    return out


def engineer_precipitation_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute extreme rainfall intensity and multi-day saturation indicators."""
    out = df.sort_values(["state_abbr", "date"]).copy()
    out["precip_intensity_mm_hr"] = (
        out["precipitation_sum"] / out["precipitation_hours"].clip(lower=1.0)
    ).astype("float32")
    grp = out.groupby("state_abbr", sort=False)
    out["precip_7d_sum"] = grp["precipitation_sum"].transform(lambda s: s.rolling(7, min_periods=1).sum()).astype("float32")
    # Extreme precipitation: >= 35 mm/day or >= 90 mm over 7 days
    out["risk_label"] = ((out["precipitation_sum"] >= 35.0) | (out["precip_7d_sum"] >= 90.0)).astype("int8")
    out["severity_score"] = np.clip(out["precipitation_sum"] / 75.0, 0.0, 1.0).astype("float32")
    return out


def engineer_heatwave_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute heat stress, apparent temperature excess, and multi-day heatwave persistence."""
    out = df.sort_values(["state_abbr", "date"]).copy()
    out["temp_range_c"] = (out["temperature_2m_max"] - out["temperature_2m_min"]).astype("float32")
    out["heat_index_delta"] = (out["apparent_temperature_max"] - out["temperature_2m_max"]).astype("float32")
    grp = out.groupby("state_abbr", sort=False)
    out["tmax_3d_mean"] = grp["temperature_2m_max"].transform(lambda s: s.rolling(3, min_periods=1).mean()).astype("float32")
    # Heatwave risk: max temp >= 35°C (95°F) or apparent temp >= 38°C (100°F)
    out["risk_label"] = ((out["temperature_2m_max"] >= 35.0) | (out["apparent_temperature_max"] >= 38.0)).astype("int8")
    out["severity_score"] = np.clip((out["temperature_2m_max"] - 25.0) / 20.0, 0.0, 1.0).astype("float32")
    return out
