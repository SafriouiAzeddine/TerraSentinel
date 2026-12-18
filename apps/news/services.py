"""Live environmental news, government announcements, and NWS weather alert integration."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote_plus

import feedparser
import requests
from django.conf import settings
from django.core.cache import cache

from apps.data_engineering.dataset_metadata.categories import CATEGORIES
from apps.data_engineering.dataset_metadata.us_states import normalize_state_name

NWS_ALERTS_URL = "https://api.weather.gov/alerts/active"
def _nws_headers() -> dict[str, str]:
    # NWS requires a User-Agent identifying the application.
    return {
        "User-Agent": getattr(
            settings, "NWS_USER_AGENT", "ClimaGuardUSA/1.0 (winter emergency services)"
        ),
        "Accept": "application/geo+json",
    }

OFFICIAL_FEEDS = [
    {"name": "NOAA Climate.gov", "url": "https://www.climate.gov/feeds/all.xml", "kind": "Government Announcement"},
    {"name": "USGS Water News", "url": "https://www.usgs.gov/news/all/feed", "kind": "Government Announcement"},
    {"name": "NASA Earth Observatory", "url": "https://earthobservatory.nasa.gov/feeds/earth-observatory.rss", "kind": "Government Announcement"},
]


def _fetch_nws_alerts(category: str, state_abbr: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
    """Fetch active official alerts from NOAA National Weather Service API."""
    params: dict[str, str] = {"status": "actual", "message_type": "alert"}
    if state_abbr:
        params["area"] = state_abbr.upper()

    try:
        resp = requests.get(NWS_ALERTS_URL, params=params, headers=_nws_headers(), timeout=12)
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except requests.RequestException:
        return []

    target_events = {e.lower() for e in CATEGORIES[category]["nws_events"]}
    keywords = [k.lower() for k in CATEGORIES[category]["news_keywords"]]
    alerts: list[dict[str, Any]] = []

    for feat in features:
        props = feat.get("properties", {})
        event_name = str(props.get("event") or "")
        headline = str(props.get("headline") or "")
        desc = str(props.get("description") or "")

        text_blob = f"{event_name} {headline}".lower()
        is_match = (event_name.lower() in target_events) or any(kw in text_blob for kw in keywords)
        if not is_match:
            continue

        alerts.append({
            "kind": "Official Weather Alert",
            "title": headline or f"{event_name} — {props.get('areaDesc', 'US')}",
            "description": (desc[:240] + "...") if len(desc) > 240 else desc,
            "source": props.get("senderName") or "National Weather Service (NOAA)",
            "published_at": props.get("sent") or props.get("effective") or "",
            "location": props.get("areaDesc") or (state_abbr or "United States"),
            "url": props.get("@id") or "https://www.weather.gov/",
            "image_url": None,
            "severity": props.get("severity") or "Moderate",
        })
        if len(alerts) >= limit:
            break

    return alerts


def _fetch_rss_articles(category: str, state_name: str | None = None, limit: int = 6) -> list[dict[str, Any]]:
    """Fetch real recent news articles via Google News RSS & official US agency RSS feeds."""
    cat_meta = CATEGORIES[category]
    kw_query = " OR ".join(f'"{kw}"' for kw in cat_meta["news_keywords"][:3])
    loc_query = f' "{state_name}"' if state_name else ' "United States"'
    query = quote_plus(f"({kw_query}){loc_query}")
    gnews_url = f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"

    articles: list[dict[str, Any]] = []
    try:
        feed = feedparser.parse(
            requests.get(gnews_url, timeout=8, headers={"User-Agent": "ClimaGuardUSA/1.0"}).content
        )
        for entry in feed.entries[:limit]:
            source_obj = entry.get("source")
            source_name = source_obj.get("title") if isinstance(source_obj, dict) else "News"
            summary = entry.get("summary", "")
            # Strip basic HTML tags if present in RSS summary
            import re

            clean_desc = re.sub(r"<[^>]+>", "", summary).strip()
            articles.append({
                "kind": "News Article",
                "title": entry.get("title", ""),
                "description": (clean_desc[:220] + "...") if len(clean_desc) > 220 else clean_desc,
                "source": source_name or "Google News",
                "published_at": entry.get("published", ""),
                "location": state_name or "United States",
                "url": entry.get("link", ""),
                "image_url": None,
            })
    except Exception:
        pass

    # Also check official agency RSS feeds for matching category keywords
    keywords = [k.lower() for k in cat_meta["news_keywords"]]
    for feed_cfg in OFFICIAL_FEEDS:
        if len(articles) >= limit + 3:
            break
        try:
            parsed = feedparser.parse(
                requests.get(feed_cfg["url"], timeout=8, headers={"User-Agent": "ClimaGuardUSA/1.0"}).content
            )
            for entry in parsed.entries[:10]:
                blob = f"{entry.get('title', '')} {entry.get('summary', '')}".lower()
                if any(kw in blob for kw in keywords):
                    import re

                    clean_desc = re.sub(r"<[^>]+>", "", entry.get("summary", "")).strip()
                    articles.append({
                        "kind": feed_cfg["kind"],
                        "title": entry.get("title", ""),
                        "description": (clean_desc[:220] + "...") if len(clean_desc) > 220 else clean_desc,
                        "source": feed_cfg["name"],
                        "published_at": entry.get("published", ""),
                        "location": "United States",
                        "url": entry.get("link", ""),
                        "image_url": None,
                    })
                    break
        except Exception:
            continue

    return articles


def get_environmental_news(category: str, state: str | None = None) -> dict[str, Any]:
    """Return cached category- and state-filtered live alerts, announcements, and news."""
    if category not in CATEGORIES:
        raise ValueError(f"Unknown category: {category}")

    st = normalize_state_name(state) if state else None
    state_abbr = st["abbr"] if st else None
    state_name = st["name"] if st else None

    cache_key = f"env_news_{category}_{state_abbr or 'US'}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    alerts = _fetch_nws_alerts(category, state_abbr=state_abbr, limit=4)
    articles = _fetch_rss_articles(category, state_name=state_name, limit=6)
    combined = alerts + articles

    result = {
        "category": category,
        "category_name": CATEGORIES[category]["name"],
        "state_filter": state_name or "All States",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total_items": len(combined),
        "items": combined,
    }
    cache.set(cache_key, result, timeout=900)
    return result


# ---------------------------------------------------------------------------
# Live NWS winter alerts (Hackstead Winterfest).
#
# One cached call to the National Weather Service active-alerts API, filtered
# to winter events only. The dashboard banner, the map state outlines and
# My Storm Plan all read this. Any failure returns an explicit "unavailable"
# payload instead of raising, so the UI can say so honestly.
# ---------------------------------------------------------------------------

WINTER_ALERT_EVENTS = {
    "Winter Storm Warning",
    "Winter Storm Watch",
    "Blizzard Warning",
    "Ice Storm Warning",
    "Wind Chill Warning",
    "Wind Chill Advisory",
    # NWS renamed the wind-chill products in 2024-25; accept both names.
    "Extreme Cold Warning",
    "Cold Weather Advisory",
    "Winter Weather Advisory",
    "Lake Effect Snow Warning",
}

# Warnings are red on the banner/map, watches and advisories amber.
_RED_EVENTS = {
    "Winter Storm Warning",
    "Blizzard Warning",
    "Ice Storm Warning",
    "Wind Chill Warning",
    "Extreme Cold Warning",
    "Lake Effect Snow Warning",
}

WINTER_ALERTS_CACHE_TTL = 300  # 5 minutes: fresh enough, polite to NWS


def _alert_states(props: dict[str, Any]) -> list[str]:
    """State abbreviations from NWS UGC zone codes, e.g. "MNZ060" -> "MN"."""
    states = []
    for code in (props.get("geocode") or {}).get("UGC") or []:
        abbr = str(code)[:2].upper()
        if len(abbr) == 2 and abbr.isalpha() and abbr not in states:
            states.append(abbr)
    return states


def get_winter_alerts(state: str | None = None) -> dict[str, Any]:
    """Active NWS winter alerts, optionally filtered to one state."""
    st = normalize_state_name(state) if state else None
    state_abbr = st["abbr"] if st else None

    cache_key = "nws_winter_alerts_all"
    payload = cache.get(cache_key)
    if payload is None:
        payload = _fetch_winter_alerts()
        # Cache failures briefly too, so a NWS outage does not hammer the API.
        cache.set(cache_key, payload, timeout=WINTER_ALERTS_CACHE_TTL)

    if not state_abbr:
        return payload
    alerts = [a for a in payload["alerts"] if state_abbr in a["states"]]
    return {
        **payload,
        "state_filter": state_abbr,
        "count": len(alerts),
        "alerts": alerts,
        "by_state": {k: v for k, v in payload["by_state"].items() if k == state_abbr},
    }


def _fetch_winter_alerts() -> dict[str, Any]:
    fetched_at = datetime.now(timezone.utc).isoformat()
    base = {
        "source": "NOAA National Weather Service (api.weather.gov)",
        "fetched_at": fetched_at,
        "state_filter": None,
    }
    try:
        resp = requests.get(
            NWS_ALERTS_URL,
            params={"status": "actual", "message_type": "alert"},
            headers=_nws_headers(),
            timeout=12,
        )
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except (requests.RequestException, ValueError):
        return {
            **base,
            "available": False,
            "count": 0,
            "alerts": [],
            "by_state": {},
            "message": "Live NWS winter alerts are unavailable right now. "
                       "Check weather.gov for official warnings.",
        }

    alerts: list[dict[str, Any]] = []
    by_state: dict[str, dict[str, Any]] = {}
    for feat in features:
        props = feat.get("properties", {}) or {}
        event = str(props.get("event") or "")
        if event not in WINTER_ALERT_EVENTS:
            continue
        level = "red" if event in _RED_EVENTS else "amber"
        states = _alert_states(props)
        alerts.append({
            "event": event,
            "level": level,
            "headline": props.get("headline") or event,
            "area": props.get("areaDesc") or "",
            "states": states,
            "severity": props.get("severity") or "",
            "urgency": props.get("urgency") or "",
            "effective": props.get("effective") or props.get("onset") or "",
            "expires": props.get("expires") or props.get("ends") or "",
            "instruction": (props.get("instruction") or "")[:400],
            "url": props.get("@id") or "https://www.weather.gov/",
        })
        for abbr in states:
            entry = by_state.setdefault(abbr, {"level": "amber", "count": 0, "events": []})
            entry["count"] += 1
            if event not in entry["events"]:
                entry["events"].append(event)
            if level == "red":
                entry["level"] = "red"

    # Red alerts first, then by expiry.
    alerts.sort(key=lambda a: (a["level"] != "red", a["expires"]))
    return {
        **base,
        "available": True,
        "count": len(alerts),
        "alerts": alerts,
        "by_state": by_state,
        "message": None if alerts else "No active winter alerts from the National Weather Service.",
    }
