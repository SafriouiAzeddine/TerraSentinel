"""Seven-day environmental risk prediction service combining Open-Meteo forecasts and trained ML models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
import requests
from django.core.cache import cache

from apps.data_engineering.dataset_metadata.categories import CATEGORIES
from apps.data_engineering.dataset_metadata.us_states import US_STATES, normalize_state_name
from apps.ml_engine.services.registry import load_model_metadata, load_trained_model

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

FORECAST_DAILY_VARS = [
    "temperature_2m_max",
    "temperature_2m_min",
    "apparent_temperature_max",
    "apparent_temperature_min",
    "precipitation_sum",
    "rain_sum",
    "snowfall_sum",
    "precipitation_hours",
    "wind_speed_10m_max",
    "wind_gusts_10m_max",
    "shortwave_radiation_sum",
    "et0_fao_evapotranspiration",
]


def _classify_risk_level(score: float) -> str:
    if score >= 0.75:
        return "Critical"
    if score >= 0.50:
        return "High"
    if score >= 0.25:
        return "Moderate"
    return "Low"


def fetch_open_meteo_7day_forecast(state_abbr: str | None = None) -> list[dict[str, Any]]:
    """Fetch 7-day daily forecast from Open-Meteo for one state or all 51 US locations (cached)."""
    target_states = US_STATES
    if state_abbr:
        st = normalize_state_name(state_abbr)
        if st:
            target_states = [st]

    cache_key = f"open_meteo_7d_{state_abbr or 'ALL'}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    latitudes = ",".join(str(s["lat"]) for s in target_states)
    longitudes = ",".join(str(s["lon"]) for s in target_states)
    params = {
        "latitude": latitudes,
        "longitude": longitudes,
        "daily": ",".join(FORECAST_DAILY_VARS),
        "timezone": "UTC",
        "forecast_days": 7,
    }
    resp = requests.get(OPEN_METEO_FORECAST_URL, params=params, timeout=30)
    resp.raise_for_status()
    raw = resp.json()
    payloads = raw if isinstance(raw, list) else [raw]

    results: list[dict[str, Any]] = []
    for state, item in zip(target_states, payloads):
        daily = item.get("daily", {})
        dates = daily.get("time", [])
        for i, d_str in enumerate(dates):
            row = {
                "state_fips": state["fips"],
                "state_abbr": state["abbr"],
                "state_name": state["name"],
                "city_name": state["city"],
                "latitude": state["lat"],
                "longitude": state["lon"],
                "date": d_str,
            }
            for var in FORECAST_DAILY_VARS:
                vals = daily.get(var, [])
                row[var] = float(vals[i]) if i < len(vals) and vals[i] is not None else 0.0
            results.append(row)

    cache.set(cache_key, results, timeout=1800)
    return results


def _build_forecast_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute meteorological & calendar features matching training feature schemas."""
    out = df.copy()
    dt = pd.to_datetime(out["date"])
    out["month"] = dt.dt.month
    out["day_of_year"] = dt.dt.dayofyear
    out["month_sin"] = np.sin(2 * np.pi * out["month"] / 12.0)
    out["month_cos"] = np.cos(2 * np.pi * out["month"] / 12.0)
    out["doy_sin"] = np.sin(2 * np.pi * out["day_of_year"] / 365.25)
    out["doy_cos"] = np.cos(2 * np.pi * out["day_of_year"] / 365.25)
    out["state_fips_num"] = pd.to_numeric(out["state_fips"], errors="coerce").fillna(0)
    out["temperature_2m_mean"] = (out["temperature_2m_max"] + out["temperature_2m_min"]) / 2.0
    out["water_balance_mm"] = out["precipitation_sum"] - out["et0_fao_evapotranspiration"]
    out["temp_range_c"] = out["temperature_2m_max"] - out["temperature_2m_min"]
    out["freezing_flag"] = (out["temperature_2m_min"] <= 0.0).astype(float)
    # Approximate 30-day rolling sums from 7-day forecast window scaled gently when historical baseline isn't loaded
    out["precip_30d_sum"] = out.groupby("state_abbr")["precipitation_sum"].transform("sum") * (30.0 / 7.0)
    out["et0_30d_sum"] = out.groupby("state_abbr")["et0_fao_evapotranspiration"].transform("sum") * (30.0 / 7.0)
    return out


def score_forecast_rows(category: str, forecast_rows: list[dict[str, Any]]):
    """Score daily forecast rows with a category's trained model.

    Returns (scores, metadata) where scores is a list of floats aligned with
    forecast_rows, or (None, metadata) when no usable model exists for the
    category (missing file, unloadable pickle, or an event-only category
    such as storms whose model needs inputs a weather forecast cannot give).
    """
    if category in ("floods", "storms"):
        return None, load_model_metadata(category)
    model = load_trained_model(category)
    metadata = load_model_metadata(category)
    if model is None or metadata is None or not forecast_rows:
        return None, metadata
    try:
        df = _build_forecast_features(pd.DataFrame(forecast_rows))
        feature_cols = metadata["feature_columns"]
        for col in feature_cols:
            if col not in df.columns:
                df[col] = 0.0
        X = df[feature_cols].to_numpy(dtype=np.float32)
        if metadata["task_type"] == "classification" and hasattr(model, "predict_proba"):
            scores = np.clip(model.predict_proba(X)[:, 1], 0.0, 1.0)
        else:
            scores = np.clip(model.predict(X), 0.0, 1.0)
        return [round(float(s), 4) for s in scores], metadata
    except Exception:
        return None, metadata


def generate_seven_day_predictions(category: str, state_abbr: str | None = None) -> dict[str, Any]:
    """Generate 7-day environmental risk outlook for a category (and optional state)."""
    if category not in CATEGORIES:
        raise ValueError(f"Invalid category: {category}")

    generated_at = datetime.now(timezone.utc).isoformat()
    forecast_rows = fetch_open_meteo_7day_forecast(state_abbr=state_abbr)
    df = _build_forecast_features(pd.DataFrame(forecast_rows))

    # Event-only categories (floods/storms) trained on NOAA Storm Events cannot directly predict 7-day weather
    # without hydrological/storm-cell inputs, so we report that limitation transparently.
    is_event_only_cat = category in ("floods", "storms")
    scores, metadata = score_forecast_rows(category, forecast_rows)
    ml_available = scores is not None

    if ml_available:
        df["risk_score"] = scores
        df["risk_level"] = [_classify_risk_level(s) for s in df["risk_score"]]
    else:
        df["risk_score"] = None
        df["risk_level"] = "ML Unavailable"

    # Build national or state daily 7-day summary table
    daily_outlook = []
    for day_idx, (d_str, grp) in enumerate(df.groupby("date", sort=True), start=1):
        avg_score = float(grp["risk_score"].mean()) if ml_available else None
        daily_outlook.append({
            "day_number": day_idx,
            "date": d_str,
            "risk_score": round(avg_score, 4) if avg_score is not None else None,
            "risk_level": _classify_risk_level(avg_score) if avg_score is not None else "ML Unavailable",
            "indicators": {
                "temp_max_c": round(float(grp["temperature_2m_max"].mean()), 1),
                "temp_min_c": round(float(grp["temperature_2m_min"].mean()), 1),
                "precipitation_mm": round(float(grp["precipitation_sum"].mean()), 2),
                "snowfall_cm": round(float(grp["snowfall_sum"].mean()), 2),
                "wind_gusts_kmh": round(float(grp["wind_gusts_10m_max"].mean()), 1),
                "et0_mm": round(float(grp["et0_fao_evapotranspiration"].mean()), 2),
            },
        })

    # Per-state summary for map layer
    state_outlook = []
    for st_abbr, grp in df.groupby("state_abbr", sort=True):
        first = grp.iloc[0]
        peak_score = float(grp["risk_score"].max()) if ml_available else None
        state_outlook.append({
            "state_abbr": st_abbr,
            "state_name": first["state_name"],
            "state_fips": first["state_fips"],
            "latitude": float(first["latitude"]),
            "longitude": float(first["longitude"]),
            "peak_risk_score": round(peak_score, 4) if peak_score is not None else None,
            "peak_risk_level": _classify_risk_level(peak_score) if peak_score is not None else "ML Unavailable",
            "avg_temp_max_c": round(float(grp["temperature_2m_max"].mean()), 1),
            "total_precip_7d_mm": round(float(grp["precipitation_sum"].sum()), 1),
            "total_snowfall_7d_cm": round(float(grp["snowfall_sum"].sum()), 1),
            "max_wind_gust_kmh": round(float(grp["wind_gusts_10m_max"].max()), 1),
        })

    if is_event_only_cat:
        limitation_note = (
            f"The '{category}' ML model is trained on historical NOAA Storm Events records (severity/impact classification) "
            "and requires hydrological or convective storm-cell inputs not provided by daily surface forecasts alone. "
            "Showing verified Open-Meteo 7-day meteorological forecast indicators without fabricating ML risk probabilities."
        )
    elif not ml_available:
        limitation_note = (
            f"No trained ML model found for '{category}'. Showing live Open-Meteo 7-day meteorological forecast inputs. "
            f"Run 'python manage.py train_models --category {category}' to enable ML risk predictions."
        )
    else:
        limitation_note = None

    return {
        "category": category,
        "category_name": CATEGORIES[category]["name"],
        "state_filter": state_abbr,
        "generated_at": generated_at,
        "period_start": daily_outlook[0]["date"] if daily_outlook else None,
        "period_end": daily_outlook[-1]["date"] if daily_outlook else None,
        "external_forecast_source": "Open-Meteo Weather Forecast API (7-Day Daily Meteorological Forecast)",
        "ml_available": ml_available,
        "model_info": {
            "selected_model": metadata.get("selected_model") if metadata else None,
            "version": metadata.get("version") if metadata else None,
            "trained_at": metadata.get("trained_at") if metadata else None,
            "primary_metric": metadata.get("primary_metric") if metadata else None,
            "primary_metric_value": metadata.get("primary_metric_value") if metadata else None,
        },
        "limitation_note": limitation_note,
        "daily_outlook": daily_outlook,
        "state_outlook": state_outlook,
    }
