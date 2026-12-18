"""Ingestion module for Open-Meteo Historical Weather API (ERA5 / ERA5-Land reanalysis)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Iterable

import pandas as pd
import requests

from apps.data_engineering.dataset_metadata.us_states import US_STATES

OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

CATEGORY_DAILY_VARIABLES = {
    "drought": [
        "temperature_2m_max",
        "temperature_2m_min",
        "temperature_2m_mean",
        "precipitation_sum",
        "et0_fao_evapotranspiration",
        "shortwave_radiation_sum",
        "wind_speed_10m_max",
    ],
    "snowfall": [
        "temperature_2m_max",
        "temperature_2m_min",
        "temperature_2m_mean",
        "precipitation_sum",
        "rain_sum",
        "snowfall_sum",
        "precipitation_hours",
        "wind_speed_10m_max",
        "wind_gusts_10m_max",
    ],
    "precipitation": [
        "temperature_2m_max",
        "temperature_2m_min",
        "precipitation_sum",
        "rain_sum",
        "snowfall_sum",
        "precipitation_hours",
        "wind_speed_10m_max",
        "wind_gusts_10m_max",
        "shortwave_radiation_sum",
    ],
    "heatwaves": [
        "temperature_2m_max",
        "temperature_2m_min",
        "temperature_2m_mean",
        "apparent_temperature_max",
        "apparent_temperature_min",
        "et0_fao_evapotranspiration",
        "shortwave_radiation_sum",
        "wind_speed_10m_max",
        "precipitation_sum",
    ],
}

ALL_DAILY_VARIABLES = sorted(
    {var for vars_list in CATEGORY_DAILY_VARIABLES.values() for var in vars_list}
)


def _fetch_batch_daily_history(
    states_batch: list[dict],
    start_date: str,
    end_date: str,
    daily_vars: list[str],
    max_retries: int = 5,
) -> list[pd.DataFrame]:
    """Fetch historical daily weather for a batch of US states in one API call."""
    params = {
        "latitude": ",".join(str(s["lat"]) for s in states_batch),
        "longitude": ",".join(str(s["lon"]) for s in states_batch),
        "start_date": start_date,
        "end_date": end_date,
        "daily": ",".join(daily_vars),
        "timezone": "UTC",
    }
    for attempt in range(max_retries):
        try:
            resp = requests.get(OPEN_METEO_ARCHIVE_URL, params=params, timeout=120)
            if resp.status_code == 429:
                wait = 20 * (attempt + 1)
                print(f"[Open-Meteo] Rate limited (429), sleeping {wait}s...", flush=True)
                time.sleep(wait)
                continue
            resp.raise_for_status()
            raw = resp.json()
            payloads = raw if isinstance(raw, list) else [raw]
            frames: list[pd.DataFrame] = []
            for state, item in zip(states_batch, payloads):
                daily = item.get("daily", {})
                if not daily or "time" not in daily:
                    continue
                df = pd.DataFrame(daily)
                df.rename(columns={"time": "date"}, inplace=True)
                df["state_fips"] = state["fips"]
                df["state_abbr"] = state["abbr"]
                df["state_name"] = state["name"]
                df["city_name"] = state["city"]
                df["latitude"] = state["lat"]
                df["longitude"] = state["lon"]
                frames.append(df)
            return frames
        except requests.RequestException as exc:
            if attempt == max_retries - 1:
                raise RuntimeError(f"Failed fetching Open-Meteo batch: {exc}") from exc
            time.sleep(4.0 * (attempt + 1))
    return []


def download_open_meteo_historical(
    raw_dir: Path,
    categories: Iterable[str] = ("drought", "snowfall", "precipitation", "heatwaves"),
    start_date: str = "2005-01-01",
    end_date: str = "2025-12-31",
) -> dict[str, Path]:
    """
    Download real daily meteorological reanalysis observations across all 50 US states + DC.
    2005-01-01 to 2025-12-31 = 7,670 days x 51 locations = ~391,170 real records per category.
    """
    cache_dir = raw_dir / "_open_meteo_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    state_frames: list[pd.DataFrame] = []
    missing_states: list[dict] = []

    for state in US_STATES:
        cache_file = cache_dir / f"{state['abbr']}_{start_date}_{end_date}.parquet"
        if cache_file.exists():
            state_frames.append(pd.read_parquet(cache_file))
        else:
            missing_states.append(state)

    batch_size = 5
    for i in range(0, len(missing_states), batch_size):
        batch = missing_states[i : i + batch_size]
        abbrs = ",".join(s["abbr"] for s in batch)
        print(f"[Open-Meteo] Fetching batch [{abbrs}] ({start_date}..{end_date})...", flush=True)
        frames = _fetch_batch_daily_history(batch, start_date, end_date, ALL_DAILY_VARIABLES)
        for df_state in frames:
            st_abbr = df_state["state_abbr"].iloc[0]
            cache_file = cache_dir / f"{st_abbr}_{start_date}_{end_date}.parquet"
            df_state.to_parquet(cache_file, index=False)
            state_frames.append(df_state)
        time.sleep(3.0)

    if not state_frames:
        raise RuntimeError("No Open-Meteo historical records were retrieved.")

    master_df = pd.concat(state_frames, ignore_index=True)
    output_paths: dict[str, Path] = {}

    base_cols = ["date", "state_fips", "state_abbr", "state_name", "city_name", "latitude", "longitude"]
    for cat in categories:
        cat_dir = raw_dir / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        out_path = cat_dir / f"open_meteo_{cat}.parquet"
        cols = base_cols + [c for c in CATEGORY_DAILY_VARIABLES[cat] if c in master_df.columns]
        cat_df = master_df[cols].copy()
        cat_df.to_parquet(out_path, index=False)
        print(f"[Open-Meteo] Saved {len(cat_df):,} raw records to {out_path}", flush=True)
        output_paths[cat] = out_path

    return output_paths
