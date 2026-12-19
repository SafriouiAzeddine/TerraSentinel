"""Reusable backend filtering and aggregation services across all 6 environmental categories."""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from django.conf import settings

from apps.data_engineering.dataset_metadata.categories import CATEGORIES, CATEGORY_SLUGS
from apps.data_engineering.dataset_metadata.us_states import US_STATES, normalize_state_name

PRIMARY_METRIC_COL = {
    "drought": "water_deficit_30d",
    "snowfall": "snowfall_sum",
    "floods": "severity_score",
    "precipitation": "precipitation_sum",
    "storms": "magnitude",
    "heatwaves": "temperature_2m_max",
}

BASE_QUERY_COLS = [
    "category",
    "date",
    "year",
    "month",
    "state_abbr",
    "state_name",
    "state_fips",
    "city_name",
    "latitude",
    "longitude",
    "risk_label",
    "severity_score",
]

OPTIONAL_QUERY_COLS = [
    "event_type",
    "magnitude",
    "total_damage_usd",
    "total_casualties",
    "water_deficit_30d",
    "snowfall_sum",
    "precipitation_sum",
    "temperature_2m_max",
    "apparent_temperature_max",
]


def _processed_path(category: str) -> Path:
    return settings.BASE_DIR / "data" / "processed" / category / f"{category}_clean.parquet"


def _safe_float(value, digits: int = 4) -> float:
    """Float that is always JSON-safe (NaN/inf become 0.0)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(number) or math.isinf(number):
        return 0.0
    return round(number, digits)


# ---------------------------------------------------------------------------
# Precomputed summary fallback.
#
# The full data/processed/*.parquet datasets are too large to deploy, so
# `python manage.py export_data_samples` (run where data/ exists) writes a
# small data_samples/summary.json with per-category aggregates. That file IS
# committed to git, and the historical views below serve it whenever the
# parquet file for a category is missing. Live features (storm plan, winter
# alerts, 7-day outlook) never depend on either source.
# ---------------------------------------------------------------------------

def summary_path() -> Path:
    return settings.BASE_DIR / "data_samples" / "summary.json"


def load_data_summary() -> dict[str, Any]:
    path = summary_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def summary_for_category(category: str) -> dict[str, Any] | None:
    entry = (load_data_summary().get("categories") or {}).get(category)
    return entry if isinstance(entry, dict) and entry.get("total_records") else None


@lru_cache(maxsize=6)
def load_category_frame(category: str) -> pd.DataFrame:
    """Load and cache the cleaned Parquet dataset for a category (essential columns only)."""
    path = _processed_path(category)
    if not path.exists():
        return pd.DataFrame()

    # A missing, corrupt or schema-drifted dataset must degrade to the
    # empty/summary state, never crash a request with a 500.
    try:
        import pyarrow.parquet as pq

        schema_cols = set(pq.read_schema(path).names)
        required = {"date", "year", "month", "state_abbr", "risk_label", "severity_score"}
        if not required.issubset(schema_cols):
            return pd.DataFrame()
        cols = [c for c in BASE_QUERY_COLS + OPTIONAL_QUERY_COLS if c in schema_cols]
        df = pd.read_parquet(path, columns=cols)
    except Exception:
        return pd.DataFrame()
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
    return df


def _apply_filters(
    df: pd.DataFrame,
    year: int | None = None,
    month: int | None = None,
    state: str | None = None,
) -> pd.DataFrame:
    if df.empty:
        return df
    mask = pd.Series(True, index=df.index)
    if year is not None:
        mask &= df["year"] == int(year)
    if month is not None:
        mask &= df["month"] == int(month)
    if state:
        st = normalize_state_name(state)
        if st:
            mask &= df["state_abbr"] == st["abbr"]
        else:
            mask &= df["state_abbr"] == state.strip().upper()
    return df[mask]


def get_dataset_filter_options(category: str) -> dict[str, Any]:
    """Return dataset-aware available dates, years, months-by-year, and states."""
    df = load_category_frame(category)
    if df.empty:
        summary = summary_for_category(category)
        if summary:
            return {
                "category": category,
                "has_dataset": False,
                "data_source": "precomputed_summary",
                "total_records": summary.get("total_records"),
                "min_date": summary.get("min_date"),
                "max_date": summary.get("max_date"),
                "available_years": [],
                "months_by_year": {},
                "states": US_STATES,
            }
        return {
            "category": category,
            "has_dataset": False,
            "data_source": "none",
            "min_date": None,
            "max_date": None,
            "available_years": [],
            "months_by_year": {},
            "states": US_STATES,
        }

    years = sorted(int(y) for y in df["year"].dropna().unique())
    months_by_year: dict[str, list[int]] = {}
    for y, grp in df.groupby("year"):
        months_by_year[str(int(y))] = sorted(int(m) for m in grp["month"].dropna().unique())

    return {
        "category": category,
        "has_dataset": True,
        "data_source": "parquet",
        "total_records": int(len(df)),
        "min_date": str(df["date"].min().date()),
        "max_date": str(df["date"].max().date()),
        "available_years": years,
        "months_by_year": months_by_year,
        "states": US_STATES,
    }


def _dashboard_from_summary(
    category: str, summary: dict[str, Any], state: str | None = None
) -> dict[str, Any]:
    """Serve precomputed aggregates when the full dataset is not deployed."""
    map_states = summary.get("map_states") or []
    recent_events = summary.get("recent_events") or []
    kpis = dict(summary.get("kpis") or {})
    if state:
        st = normalize_state_name(state)
        abbr = st["abbr"] if st else state.strip().upper()
        map_states = [row for row in map_states if row.get("state_abbr") == abbr]
        recent_events = [row for row in recent_events if row.get("state_abbr") == abbr]
        if map_states:
            row = map_states[0]
            kpis = {
                "total_records": row.get("total_records", 0),
                "high_risk_events": row.get("high_risk_events", 0),
                "high_risk_pct": round(100.0 * (row.get("high_risk_rate") or 0), 2),
                "avg_severity": row.get("avg_severity", 0.0),
                "avg_primary_metric": row.get("avg_metric", 0.0),
                "primary_metric_label": CATEGORIES[category]["primary_metric_label"],
                "states_covered": 1,
            }
    return {
        "category": category,
        "category_meta": CATEGORIES[category],
        "has_data": True,
        "data_source": "precomputed_summary",
        "empty_message": None,
        "summary_note": (
            "Showing a precomputed summary of the full historical dataset "
            "(the raw data is too large to deploy). Year/month filtering "
            "needs the full dataset; state filtering works."
        ),
        "kpis": kpis,
        "map_states": map_states,
        "monthly_trend": summary.get("monthly_trend") or [],
        "yearly_trend": summary.get("yearly_trend") or [],
        "recent_events": recent_events,
    }


def get_filtered_dashboard_data(
    category: str,
    year: int | None = None,
    month: int | None = None,
    state: str | None = None,
) -> dict[str, Any]:
    """Synchronized backend query powering dashboard KPIs, map choropleth, charts, and event table."""
    if category not in CATEGORIES:
        raise ValueError(f"Unknown category: {category}")

    df_all = load_category_frame(category)
    if df_all.empty:
        summary = summary_for_category(category)
        if summary:
            return _dashboard_from_summary(category, summary, state=state)
        return {
            "category": category,
            "category_meta": CATEGORIES[category],
            "has_data": False,
            "data_source": "none",
            "empty_message": (
                f"Historical dataset for '{CATEGORIES[category]['name']}' is not "
                "deployed with this site. Live winter alerts, the 7-day outlook "
                "and My Storm Plan still work."
            ),
            "kpis": {},
            "map_states": [],
            "monthly_trend": [],
            "yearly_trend": [],
            "recent_events": [],
        }

    df = _apply_filters(df_all, year=year, month=month, state=state)
    if df.empty:
        return {
            "category": category,
            "category_meta": CATEGORIES[category],
            "has_data": False,
            "data_source": "parquet",
            "empty_message": "No data available for the selected period.",
            "kpis": {"total_records": 0, "high_risk_events": 0, "avg_severity": 0.0, "avg_primary_metric": 0.0},
            "map_states": [],
            "monthly_trend": [],
            "yearly_trend": [],
            "recent_events": [],
        }

    metric_col = PRIMARY_METRIC_COL.get(category, "severity_score")
    if metric_col not in df.columns:
        metric_col = "severity_score"

    high_risk_count = int((df["risk_label"] == 1).sum())
    total_count = int(len(df))
    avg_sev = _safe_float(df["severity_score"].mean(), 4)
    avg_metric = _safe_float(df[metric_col].mean(), 2)

    # State-level choropleth aggregation
    state_grp = (
        df.groupby(["state_abbr", "state_name", "state_fips"], as_index=False)
        .agg(
            total_records=("risk_label", "count"),
            high_risk_events=("risk_label", "sum"),
            avg_severity=("severity_score", "mean"),
            avg_metric=(metric_col, "mean"),
        )
    )
    map_states = [
        {
            "state_abbr": r["state_abbr"],
            "state_name": r["state_name"],
            "state_fips": r["state_fips"],
            "total_records": int(r["total_records"]),
            "high_risk_events": int(r["high_risk_events"]),
            "high_risk_rate": round(float(r["high_risk_events"]) / max(int(r["total_records"]), 1), 4),
            "avg_severity": _safe_float(r["avg_severity"], 4),
            "avg_metric": _safe_float(r["avg_metric"], 2),
        }
        for _, r in state_grp.iterrows()
    ]

    # Monthly trend (months 1..12 for selected year or across all years)
    month_grp = (
        df.groupby("month", as_index=False)
        .agg(
            total_records=("risk_label", "count"),
            high_risk_events=("risk_label", "sum"),
            avg_severity=("severity_score", "mean"),
            avg_metric=(metric_col, "mean"),
        )
        .sort_values("month")
    )
    monthly_trend = [
        {
            "month": int(r["month"]),
            "total_records": int(r["total_records"]),
            "high_risk_events": int(r["high_risk_events"]),
            "avg_severity": _safe_float(r["avg_severity"], 4),
            "avg_metric": _safe_float(r["avg_metric"], 2),
        }
        for _, r in month_grp.iterrows()
    ]

    # Yearly trend (using state filter only so user sees multi-year context!)
    df_state_only = _apply_filters(df_all, state=state)
    year_grp = (
        df_state_only.groupby("year", as_index=False)
        .agg(
            total_records=("risk_label", "count"),
            high_risk_events=("risk_label", "sum"),
            avg_severity=("severity_score", "mean"),
        )
        .sort_values("year")
    )
    yearly_trend = [
        {
            "year": int(r["year"]),
            "total_records": int(r["total_records"]),
            "high_risk_events": int(r["high_risk_events"]),
            "avg_severity": _safe_float(r["avg_severity"], 4),
        }
        for _, r in year_grp.iterrows()
    ]

    # Recent / notable events (prefer high-risk events sorted by most recent date)
    notable = df[df["risk_label"] == 1]
    sample_df = (notable if not notable.empty else df).sort_values("date", ascending=False).head(30)
    recent_events = []
    for _, r in sample_df.iterrows():
        recent_events.append({
            "date": str(r["date"].date()) if pd.notna(r["date"]) else "",
            "state_abbr": r["state_abbr"],
            "state_name": r["state_name"],
            "city_name": str(r.get("city_name") or ""),
            "event_type": str(r.get("event_type") or CATEGORIES[category]["name"]),
            "risk_label": int(r["risk_label"]),
            "severity_score": _safe_float(r["severity_score"], 3),
            "primary_metric": _safe_float(r[metric_col], 2),
            "damage_usd": float(r["total_damage_usd"]) if "total_damage_usd" in r and pd.notna(r["total_damage_usd"]) else None,
        })

    return {
        "category": category,
        "category_meta": CATEGORIES[category],
        "has_data": True,
        "data_source": "parquet",
        "empty_message": None,
        "kpis": {
            "total_records": total_count,
            "high_risk_events": high_risk_count,
            "high_risk_pct": round(high_risk_count * 100.0 / max(total_count, 1), 2),
            "avg_severity": avg_sev,
            "avg_primary_metric": avg_metric,
            "primary_metric_label": CATEGORIES[category]["primary_metric_label"],
            "states_covered": int(df["state_abbr"].nunique()),
        },
        "map_states": map_states,
        "monthly_trend": monthly_trend,
        "yearly_trend": yearly_trend,
        "recent_events": recent_events,
    }


def get_geography_summary(
    state: str,
    city: str | None = None,
    year: int | None = None,
    month: int | None = None,
) -> dict[str, Any]:
    """Compute cross-category environmental summary for a clicked State or City from real records."""
    st = normalize_state_name(state)
    if not st:
        return {"error": f"Unknown state: {state}"}

    category_breakdown: dict[str, dict[str, Any]] = {}
    total_events_all = 0
    total_high_risk_all = 0
    latest_observations: list[dict[str, Any]] = []
    city_counts: dict[str, int] = {}

    for slug in CATEGORY_SLUGS:
        df_all = load_category_frame(slug)
        if df_all.empty:
            summary = summary_for_category(slug)
            row = None
            if summary:
                row = next(
                    (r for r in summary.get("map_states") or []
                     if r.get("state_abbr") == st["abbr"]),
                    None,
                )
            if row:
                category_breakdown[slug] = {
                    "name": CATEGORIES[slug]["name"],
                    "color": CATEGORIES[slug]["color"],
                    "records": row.get("total_records", 0),
                    "high_risk_events": row.get("high_risk_events", 0),
                    "avg_severity": row.get("avg_severity", 0.0),
                    "avg_metric": row.get("avg_metric", 0.0),
                    "metric_label": CATEGORIES[slug]["primary_metric_label"],
                    "data_source": "precomputed_summary",
                }
                total_events_all += row.get("total_records", 0)
                total_high_risk_all += row.get("high_risk_events", 0)
            else:
                category_breakdown[slug] = {"name": CATEGORIES[slug]["name"], "records": 0, "high_risk_events": 0, "avg_severity": 0.0}
            continue

        sub = _apply_filters(df_all, year=year, month=month, state=st["abbr"])
        if city:
            city_mask = sub["city_name"].astype(str).str.lower() == city.strip().lower()
            if city_mask.any():
                sub = sub[city_mask]

        rec_count = int(len(sub))
        hr_count = int((sub["risk_label"] == 1).sum()) if not sub.empty else 0
        avg_sev = _safe_float(sub["severity_score"].mean(), 4) if not sub.empty else 0.0
        metric_col = PRIMARY_METRIC_COL.get(slug, "severity_score")
        avg_val = _safe_float(sub[metric_col].mean(), 2) if (not sub.empty and metric_col in sub.columns) else 0.0

        category_breakdown[slug] = {
            "name": CATEGORIES[slug]["name"],
            "color": CATEGORIES[slug]["color"],
            "records": rec_count,
            "high_risk_events": hr_count,
            "avg_severity": avg_sev,
            "avg_metric": avg_val,
            "metric_label": CATEGORIES[slug]["primary_metric_label"],
        }
        total_events_all += rec_count
        total_high_risk_all += hr_count

        if not sub.empty:
            # Track highest-risk cities/zones in this state
            hr_sub = sub[sub["risk_label"] == 1]
            for c_name, cnt in hr_sub["city_name"].value_counts().head(5).items():
                if c_name:
                    city_counts[str(c_name)] = city_counts.get(str(c_name), 0) + int(cnt)

            # Latest observation
            latest_row = sub.sort_values("date", ascending=False).iloc[0]
            latest_observations.append({
                "category": CATEGORIES[slug]["name"],
                "date": str(latest_row["date"].date()),
                "severity_score": _safe_float(latest_row["severity_score"], 3),
                "high_risk": bool(latest_row["risk_label"] == 1),
            })

    highest_risk_areas = [
        {"area": k, "high_risk_events": v}
        for k, v in sorted(city_counts.items(), key=lambda x: x[1], reverse=True)[:5]
    ]

    return {
        "state_abbr": st["abbr"],
        "state_name": st["name"],
        "state_fips": st["fips"],
        "city_name": city,
        "total_records": total_events_all,
        "total_high_risk_events": total_high_risk_all,
        "categories": category_breakdown,
        "highest_risk_areas": highest_risk_areas,
        "latest_observations": latest_observations,
    }
