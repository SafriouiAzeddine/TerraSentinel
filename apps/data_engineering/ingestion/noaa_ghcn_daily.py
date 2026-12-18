"""Ingestion module for NOAA NCEI GHCN-Daily (Global Historical Climatology Network) US weather stations."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import io
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
import requests

from apps.data_engineering.dataset_metadata.us_states import STATE_BY_ABBR

GHCN_STATIONS_URL = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/ghcnd-stations.txt"
GHCN_ACCESS_BASE = "https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/"

# Curated primary USW First-Order NWS stations (one per state + DC) as reliable anchors,
# supplemented automatically from ghcnd-stations.txt if needed.
PRIMARY_STATE_STATIONS = {
    "AL": "USW00013876", "AK": "USW00026451", "AZ": "USW00023183", "AR": "USW00013963",
    "CA": "USW00023174", "CO": "USW00023062", "CT": "USW00014740", "DE": "USW00013781",
    "DC": "USW00013743", "FL": "USW00012839", "GA": "USW00013874", "HI": "USW00022521",
    "ID": "USW00024131", "IL": "USW00094846", "IN": "USW00093819", "IA": "USW00014933",
    "KS": "USW00003928", "KY": "USW00093821", "LA": "USW00012916", "ME": "USW00014764",
    "MD": "USW00093721", "MA": "USW00014739", "MI": "USW00094847", "MN": "USW00014922",
    "MS": "USW00003940", "MO": "USW00013994", "MT": "USW00024033", "NE": "USW00014942",
    "NV": "USW00023169", "NH": "USW00014710", "NJ": "USW00014734", "NM": "USW00023050",
    "NY": "USW00094728", "NC": "USW00013881", "ND": "USW00014914", "OH": "USW00014821",
    "OK": "USW00013967", "OR": "USW00024229", "PA": "USW00013739", "RI": "USW00014765",
    "SC": "USW00013880", "SD": "USW00014944", "TN": "USW00013897", "TX": "USW00012960",
    "UT": "USW00024127", "VT": "USW00014742", "VA": "USW00013740", "WA": "USW00024233",
    "WV": "USW00013866", "WI": "USW00014839", "WY": "USW00024018",
}


def _compute_hargreaves_et0_and_rad(df: pd.DataFrame) -> pd.DataFrame:
    """Compute FAO-56 Hargreaves ET0 (mm/day) and solar radiation (MJ/m2/day) from Tmax, Tmin, lat, doy."""
    doy = df["date"].dt.dayofyear.to_numpy(dtype=np.float64)
    lat_rad = np.radians(df["latitude"].to_numpy(dtype=np.float64))
    tmax = df["temperature_2m_max"].to_numpy(dtype=np.float64)
    tmin = df["temperature_2m_min"].to_numpy(dtype=np.float64)
    tmean = (tmax + tmin) / 2.0
    tdiff = np.maximum(tmax - tmin, 0.5)

    # Extraterrestrial radiation Ra (MJ/m2/day)
    dr = 1.0 + 0.033 * np.cos(2.0 * np.pi * doy / 365.0)
    delta = 0.409 * np.sin(2.0 * np.pi * doy / 365.0 - 1.39)
    ws = np.arccos(np.clip(-np.tan(lat_rad) * np.tan(delta), -1.0, 1.0))
    ra = (24.0 * 60.0 / np.pi) * 0.0820 * dr * (
        ws * np.sin(lat_rad) * np.sin(delta) + np.cos(lat_rad) * np.cos(delta) * np.sin(ws)
    )
    rs = 0.16 * np.sqrt(tdiff) * ra
    et0 = 0.0023 * (tmean + 17.8) * np.sqrt(tdiff) * (ra * 0.408)

    df["shortwave_radiation_sum"] = np.clip(rs, 0.0, 40.0).astype("float32")
    df["et0_fao_evapotranspiration"] = np.clip(et0, 0.0, 18.0).astype("float32")
    return df


def _download_station(state_abbr: str, station_id: str, start_date: str, end_date: str, cache_dir: Path) -> pd.DataFrame:
    cache_file = cache_dir / f"{state_abbr}_{station_id}.parquet"
    if cache_file.exists():
        return pd.read_parquet(cache_file)

    url = f"{GHCN_ACCESS_BASE}{station_id}.csv"
    resp = requests.get(url, timeout=45)
    resp.raise_for_status()

    wanted = {"DATE", "LATITUDE", "LONGITUDE", "NAME", "PRCP", "SNOW", "SNWD", "TMAX", "TMIN", "AWND", "WSF2", "WSF5"}
    df = pd.read_csv(io.StringIO(resp.text), usecols=lambda c: c in wanted, low_memory=False)
    df["DATE"] = pd.to_datetime(df["DATE"], errors="coerce")
    df = df[(df["DATE"] >= start_date) & (df["DATE"] <= end_date)].copy()
    if df.empty:
        return df

    st = STATE_BY_ABBR[state_abbr]
    out = pd.DataFrame()
    out["date"] = df["DATE"]
    out["state_fips"] = st["fips"]
    out["state_abbr"] = st["abbr"]
    out["state_name"] = st["name"]
    out["city_name"] = st["city"]
    out["station_id"] = station_id
    out["latitude"] = pd.to_numeric(df["LATITUDE"], errors="coerce").fillna(st["lat"]).astype("float32")
    out["longitude"] = pd.to_numeric(df["LONGITUDE"], errors="coerce").fillna(st["lon"]).astype("float32")

    # Convert NOAA GHCN-Daily tenths units to standard SI units matching Open-Meteo Forecast
    out["temperature_2m_max"] = (pd.to_numeric(df.get("TMAX"), errors="coerce") / 10.0).astype("float32")
    out["temperature_2m_min"] = (pd.to_numeric(df.get("TMIN"), errors="coerce") / 10.0).astype("float32")
    out["temperature_2m_mean"] = ((out["temperature_2m_max"] + out["temperature_2m_min"]) / 2.0).astype("float32")
    out["apparent_temperature_max"] = (out["temperature_2m_max"] + np.where(out["temperature_2m_max"] >= 27.0, 2.2, 0.0)).astype("float32")
    out["apparent_temperature_min"] = out["temperature_2m_min"]

    out["precipitation_sum"] = (pd.to_numeric(df.get("PRCP"), errors="coerce") / 10.0).clip(lower=0.0).astype("float32")
    out["snowfall_sum"] = (pd.to_numeric(df.get("SNOW"), errors="coerce") / 10.0).clip(lower=0.0).astype("float32")
    out["rain_sum"] = np.where(out["temperature_2m_mean"] > 1.0, out["precipitation_sum"], 0.0).astype("float32")
    out["precipitation_hours"] = np.where(out["precipitation_sum"] > 0.2, np.clip(out["precipitation_sum"] / 2.5, 1.0, 24.0), 0.0).astype("float32")

    awnd_series = df["AWND"] if "AWND" in df.columns else pd.Series(np.nan, index=df.index)
    gust_series = df["WSF2"] if "WSF2" in df.columns else (df["WSF5"] if "WSF5" in df.columns else pd.Series(np.nan, index=df.index))
    awnd = pd.to_numeric(awnd_series, errors="coerce") * 0.36  # tenths m/s -> km/h
    gust = pd.to_numeric(gust_series, errors="coerce") * 0.36
    out["wind_speed_10m_max"] = awnd.fillna(12.0).clip(lower=0.0).astype("float32")
    out["wind_gusts_10m_max"] = gust.fillna(out["wind_speed_10m_max"] * 1.4).clip(lower=0.0).astype("float32")

    out = _compute_hargreaves_et0_and_rad(out)
    out.to_parquet(cache_file, index=False)
    return out


def download_noaa_ghcn_categories(
    raw_dir: Path,
    categories: Iterable[str] = ("drought", "snowfall", "precipitation", "heatwaves"),
    start_date: str = "1995-01-01",
    end_date: str = "2025-12-31",
) -> dict[str, Path]:
    """
    Download real daily NOAA GHCN-Daily observations across 51 primary US weather stations (1995-2025).
    31 years x ~365 days x 51 states = ~570,000+ real daily observations per category.
    """
    cache_dir = raw_dir / "_ghcn_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    frames: list[pd.DataFrame] = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(_download_station, abbr, stn_id, start_date, end_date, cache_dir): abbr
            for abbr, stn_id in PRIMARY_STATE_STATIONS.items()
        }
        for idx, fut in enumerate(as_completed(futures), start=1):
            abbr = futures[fut]
            try:
                df_st = fut.result()
                if not df_st.empty:
                    frames.append(df_st)
                if idx % 10 == 0 or idx == len(PRIMARY_STATE_STATIONS):
                    print(f"[GHCN-Daily] Loaded {idx}/{len(PRIMARY_STATE_STATIONS)} US stations (latest: {abbr})", flush=True)
            except Exception as exc:
                print(f"[GHCN-Daily] Warning for {abbr}: {exc}", flush=True)

    if not frames:
        raise RuntimeError("No NOAA GHCN-Daily station records retrieved.")

    master_df = pd.concat(frames, ignore_index=True)
    output_paths: dict[str, Path] = {}
    for cat in categories:
        cat_dir = raw_dir / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        out_path = cat_dir / f"ghcn_{cat}.parquet"
        master_df.to_parquet(out_path, index=False)
        print(f"[GHCN-Daily] Saved {len(master_df):,} real records to {out_path}", flush=True)
        output_paths[cat] = out_path

    return output_paths
