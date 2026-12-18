"""Independent data cleaning and preprocessing pipelines for all six environmental categories."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from apps.data_engineering.dataset_metadata.categories import CATEGORIES
from apps.data_engineering.dataset_metadata.us_states import STATE_BY_NAME, normalize_state_name
from apps.data_engineering.feature_engineering.features import (
    add_geographic_features,
    add_temporal_features,
    engineer_drought_features,
    engineer_heatwave_features,
    engineer_precipitation_features,
    engineer_snowfall_features,
)
from apps.data_engineering.validation.validators import (
    DataQualityReport,
    clip_outliers_iqr,
    compute_missing_stats,
    parse_noaa_damage,
    validate_us_coordinates,
)


def _clean_open_meteo_category(
    category: str,
    raw_path: Path,
    processed_dir: Path,
    reports_dir: Path,
    numeric_cols: list[str],
    engineer_fn,
) -> DataQualityReport:
    if not raw_path.exists():
        raise FileNotFoundError(f"Raw dataset missing for {category}: {raw_path}")

    df = pd.read_parquet(raw_path)
    original_count = len(df)
    missing_before = compute_missing_stats(df)

    # 1. Parse and validate dates
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    valid_date_mask = df["date"].notna()

    # 2. Validate US coordinates
    valid_coord_mask = validate_us_coordinates(df, "latitude", "longitude")
    valid_state_mask = df["state_abbr"].notna() & (df["state_abbr"].astype(str).str.len() == 2)

    valid_mask = valid_date_mask & valid_coord_mask & valid_state_mask
    invalid_removed = int((~valid_mask).sum())
    df = df[valid_mask].copy()

    # 3. Remove duplicates on (state_abbr, date)
    before_dedup = len(df)
    df = df.drop_duplicates(subset=["state_abbr", "date"], keep="first").copy()
    removed_duplicates = int(before_dedup - len(df))

    # 4. Handle missing values & outliers in numeric measurements
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
            # Interpolate within each state chronologically, then fill remaining with state median
            df[col] = df.groupby("state_abbr")[col].transform(lambda s: s.interpolate(limit_direction="both"))
            df[col] = df[col].fillna(df[col].median())
            df[col] = clip_outliers_iqr(df[col], 0.0005, 0.9995).astype("float32")

    # Enforce physical non-negativity for fluxes/precipitation/wind
    for non_neg in ("precipitation_sum", "rain_sum", "snowfall_sum", "precipitation_hours", "et0_fao_evapotranspiration", "shortwave_radiation_sum", "wind_speed_10m_max", "wind_gusts_10m_max"):
        if non_neg in df.columns:
            df[non_neg] = df[non_neg].clip(lower=0.0)

    # 5. Feature engineering
    df = add_temporal_features(df, "date")
    df = add_geographic_features(df)
    df = engineer_fn(df)
    df["category"] = category

    # 6. Save cleaned dataset
    out_dir = processed_dir / category
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{category}_clean.parquet"
    df.to_parquet(out_path, index=False)

    report = DataQualityReport(
        category=category,
        data_sources=CATEGORIES[category]["data_sources"],
        original_record_count=original_count,
        cleaned_record_count=len(df),
        removed_duplicates=removed_duplicates,
        invalid_records_removed=invalid_removed,
        missing_value_stats=missing_before,
        date_range={
            "min_date": str(df["date"].min().date()) if not df.empty else None,
            "max_date": str(df["date"].max().date()) if not df.empty else None,
        },
        geographic_coverage={
            "state_count": int(df["state_abbr"].nunique()),
            "states": sorted(df["state_abbr"].unique().tolist()),
        },
        final_feature_count=len(df.columns),
        final_columns=list(df.columns),
        meets_100k_minimum=len(df) >= 100_000,
    )
    report.to_json(reports_dir / f"{category}_quality_report.json")
    return report


def _clean_noaa_category(
    category: str,
    raw_path: Path,
    processed_dir: Path,
    reports_dir: Path,
) -> DataQualityReport:
    if not raw_path.exists():
        raise FileNotFoundError(f"Raw dataset missing for {category}: {raw_path}")

    df = pd.read_parquet(raw_path)
    original_count = len(df)
    missing_before = compute_missing_stats(df)

    # 1. Deduplicate by EVENT_ID
    before_dedup = len(df)
    if "EVENT_ID" in df.columns:
        df = df.drop_duplicates(subset=["EVENT_ID"], keep="first").copy()
    else:
        df = df.drop_duplicates().copy()
    removed_duplicates = int(before_dedup - len(df))

    # 2. Normalize state identifiers to 50 US states + DC
    state_info = df["STATE"].map(normalize_state_name)
    valid_state_mask = state_info.notna()
    df = df[valid_state_mask].copy()
    state_info = state_info[valid_state_mask]

    df["state_fips"] = state_info.map(lambda s: s["fips"])
    df["state_abbr"] = state_info.map(lambda s: s["abbr"])
    df["state_name"] = state_info.map(lambda s: s["name"])
    df["city_name"] = df.get("CZ_NAME", pd.Series("", index=df.index)).fillna("").astype(str).str.title()

    # 3. Parse BEGIN_DATE_TIME
    df["date"] = pd.to_datetime(df["BEGIN_DATE_TIME"], format="%d-%b-%y %H:%M:%S", errors="coerce")
    # Fallback for any rows with 4-digit year or ISO format
    missing_dt = df["date"].isna()
    if missing_dt.any():
        df.loc[missing_dt, "date"] = pd.to_datetime(df.loc[missing_dt, "BEGIN_DATE_TIME"], errors="coerce")

    # 4. Coordinates: use BEGIN_LAT/BEGIN_LON if valid US coords, else state centroid
    lat = pd.to_numeric(df.get("BEGIN_LAT"), errors="coerce")
    lon = pd.to_numeric(df.get("BEGIN_LON"), errors="coerce")
    centroid_lat = state_info.map(lambda s: s["lat"])
    centroid_lon = state_info.map(lambda s: s["lon"])
    df["latitude"] = lat.where(lat.between(17.0, 72.0), centroid_lat)
    df["longitude"] = lon.where(lon.between(-180.0, -64.0), centroid_lon)

    valid_mask = df["date"].notna() & validate_us_coordinates(df, "latitude", "longitude")
    invalid_removed = int((original_count - removed_duplicates) - valid_mask.sum())
    df = df[valid_mask].copy()

    # 5. Clean numeric impact & physical magnitude columns
    for col in ("INJURIES_DIRECT", "INJURIES_INDIRECT", "DEATHS_DIRECT", "DEATHS_INDIRECT"):
        df[col] = pd.to_numeric(df.get(col, 0), errors="coerce").fillna(0).clip(lower=0).astype("int32")

    df["damage_property_usd"] = df.get("DAMAGE_PROPERTY", pd.Series(0, index=df.index)).map(parse_noaa_damage).astype("float64")
    df["damage_crops_usd"] = df.get("DAMAGE_CROPS", pd.Series(0, index=df.index)).map(parse_noaa_damage).astype("float64")
    df["total_damage_usd"] = (df["damage_property_usd"] + df["damage_crops_usd"]).astype("float64")
    df["total_casualties"] = (
        df["INJURIES_DIRECT"] + df["INJURIES_INDIRECT"] + df["DEATHS_DIRECT"] + df["DEATHS_INDIRECT"]
    ).astype("int32")

    df["magnitude"] = pd.to_numeric(df.get("MAGNITUDE"), errors="coerce").fillna(0.0).clip(lower=0.0).astype("float32")
    df["event_type"] = df["EVENT_TYPE"].fillna("Unknown").astype(str)
    df["event_type_code"] = df["event_type"].astype("category").cat.codes.astype("int16")

    # Duration in hours
    end_dt = pd.to_datetime(df.get("END_DATE_TIME"), format="%d-%b-%y %H:%M:%S", errors="coerce")
    duration_hr = ((end_dt - df["date"]).dt.total_seconds() / 3600.0).fillna(1.0).clip(lower=0.0, upper=720.0)
    df["duration_hours"] = duration_hr.astype("float32")

    # Severity score & binary high-impact risk label
    log_dmg = np.log1p(df["total_damage_usd"])
    df["severity_score"] = np.clip(
        (log_dmg / 18.0) * 0.6 + np.clip(df["total_casualties"] / 5.0, 0.0, 1.0) * 0.25 + np.clip(df["magnitude"] / 80.0, 0.0, 1.0) * 0.15,
        0.0,
        1.0,
    ).astype("float32")
    df["risk_label"] = ((df["total_damage_usd"] >= 10_000.0) | (df["total_casualties"] >= 1) | (df["magnitude"] >= 50.0)).astype("int8")

    # 6. Temporal & Geographic features
    df = add_temporal_features(df, "date")
    df = add_geographic_features(df)
    df["category"] = category

    keep_cols = [
        "EVENT_ID", "category", "event_type", "event_type_code", "date", "year", "month", "day",
        "day_of_year", "season", "month_sin", "month_cos", "doy_sin", "doy_cos",
        "state_fips", "state_fips_num", "state_abbr", "state_name", "city_name",
        "latitude", "longitude", "magnitude", "duration_hours",
        "INJURIES_DIRECT", "DEATHS_DIRECT", "total_casualties",
        "damage_property_usd", "damage_crops_usd", "total_damage_usd",
        "severity_score", "risk_label",
    ]
    df = df[[c for c in keep_cols if c in df.columns]].copy()

    out_dir = processed_dir / category
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{category}_clean.parquet"
    df.to_parquet(out_path, index=False)

    report = DataQualityReport(
        category=category,
        data_sources=CATEGORIES[category]["data_sources"],
        original_record_count=original_count,
        cleaned_record_count=len(df),
        removed_duplicates=removed_duplicates,
        invalid_records_removed=max(invalid_removed, 0),
        missing_value_stats=missing_before,
        date_range={
            "min_date": str(df["date"].min().date()) if not df.empty else None,
            "max_date": str(df["date"].max().date()) if not df.empty else None,
        },
        geographic_coverage={
            "state_count": int(df["state_abbr"].nunique()),
            "states": sorted(df["state_abbr"].unique().tolist()),
        },
        final_feature_count=len(df.columns),
        final_columns=list(df.columns),
        meets_100k_minimum=len(df) >= 100_000,
    )
    report.to_json(reports_dir / f"{category}_quality_report.json")
    return report


def run_category_preprocessing(category: str, data_dir: Path) -> DataQualityReport:
    raw_dir = data_dir / "raw"
    processed_dir = data_dir / "processed"
    reports_dir = data_dir / "reports" / "data_quality"

    if category == "drought":
        return _clean_open_meteo_category(
            "drought",
            raw_dir / "drought" / "ghcn_drought.parquet",
            processed_dir,
            reports_dir,
            ["temperature_2m_max", "temperature_2m_min", "temperature_2m_mean", "precipitation_sum", "et0_fao_evapotranspiration", "shortwave_radiation_sum", "wind_speed_10m_max"],
            engineer_drought_features,
        )
    if category == "snowfall":
        return _clean_open_meteo_category(
            "snowfall",
            raw_dir / "snowfall" / "ghcn_snowfall.parquet",
            processed_dir,
            reports_dir,
            ["temperature_2m_max", "temperature_2m_min", "temperature_2m_mean", "precipitation_sum", "rain_sum", "snowfall_sum", "precipitation_hours", "wind_speed_10m_max", "wind_gusts_10m_max"],
            engineer_snowfall_features,
        )
    if category == "precipitation":
        return _clean_open_meteo_category(
            "precipitation",
            raw_dir / "precipitation" / "ghcn_precipitation.parquet",
            processed_dir,
            reports_dir,
            ["temperature_2m_max", "temperature_2m_min", "precipitation_sum", "rain_sum", "snowfall_sum", "precipitation_hours", "wind_speed_10m_max", "wind_gusts_10m_max", "shortwave_radiation_sum"],
            engineer_precipitation_features,
        )
    if category == "heatwaves":
        return _clean_open_meteo_category(
            "heatwaves",
            raw_dir / "heatwaves" / "ghcn_heatwaves.parquet",
            processed_dir,
            reports_dir,
            ["temperature_2m_max", "temperature_2m_min", "temperature_2m_mean", "apparent_temperature_max", "apparent_temperature_min", "et0_fao_evapotranspiration", "shortwave_radiation_sum", "wind_speed_10m_max", "precipitation_sum"],
            engineer_heatwave_features,
        )
    if category in ("floods", "storms"):
        return _clean_noaa_category(
            category,
            raw_dir / category / f"noaa_{category}.parquet",
            processed_dir,
            reports_dir,
        )
    raise ValueError(f"Unknown category: {category}")
