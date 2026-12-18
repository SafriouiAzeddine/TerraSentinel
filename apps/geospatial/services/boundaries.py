"""Geospatial boundary management for US States, Counties, and Municipal Places."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests
from django.conf import settings
from django.core.cache import cache

from apps.data_engineering.dataset_metadata.us_states import STATE_BY_ABBR, STATE_BY_FIPS, normalize_state_name

# Official US Census-derived simplified GeoJSON sources
STATES_GEOJSON_URL = "https://raw.githubusercontent.com/PublicaMundi/MappingAPI/master/data/geojson/us-states.json"
COUNTIES_GEOJSON_URL = "https://raw.githubusercontent.com/plotly/datasets/master/geojson-counties-fips.json"
TIGERWEB_PLACES_URL = (
    "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Places_CouSub_ConCity_SubMCD/MapServer/4/query"
)


def get_geojson_dir() -> Path:
    path = settings.BASE_DIR / "data" / "geojson"
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass  # read-only filesystem (some hosts): downloads just won't cache
    return path


def _empty_geojson(message: str) -> dict[str, Any]:
    return {"type": "FeatureCollection", "features": [], "error": message}


def ensure_states_geojson() -> dict[str, Any]:
    """Load or download US State boundary polygons."""
    cached = cache.get("geojson_us_states")
    if cached is not None:
        return cached

    path = get_geojson_dir() / "us_states.geojson"
    if not path.exists():
        try:
            resp = requests.get(STATES_GEOJSON_URL, timeout=45)
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError):
            return _empty_geojson("State boundaries are temporarily unavailable.")
        # Enrich each feature with canonical state_abbr & state_fips
        for feat in data.get("features", []):
            props = feat.setdefault("properties", {})
            st = normalize_state_name(props.get("name"))
            if st:
                props["state_abbr"] = st["abbr"]
                props["state_fips"] = st["fips"]
                props["state_name"] = st["name"]
        try:
            path.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass
    else:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return _empty_geojson("State boundaries are temporarily unavailable.")

    cache.set("geojson_us_states", data, timeout=86400)
    return data


def ensure_counties_geojson() -> dict[str, Any]:
    """Load or download US County boundary polygons (3,200+ counties)."""
    path = get_geojson_dir() / "us_counties.geojson"
    if not path.exists():
        try:
            resp = requests.get(COUNTIES_GEOJSON_URL, timeout=60)
            resp.raise_for_status()
            data = resp.json()
        except (requests.RequestException, ValueError):
            return _empty_geojson("County boundaries are temporarily unavailable.")
        for feat in data.get("features", []):
            props = feat.setdefault("properties", {})
            fips = str(feat.get("id") or props.get("GEO_ID", "")).zfill(5)
            props["county_fips"] = fips
            props["state_fips"] = fips[:2]
            st = STATE_BY_FIPS.get(fips[:2])
            if st:
                props["state_abbr"] = st["abbr"]
                props["state_name"] = st["name"]
        try:
            path.write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            pass
    else:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return _empty_geojson("County boundaries are temporarily unavailable.")
    return data


def get_counties_for_state(state_identifier: str) -> dict[str, Any]:
    """Return county GeoJSON polygons filtered to a single state (lazy-loaded & cached)."""
    st = normalize_state_name(state_identifier)
    if not st:
        return {"type": "FeatureCollection", "features": []}

    cache_key = f"geojson_counties_{st['fips']}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    state_file = get_geojson_dir() / f"counties_{st['abbr']}.geojson"
    if state_file.exists():
        try:
            subset = json.loads(state_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            subset = _empty_geojson("County boundaries are temporarily unavailable.")
    else:
        all_counties = ensure_counties_geojson()
        features = [
            f for f in all_counties.get("features", [])
            if f.get("properties", {}).get("state_fips") == st["fips"]
        ]
        subset = {"type": "FeatureCollection", "features": features}
        try:
            state_file.write_text(json.dumps(subset), encoding="utf-8")
        except OSError:
            pass

    cache.set(cache_key, subset, timeout=86400)
    return subset


def get_cities_for_bbox(
    west: float,
    south: float,
    east: float,
    north: float,
    state_identifier: str | None = None,
) -> dict[str, Any]:
    """
    Fetch real US Census TIGERweb Incorporated Places (city/municipal polygon boundaries)
    for the visible map bounding box (Zoom 10+). Never invents polygons.
    """
    bbox_key = f"{round(west, 2)}_{round(south, 2)}_{round(east, 2)}_{round(north, 2)}_{state_identifier or 'ANY'}"
    cache_key = f"geojson_cities_{bbox_key}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    where_clause = "1=1"
    if state_identifier:
        st = normalize_state_name(state_identifier)
        if st:
            where_clause = f"STATE='{st['fips']}'"

    params = {
        "where": where_clause,
        "geometry": f"{west},{south},{east},{north}",
        "geometryType": "esriGeometryEnvelope",
        "inSR": "4326",
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": "NAME,BASENAME,STATE,PLACE,GEOID,CENTLAT,CENTLON",
        "returnGeometry": "true",
        "maxAllowableOffset": "0.001",
        "outSR": "4326",
        "f": "geojson",
        "resultRecordCount": 150,
    }
    try:
        resp = requests.get(TIGERWEB_PLACES_URL, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        features = data.get("features", [])
        for feat in features:
            props = feat.setdefault("properties", {})
            st = STATE_BY_FIPS.get(str(props.get("STATE", "")).zfill(2))
            if st:
                props["state_abbr"] = st["abbr"]
                props["state_name"] = st["name"]
            props["city_name"] = props.get("BASENAME") or props.get("NAME") or "Municipality"
        result = {
            "type": "FeatureCollection",
            "features": features,
            "has_municipal_boundaries": len(features) > 0,
            "source": "US Census Bureau TIGERweb Incorporated Places",
        }
    except requests.RequestException as exc:
        result = {
            "type": "FeatureCollection",
            "features": [],
            "has_municipal_boundaries": False,
            "source": "US Census Bureau TIGERweb Incorporated Places",
            "error": f"City boundary service temporarily unavailable: {exc}",
        }

    cache.set(cache_key, result, timeout=3600)
    return result
