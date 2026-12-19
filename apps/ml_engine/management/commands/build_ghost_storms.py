"""Management command to precompute Ghost Storm backtest JSON files.

Replays 3 historic winter disasters through the trained snowfall prediction
engine using observed daily conditions and writes small JSON files under
data_samples/ghost_storms/ so the deployed app never needs data/ at runtime.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.data_engineering.dataset_metadata.us_states import normalize_state_name
from apps.ml_engine.prediction.seven_day_predictor import score_forecast_rows
from apps.ml_engine.services.registry import load_model_metadata

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
ALERT_THRESHOLD = 0.50

GHOST_STORMS: list[dict[str, Any]] = [
    {
        "slug": "uri-texas-2021",
        "title": "Winter Storm Uri",
        "location_label": "Austin / Central Texas (TX)",
        "state_abbr": "TX",
        "lat": 30.2672,
        "lon": -97.7431,
        "storm_date": "2021-02-15",
        "start_date": "2021-02-05",
        "end_date": "2021-02-18",
        "sample_status": "In validation period (trained through 2016, validated through 2021-05)",
        "what_this_means": (
            "The snowfall risk score rose to 29.3% on Feb 15, 2021 but stayed below the 50% alert line. "
            "In Texas, extreme cold and ice-grid failures are rare in historical training data, so a snowfall-only "
            "indicator misses cold-snap disasters unless paired with temperature and power-outage planning."
        ),
    },
    {
        "slug": "buffalo-blizzard-2022",
        "title": "Buffalo Lake-Effect Blizzard",
        "location_label": "Buffalo, New York (NY)",
        "state_abbr": "NY",
        "lat": 42.8864,
        "lon": -78.8784,
        "storm_date": "2022-11-18",
        "start_date": "2022-11-08",
        "end_date": "2022-11-21",
        "sample_status": "Out-of-sample (after 2021-05 validation cutoff)",
        "what_this_means": (
            "The risk score crossed the 50% alert line on Nov 18 and peaked at 87.4% on Nov 19 as heavy lake-effect "
            "snow hit Buffalo, showing a strong signal when cold air and heavy precipitation align."
        ),
    },
    {
        "slug": "elliott-ohio-2022",
        "title": "Winter Storm Elliott",
        "location_label": "Cleveland / Northern Ohio (OH)",
        "state_abbr": "OH",
        "lat": 41.4993,
        "lon": -81.6944,
        "storm_date": "2022-12-23",
        "start_date": "2022-12-13",
        "end_date": "2022-12-26",
        "sample_status": "Out-of-sample (after 2021-05 validation cutoff)",
        "what_this_means": (
            "The score reached 43.0% on Dec 23 — a moderate signal just below the 50% alert line — because Elliott's "
            "worst impacts in Ohio came from a rapid flash freeze and high winds rather than extreme snowfall totals."
        ),
    },
]


def _load_rows_from_parquet(storm: dict[str, Any]) -> list[dict[str, Any]]:
    parquet_path = Path(settings.BASE_DIR) / "data" / "processed" / "snowfall" / "snowfall_clean.parquet"
    if not parquet_path.exists():
        raise FileNotFoundError(str(parquet_path))

    df = pd.read_parquet(parquet_path)
    df["date_str"] = df["date"].astype(str).str.slice(0, 10)
    sub = df[
        (df["state_abbr"] == storm["state_abbr"])
        & (df["date_str"] >= storm["start_date"])
        & (df["date_str"] <= storm["end_date"])
    ].copy()
    if sub.empty:
        return []

    sub = sub.sort_values("date_str")
    # Average across stations/rows per day for the state if multiple rows exist.
    num_cols = [
        "temperature_2m_max", "temperature_2m_min", "precipitation_sum",
        "rain_sum", "snowfall_sum", "precipitation_hours",
        "wind_speed_10m_max", "wind_gusts_10m_max",
    ]
    agg = {c: "mean" for c in num_cols if c in sub.columns}
    daily = sub.groupby("date_str", as_index=False).agg(agg)

    st = normalize_state_name(storm["state_abbr"])
    rows: list[dict[str, Any]] = []
    for _, r in daily.iterrows():
        rows.append({
            "state_fips": st["fips"],
            "state_abbr": st["abbr"],
            "state_name": st["name"],
            "city_name": storm["location_label"],
            "latitude": storm["lat"],
            "longitude": storm["lon"],
            "date": r["date_str"],
            "temperature_2m_max": float(r.get("temperature_2m_max", 0.0)),
            "temperature_2m_min": float(r.get("temperature_2m_min", 0.0)),
            "precipitation_sum": float(r.get("precipitation_sum", 0.0)),
            "rain_sum": float(r.get("rain_sum", 0.0)),
            "snowfall_sum": float(r.get("snowfall_sum", 0.0)),
            "precipitation_hours": float(r.get("precipitation_hours", 0.0)),
            "wind_speed_10m_max": float(r.get("wind_speed_10m_max", 0.0)),
            "wind_gusts_10m_max": float(r.get("wind_gusts_10m_max", 0.0)),
            "et0_fao_evapotranspiration": float(r.get("et0_fao_evapotranspiration", 0.0)),
        })
    return rows


def _load_rows_from_archive(storm: dict[str, Any]) -> list[dict[str, Any]]:
    st = normalize_state_name(storm["state_abbr"])
    daily_vars = [
        "temperature_2m_max", "temperature_2m_min", "precipitation_sum",
        "rain_sum", "snowfall_sum", "precipitation_hours",
        "wind_speed_10m_max", "wind_gusts_10m_max",
    ]
    resp = requests.get(
        OPEN_METEO_ARCHIVE_URL,
        params={
            "latitude": storm["lat"],
            "longitude": storm["lon"],
            "start_date": storm["start_date"],
            "end_date": storm["end_date"],
            "daily": ",".join(daily_vars),
            "timezone": "UTC",
        },
        timeout=20,
    )
    resp.raise_for_status()
    daily = resp.json().get("daily", {})
    dates = daily.get("time", [])
    rows: list[dict[str, Any]] = []
    for i, d_str in enumerate(dates):
        row: dict[str, Any] = {
            "state_fips": st["fips"],
            "state_abbr": st["abbr"],
            "state_name": st["name"],
            "city_name": storm["location_label"],
            "latitude": storm["lat"],
            "longitude": storm["lon"],
            "date": d_str,
        }
        for var in daily_vars:
            vals = daily.get(var, [])
            row[var] = float(vals[i]) if i < len(vals) and vals[i] is not None else 0.0
        row["et0_fao_evapotranspiration"] = 0.0
        rows.append(row)
    return rows


class Command(BaseCommand):
    help = "Precompute Ghost Storm backtest JSON files into data_samples/ghost_storms/."

    def add_arguments(self, parser):
        parser.add_argument(
            "--archive",
            action="store_true",
            help="Fallback to Open-Meteo Historical Archive observed weather when data/processed is absent.",
        )

    def handle(self, *args, **options):
        parquet_path = Path(settings.BASE_DIR) / "data" / "processed" / "snowfall" / "snowfall_clean.parquet"
        use_archive = options["archive"]
        if not parquet_path.exists() and not use_archive:
            raise CommandError(
                f"Missing {parquet_path}. Run locally where data/ exists, or pass --archive "
                "to use Open-Meteo Historical Archive observed conditions."
            )

        out_dir = Path(settings.BASE_DIR) / "data_samples" / "ghost_storms"
        out_dir.mkdir(parents=True, exist_ok=True)

        meta = load_model_metadata("snowfall") or {}
        sel = meta.get("selected_model")
        test_metrics = (meta.get("candidates") or {}).get(sel, {}).get("test", {}) if sel else {}
        quality = {
            "roc_auc": test_metrics.get("roc_auc"),
            "precision": test_metrics.get("precision"),
            "recall": test_metrics.get("recall"),
        }

        for storm in GHOST_STORMS:
            rows = (
                _load_rows_from_archive(storm)
                if use_archive or not parquet_path.exists()
                else _load_rows_from_parquet(storm)
            )
            if not rows:
                raise CommandError(f"No observed rows found for {storm['slug']}.")

            scores, _ = score_forecast_rows("snowfall", rows)
            if scores is None:
                raise CommandError("Trained snowfall prediction engine not found.")

            timeline = []
            for row, score in zip(rows, scores):
                timeline.append({
                    "date": row["date"],
                    "risk_score": round(float(score), 4),
                    "temp_min_c": round(float(row["temperature_2m_min"]), 1),
                    "temp_max_c": round(float(row["temperature_2m_max"]), 1),
                    "snowfall_cm": round(float(row["snowfall_sum"]), 1),
                    "wind_gusts_kmh": round(float(row["wind_gusts_10m_max"]), 1),
                    "crossed_threshold": float(score) >= ALERT_THRESHOLD,
                })

            peak = max(timeline, key=lambda d: d["risk_score"])
            first_alert = next((d["date"] for d in timeline if d["crossed_threshold"]), None)

            payload = {
                "slug": storm["slug"],
                "title": storm["title"],
                "location_label": storm["location_label"],
                "state_abbr": storm["state_abbr"],
                "storm_date": storm["storm_date"],
                "alert_threshold": ALERT_THRESHOLD,
                "input_basis": "with accurate forecasts (observed daily conditions)",
                "sample_status": storm["sample_status"],
                "model_quality": quality,
                "peak_risk_score": peak["risk_score"],
                "peak_date": peak["date"],
                "first_alert_date": first_alert,
                "warned_before_storm": bool(first_alert and first_alert <= storm["storm_date"]),
                "what_this_means": storm["what_this_means"],
                "timeline": timeline,
            }

            out_file = out_dir / f"{storm['slug']}.json"
            out_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            self.stdout.write(
                f"Wrote {out_file.name}: peak={peak['risk_score']:.3f} on {peak['date']}, "
                f"first_alert={first_alert}"
            )
