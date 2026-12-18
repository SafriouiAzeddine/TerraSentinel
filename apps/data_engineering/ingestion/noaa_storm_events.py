"""Ingestion module for NOAA NCEI Storm Events Database (official US historical hazard records)."""

from __future__ import annotations

import gzip
import io
import re
import time
from pathlib import Path
from typing import Iterable

import pandas as pd
import requests

NOAA_INDEX_URL = "https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/"

CATEGORY_EVENT_TYPES = {
    "storms": {
        "Thunderstorm Wind",
        "Tornado",
        "Hail",
        "High Wind",
        "Strong Wind",
        "Lightning",
        "Winter Storm",
        "Tropical Storm",
        "Hurricane",
        "Hurricane (Typhoon)",
        "Tropical Depression",
        "Marine Thunderstorm Wind",
        "Marine High Wind",
        "Funnel Cloud",
        "Waterspout",
    },
    "floods": {
        "Flash Flood",
        "Flood",
        "Coastal Flood",
        "Lakeshore Flood",
        "Debris Flow",
    },
    "snowfall": {
        "Heavy Snow",
        "Blizzard",
        "Lake-Effect Snow",
        "Winter Weather",
        "Ice Storm",
        "Sleet",
    },
    "drought": {
        "Drought",
        "Wildfire",
        "Dust Storm",
        "Dust Devil",
    },
    "precipitation": {
        "Heavy Rain",
    },
    "heatwaves": {
        "Excessive Heat",
        "Heat",
    },
}

RELEVANT_COLUMNS = [
    "EVENT_ID",
    "EPISODE_ID",
    "STATE",
    "STATE_FIPS",
    "YEAR",
    "MONTH_NAME",
    "EVENT_TYPE",
    "CZ_TYPE",
    "CZ_FIPS",
    "CZ_NAME",
    "BEGIN_DATE_TIME",
    "END_DATE_TIME",
    "INJURIES_DIRECT",
    "INJURIES_INDIRECT",
    "DEATHS_DIRECT",
    "DEATHS_INDIRECT",
    "DAMAGE_PROPERTY",
    "DAMAGE_CROPS",
    "SOURCE",
    "MAGNITUDE",
    "MAGNITUDE_TYPE",
    "FLOOD_CAUSE",
    "TOR_F_SCALE",
    "BEGIN_LAT",
    "BEGIN_LON",
    "END_LAT",
    "END_LON",
]


def fetch_noaa_file_catalog(start_year: int = 1996, end_year: int = 2025) -> dict[int, str]:
    """Fetch the NOAA directory listing and map each year to its latest details CSV.GZ filename."""
    resp = requests.get(NOAA_INDEX_URL, timeout=30)
    resp.raise_for_status()
    pattern = re.compile(r'href="(StormEvents_details-ftp_v1\.0_d(\d{4})_c\d+\.csv\.gz)"')
    catalog: dict[int, str] = {}
    for filename, year_str in pattern.findall(resp.text):
        year = int(year_str)
        if start_year <= year <= end_year:
            catalog[year] = filename
    return dict(sorted(catalog.items()))


def download_and_extract_noaa_categories(
    raw_dir: Path,
    categories: Iterable[str] = ("storms", "floods"),
    start_year: int = 1996,
    end_year: int = 2025,
) -> dict[str, Path]:
    """Download NOAA Storm Events yearly files and split real events into category raw CSVs."""
    cache_dir = raw_dir / "_noaa_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    catalog = fetch_noaa_file_catalog(start_year=start_year, end_year=end_year)
    if not catalog:
        raise RuntimeError("Could not find NOAA Storm Events files in directory index.")

    target_categories = list(categories)
    frames_by_cat: dict[str, list[pd.DataFrame]] = {cat: [] for cat in target_categories}

    for year, filename in catalog.items():
        cached_gz = cache_dir / filename
        if not cached_gz.exists():
            url = NOAA_INDEX_URL + filename
            print(f"[NOAA] Downloading {filename} ...")
            r = requests.get(url, timeout=90)
            r.raise_for_status()
            cached_gz.write_bytes(r.content)
            time.sleep(0.15)

        with gzip.open(cached_gz, "rt", encoding="utf-8", errors="replace") as gz_file:
            df = pd.read_csv(
                gz_file,
                usecols=lambda c: c in RELEVANT_COLUMNS,
                low_memory=False,
            )

        for cat in target_categories:
            allowed_types = CATEGORY_EVENT_TYPES[cat]
            sub = df[df["EVENT_TYPE"].isin(allowed_types)].copy()
            if not sub.empty:
                frames_by_cat[cat].append(sub)

    output_paths: dict[str, Path] = {}
    for cat in target_categories:
        cat_dir = raw_dir / cat
        cat_dir.mkdir(parents=True, exist_ok=True)
        out_path = cat_dir / f"noaa_{cat}.parquet"
        if frames_by_cat[cat]:
            combined = pd.concat(frames_by_cat[cat], ignore_index=True)
            combined.to_parquet(out_path, index=False)
            print(f"[NOAA] Saved {len(combined):,} raw records to {out_path}")
        else:
            pd.DataFrame(columns=RELEVANT_COLUMNS).to_parquet(out_path, index=False)
        output_paths[cat] = out_path

    return output_paths
