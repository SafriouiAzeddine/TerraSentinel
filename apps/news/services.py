"""Live environmental news, government announcements, and NWS weather alert integration."""

from __future__ import annotations

import hashlib
import html
import ipaddress
import re
import socket
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urljoin, urlparse

import feedparser
import requests
from django.conf import settings
from django.core.cache import cache

from apps.data_engineering.dataset_metadata.categories import CATEGORIES
from apps.data_engineering.dataset_metadata.us_states import normalize_state_name

NWS_ALERTS_URL = "https://api.weather.gov/alerts/active"
NEWS_CACHE_TTL_SECONDS = 300
OG_IMAGE_CACHE_TTL_SECONDS = 86400
MAX_NEWS_ITEMS = 24
MIN_NEWS_ITEMS = 6
MAX_NEWS_AGE_DAYS = 180
OG_FETCH_TIMEOUT_SECONDS = 5
OG_FETCH_MAX_BYTES = 262_144
NEWS_USER_AGENT = "ClimaGuardUSA/1.0 (+https://github.com/climaguard; winter emergency services)"

# Verified direct US weather/news RSS feeds (no aggregator redirect links).
PUBLISHER_FEEDS: list[dict[str, Any]] = [
    {
        "name": "NBC News Weather",
        "feed_url": "https://feeds.nbcnews.com/nbcnews/public/weather",
        "homepage": "https://www.nbcnews.com",
        "is_us_weather_section": True,
    },
    {
        "name": "CBS News Weather",
        "feed_url": "https://www.cbsnews.com/latest/rss/weather",
        "homepage": "https://www.cbsnews.com",
        "is_us_weather_section": True,
    },
    {
        "name": "ABC News",
        "feed_url": "https://abcnews.go.com/abcnews/usheadlines",
        "homepage": "https://abcnews.go.com",
        "is_us_weather_section": False,
    },
    {
        "name": "CBS News",
        "feed_url": "https://www.cbsnews.com/latest/rss/us",
        "homepage": "https://www.cbsnews.com",
        "is_us_weather_section": False,
    },
    {
        "name": "NBC News",
        "feed_url": "https://feeds.nbcnews.com/nbcnews/public/news",
        "homepage": "https://www.nbcnews.com",
        "is_us_weather_section": False,
    },
    {
        "name": "NPR",
        "feed_url": "https://feeds.npr.org/1001/rss.xml",
        "homepage": "https://www.npr.org",
        "is_us_weather_section": False,
    },
    {
        "name": "PBS NewsHour",
        "feed_url": "https://www.pbs.org/newshour/feeds/rss/nation",
        "homepage": "https://www.pbs.org",
        "is_us_weather_section": False,
    },
    {
        "name": "FOX News",
        "feed_url": "https://moxie.foxnews.com/google-publisher/us.xml",
        "homepage": "https://www.foxnews.com",
        "is_us_weather_section": False,
    },
]

WEATHER_KEYWORDS: tuple[str, ...] = (
    "winter storm", "blizzard", "ice storm", "snowstorm", "heavy snow", "snowfall",
    "snow", "storm", "nor'easter", "lake-effect", "extreme cold", "cold wave",
    "wind chill", "polar vortex", "arctic blast", "subzero", "freezing",
    "tornado", "hurricane", "tropical storm", "cyclone", "flood", "flooding",
    "flash flood", "storm surge", "heavy rain", "drought", "heat wave",
    "extreme heat", "severe weather", "severe storm", "wildfire", "brush fire",
    "smoke", "air quality", "dust storm", "power outage", "landslide", "mudslide",
    "earthquake", "tsunami", "avalanche", "sinkhole", "coastal erosion",
    "oil spill", "chemical spill", "water contamination", "environmental",
    "catastrophe", "catastrophic", "disaster", "natural disaster", "emergency",
    "evacuation", "evacuate", "storm damage", "devastating", "destroyed", "hail",
)

EXCLUDED_TOPIC_TERMS: tuple[str, ...] = (
    "opinion:", "editorial:", "commentary:", "podcast:",
    "congress", "senate", "election", "ballot", "campaign", "poll ",
    "white house", "tariff", "supreme court", "climate policy", "carbon tax",
)

US_STATE_NAMES: tuple[str, ...] = (
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado",
    "connecticut", "delaware", "florida", "georgia", "hawaii", "idaho",
    "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana",
    "maine", "maryland", "massachusetts", "michigan", "minnesota",
    "mississippi", "missouri", "montana", "nebraska", "nevada",
    "new hampshire", "new jersey", "new mexico", "new york",
    "north carolina", "north dakota", "ohio", "oklahoma", "oregon",
    "pennsylvania", "rhode island", "south carolina", "south dakota",
    "tennessee", "texas", "utah", "vermont", "virginia", "washington",
    "west virginia", "wisconsin", "wyoming",
)

# Unambiguous uppercase state abbreviations (excluding common English words like IN, OR, ME, HI, OH, OK, LA, AL, ID).
US_STATE_ABBRS: tuple[str, ...] = (
    "AK", "AR", "AZ", "CA", "CO", "CT", "DC", "DE", "FL", "GA",
    "IA", "IL", "KS", "KY", "MA", "MD", "MI", "MN", "MO", "MS",
    "MT", "NC", "ND", "NE", "NH", "NJ", "NM", "NV", "NY", "PA",
    "RI", "SC", "SD", "TN", "TX", "UT", "VA", "VT", "WA", "WI", "WV", "WY",
)

US_REGIONS_AND_CITIES: tuple[str, ...] = (
    "u.s.", "u.s ", "united states", "national weather service", "nws", "noaa",
    "midwest", "northeast", "new england", "great lakes", "plains",
    "pacific northwest", "southwest", "southeast", "appalachian", "rockies",
    "east coast", "west coast", "gulf coast", "southern california", "bay area",
    "new york city", "nyc", "chicago", "los angeles", "houston", "dallas",
    "miami", "seattle", "denver", "boston", "buffalo", "minneapolis",
    "detroit", "cleveland", "atlanta", "phoenix", "philadelphia",
)

FOREIGN_LOCATION_TERMS: tuple[str, ...] = (
    "uk", "u.k.", "united kingdom", "britain", "british", "england", "scotland",
    "wales", "london", "europe", "european", "france", "french", "germany",
    "spain", "italy", "india", "indian", "australia", "australian", "sydney",
    "melbourne", "canada", "canadian", "toronto", "vancouver", "ontario",
    "quebec", "china", "chinese", "japan", "japanese", "korea", "brazil",
    "mexico", "russia", "ukraine", "middle east", "africa", "kenya",
    "philippines", "indonesia", "new zealand", "ireland", "nordic",
)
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
            "url": f"https://alerts.weather.gov/{state_abbr.lower()}" if state_abbr else "https://www.weather.gov/",
            "image_url": None,
            "severity": props.get("severity") or "Moderate",
        })
        if len(alerts) >= limit:
            break

    return alerts


# ---------------------------------------------------------------------------
# SSRF guard, image extraction, filtering, and deduplication
# ---------------------------------------------------------------------------

def is_safe_public_url(url: str) -> bool:
    """Allow only public http(s) URLs; block localhost, private, and link-local IPs."""
    if not url or not isinstance(url, str):
        return False
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "localhost.localdomain"):
        return False

    # Check literal IP first.
    try:
        ip = ipaddress.ip_address(host)
        return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified)
    except ValueError:
        pass

    # Resolve hostname and verify all returned addresses are public.
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return False
    if not infos:
        return False
    for info in infos:
        addr = info[4][0]
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            return False
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            return False
    return True


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _extract_image_from_entry(entry: dict[str, Any], base_url: str = "") -> str | None:
    """Extract image URL from a feedparser entry in priority order."""
    # 1. media_content / media_thumbnail
    for key in ("media_content", "media_thumbnail"):
        items = entry.get(key) or []
        if isinstance(items, dict):
            items = [items]
        for item in items:
            url = (item or {}).get("url")
            if url and str(url).startswith(("http://", "https://")):
                return str(url)

    # 2. image enclosure
    for enc in entry.get("enclosures") or []:
        etype = str((enc or {}).get("type") or "").lower()
        href = (enc or {}).get("href") or (enc or {}).get("url")
        if href and (etype.startswith("image/") or re.search(r"\.(jpe?g|png|webp|gif)(\?|$)", str(href), re.I)):
            return str(href)
    for link in entry.get("links") or []:
        if (link or {}).get("rel") == "enclosure":
            ltype = str((link or {}).get("type") or "").lower()
            href = (link or {}).get("href")
            if href and (ltype.startswith("image/") or re.search(r"\.(jpe?g|png|webp|gif)(\?|$)", str(href), re.I)):
                return str(href)

    # 3. <img> inside entry content or summary
    html_blobs: list[str] = []
    for c in entry.get("content") or []:
        if isinstance(c, dict) and c.get("value"):
            html_blobs.append(str(c["value"]))
    if entry.get("summary"):
        html_blobs.append(str(entry["summary"]))
    for blob in html_blobs:
        match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', blob, re.I)
        if match:
            cand = urljoin(base_url, html.unescape(match.group(1)))
            if cand.startswith(("http://", "https://")):
                return cand
    return None


def extract_og_image_from_html(html_text: str, page_url: str = "") -> str | None:
    """Extract og:image or twitter:image meta tag content from HTML."""
    patterns = [
        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
        r'<meta[^>]+name=["\']twitter:image(?::src)?["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']twitter:image(?::src)?["\']',
    ]
    for pat in patterns:
        m = re.search(pat, html_text or "", re.I)
        if m:
            cand = urljoin(page_url, html.unescape(m.group(1).strip()))
            if cand.startswith(("http://", "https://")):
                return cand
    return None


def is_html_article_url(url: str) -> bool:
    """Validate that a link is a public http(s) HTML page, never api.weather.gov or JSON/XML."""
    if not is_safe_public_url(url):
        return False
    host = (urlparse(url).hostname or "").lower()
    if host == "api.weather.gov" or host.endswith(".api.weather.gov"):
        return False

    url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    cache_key = f"news_html_ok_{url_hash}"
    cached = cache.get(cache_key)
    if cached is not None:
        return bool(cached)

    ok = False
    try:
        resp = requests.head(
            url,
            headers={"User-Agent": NEWS_USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
            timeout=OG_FETCH_TIMEOUT_SECONDS,
            allow_redirects=True,
        )
        if resp.status_code == 405 or resp.status_code >= 400:
            resp.close()
            resp = requests.get(
                url,
                headers={"User-Agent": NEWS_USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
                timeout=OG_FETCH_TIMEOUT_SECONDS,
                allow_redirects=True,
                stream=True,
            )
        final_host = (urlparse(resp.url).hostname or "").lower()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        resp.close()
        if (
            resp.status_code == 200
            and is_safe_public_url(resp.url)
            and final_host != "api.weather.gov"
            and "text/html" in ctype
            and "json" not in ctype
            and "xml" not in ctype
        ):
            ok = True
    except requests.RequestException:
        ok = False

    cache.set(cache_key, ok, timeout=OG_IMAGE_CACHE_TTL_SECONDS)
    return ok


def fetch_article_og_image(article_url: str) -> str | None:
    """Safely fetch an article page (with SSRF protection) and extract og:image."""
    if not is_safe_public_url(article_url):
        return None
    url_hash = hashlib.sha256(article_url.encode("utf-8")).hexdigest()[:24]
    cache_key = f"news_og_img_{url_hash}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached or None

    found: str | None = None
    current_url = article_url
    try:
        for _ in range(3):
            if not is_safe_public_url(current_url):
                break
            resp = requests.get(
                current_url,
                headers={"User-Agent": NEWS_USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
                timeout=OG_FETCH_TIMEOUT_SECONDS,
                allow_redirects=False,
                stream=True,
            )
            if 300 <= resp.status_code < 400 and resp.headers.get("Location"):
                next_url = urljoin(current_url, resp.headers["Location"])
                resp.close()
                current_url = next_url
                continue
            if resp.status_code != 200:
                resp.close()
                break
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "html" not in ctype and ctype:
                resp.close()
                break
            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_content(chunk_size=16384):
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
                if total >= OG_FETCH_MAX_BYTES:
                    break
            resp.close()
            raw_html = b"".join(chunks).decode("utf-8", errors="replace")
            found = extract_og_image_from_html(raw_html, current_url)
            break
    except requests.RequestException:
        found = None

    cache.set(cache_key, found or "", timeout=OG_IMAGE_CACHE_TTL_SECONDS)
    return found


def _parse_pub_timestamp(entry: dict[str, Any]) -> float:
    for key in ("published_parsed", "updated_parsed"):
        val = entry.get(key)
        if val:
            try:
                return datetime(*val[:6], tzinfo=timezone.utc).timestamp()
            except (TypeError, ValueError):
                pass
    for key in ("published", "updated"):
        raw = entry.get(key)
        if raw:
            try:
                dt = parsedate_to_datetime(str(raw))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt.timestamp()
            except (TypeError, ValueError):
                pass
    return 0.0


def _title_fingerprint(title: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", (title or "").lower())
    return " ".join(tokens[:10])


def _contains_term(text_lower: str, term: str) -> bool:
    """Match whole word/phrase so short terms like 'ice' or 'uk' do not false-match."""
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", text_lower))


def is_weather_topic(title: str, description: str = "") -> bool:
    """Layer 1: must match weather keywords and not be politics/opinion."""
    blob = f"{title or ''} {description or ''}".lower()
    if any(term in blob for term in EXCLUDED_TOPIC_TERMS):
        return False
    return any(_contains_term(blob, kw) for kw in WEATHER_KEYWORDS)


def is_us_relevant(title: str, description: str = "", is_us_weather_section: bool = False) -> bool:
    """Layer 2: must be US-relevant and reject foreign-only stories."""
    raw = f"{title or ''} {description or ''}"
    lower = raw.lower()

    has_us_state = any(_contains_term(lower, st) for st in US_STATE_NAMES)
    has_us_abbr = any(re.search(rf"(?<![A-Za-z]){abbr}(?![A-Za-z])", raw) for abbr in US_STATE_ABBRS)
    has_us_region = any(term in lower for term in US_REGIONS_AND_CITIES)
    has_us_signal = has_us_state or has_us_abbr or has_us_region

    has_foreign = any(_contains_term(lower, term) for term in FOREIGN_LOCATION_TERMS)
    if has_foreign and not has_us_signal:
        return False

    return has_us_signal or bool(is_us_weather_section)


def filter_and_dedupe_articles(
    raw_entries: list[dict[str, Any]],
    category: str,
    limit: int = MAX_NEWS_ITEMS,
    max_age_days: int | None = MAX_NEWS_AGE_DAYS,
    now_ts: float | None = None,
    min_items: int = MIN_NEWS_ITEMS,
) -> list[dict[str, Any]]:
    """Prefer US environmental events from the past 6 months; fall back to older ones if fewer than min_items."""
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    recent_matches: list[dict[str, Any]] = []
    older_matches: list[dict[str, Any]] = []
    cutoff_ts: float | None = None
    if max_age_days is not None:
        ref = now_ts if now_ts is not None else datetime.now(timezone.utc).timestamp()
        cutoff_ts = ref - (max_age_days * 86400)

    for item in raw_entries:
        url = (item.get("url") or "").split("#")[0].strip()
        title = (item.get("title") or "").strip()
        desc = (item.get("description") or "").strip()
        if not url or not title:
            continue
        if "api.weather.gov" in url.lower():
            continue
        fp = _title_fingerprint(title)
        if url in seen_urls or (fp and fp in seen_titles):
            continue
        if not is_weather_topic(title, desc):
            continue
        if not is_us_relevant(title, desc, is_us_weather_section=bool(item.get("_us_weather_section"))):
            continue
        seen_urls.add(url)
        if fp:
            seen_titles.add(fp)
        item["scope_label"] = "US Environmental Events"
        ts = float(item.get("_ts") or 0.0)
        if cutoff_ts is None or (ts > 0.0 and ts >= cutoff_ts):
            recent_matches.append(item)
        else:
            older_matches.append(item)

    recent_matches.sort(key=lambda x: x.get("_ts", 0.0), reverse=True)
    older_matches.sort(key=lambda x: x.get("_ts", 0.0), reverse=True)
    if len(recent_matches) >= min_items:
        return recent_matches[:limit]
    return (recent_matches + older_matches)[:limit]


def _fetch_rss_articles(category: str, state_name: str | None = None, limit: int = MAX_NEWS_ITEMS) -> list[dict[str, Any]]:
    """Fetch real articles from direct US weather/news RSS feeds and resolve source images."""
    raw_entries: list[dict[str, Any]] = []
    for cfg in PUBLISHER_FEEDS:
        try:
            resp = requests.get(
                cfg["feed_url"],
                timeout=8,
                headers={"User-Agent": NEWS_USER_AGENT},
            )
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
        except requests.RequestException:
            continue

        for entry in (parsed.entries or [])[:25]:
            link = str(entry.get("link") or "").strip()
            title = _strip_html(str(entry.get("title") or ""))
            desc = _strip_html(str(entry.get("summary") or entry.get("description") or ""))
            if len(desc) > 200:
                desc = desc[:197].rstrip() + "..."
            ts = _parse_pub_timestamp(entry)
            pub_str = (
                datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                if ts > 0
                else str(entry.get("published") or "")[:24]
            )
            img = _extract_image_from_entry(entry, base_url=cfg["homepage"])
            domain = urlparse(cfg["homepage"]).netloc
            raw_entries.append({
                "kind": "News Article",
                "title": title,
                "description": desc,
                "source": cfg["name"],
                "publisher_homepage": cfg["homepage"],
                "favicon_url": f"https://www.google.com/s2/favicons?domain={domain}&sz=32" if domain else None,
                "published_at": pub_str,
                "location": state_name or "United States",
                "url": link,
                "image_url": img,
                "_ts": ts,
                "_us_weather_section": bool(cfg.get("is_us_weather_section")),
            })

    filtered = filter_and_dedupe_articles(raw_entries, category=category, limit=limit)

    # Validate HTML links and resolve missing og:image URLs in parallel.
    if filtered:
        with ThreadPoolExecutor(max_workers=6) as pool:
            html_futures = {pool.submit(is_html_article_url, item["url"]): item for item in filtered}
            valid_items = []
            for fut, item in html_futures.items():
                try:
                    if fut.result(timeout=6):
                        valid_items.append(item)
                except Exception:
                    continue
            filtered = valid_items

            need_og = [item for item in filtered if not item.get("image_url") and item.get("url")]
            if need_og:
                og_futures = {pool.submit(fetch_article_og_image, item["url"]): item for item in need_og}
                for fut, item in og_futures.items():
                    try:
                        item["image_url"] = fut.result(timeout=6)
                    except Exception:
                        item["image_url"] = None

    # Drop any item without a real image from its own publisher.
    final = [item for item in filtered if item.get("image_url")]

    for item in final:
        item.pop("_ts", None)
        item.pop("_us_weather_section", None)
        item["is_placeholder"] = False
    return final


def get_environmental_news(category: str, state: str | None = None) -> dict[str, Any]:
    """Return cached category- and state-filtered live NWS alerts and publisher news."""
    if category not in CATEGORIES:
        raise ValueError(f"Unknown category: {category}")

    st = normalize_state_name(state) if state else None
    state_abbr = st["abbr"] if st else None
    state_name = st["name"] if st else None

    cache_key = f"env_news_{category}_{state_abbr or 'US'}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    alerts = _fetch_nws_alerts(category, state_abbr=state_abbr, limit=6)
    articles = _fetch_rss_articles(category, state_name=state_name, limit=MAX_NEWS_ITEMS)
    combined = alerts + articles

    result = {
        "category": category,
        "category_name": CATEGORIES[category]["name"],
        "state_filter": state_name or "All States",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "total_items": len(combined),
        "alerts": alerts,
        "articles": articles,
        "items": combined,
    }
    cache.set(cache_key, result, timeout=NEWS_CACHE_TTL_SECONDS)
    return result


# ---------------------------------------------------------------------------
# Live NWS winter alerts (Hackstead Winterfest).
#
# One cached call to the National Weather Service active-alerts API, filtered
# to winter events only. The dashboard banner, map state outlines, and the
# winter plan read this. Any failure returns an explicit "unavailable"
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


HAZARD_ALERT_CATEGORIES = {
    "winter": ("snowfall",),
    "storm": ("storms",),
    "flood": ("floods", "precipitation"),
    "heat": ("heatwaves",),
    "drought": ("drought",),
}


def get_hazard_alerts(hazard: str, state: str | None = None) -> dict[str, Any]:
    """Fetch active NWS alerts using the event mapping for a plan hazard."""
    category_slugs = HAZARD_ALERT_CATEGORIES.get(hazard)
    if category_slugs is None:
        raise ValueError(f"No NWS alert mapping for hazard: {hazard}")

    st = normalize_state_name(state) if state else None
    state_abbr = st["abbr"] if st else None
    cache_key = f"nws_hazard_alerts_{hazard}"
    payload = cache.get(cache_key)
    if payload is None:
        events = {
            event
            for category_slug in category_slugs
            for event in CATEGORIES[category_slug]["nws_events"]
        }
        payload = _fetch_hazard_alerts(events)
        cache.set(cache_key, payload, timeout=WINTER_ALERTS_CACHE_TTL)

    if not state_abbr:
        return payload
    alerts = [alert for alert in payload["alerts"] if state_abbr in alert["states"]]
    return {
        **payload,
        "state_filter": state_abbr,
        "count": len(alerts),
        "alerts": alerts,
        "by_state": {
            key: value for key, value in payload["by_state"].items()
            if key == state_abbr
        },
    }


def _fetch_hazard_alerts(events: set[str]) -> dict[str, Any]:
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
            "message": "Live NWS alerts are unavailable. Check weather.gov for official warnings.",
        }

    alerts = []
    by_state: dict[str, dict[str, Any]] = {}
    for feature in features:
        props = feature.get("properties") or {}
        event = str(props.get("event") or "")
        if event not in events:
            continue
        states = _alert_states(props)
        level = "red" if "warning" in event.lower() else "amber"
        feature_url = feature.get("id") or props.get("@id") or ""
        if not str(feature_url).startswith(("https://", "http://")):
            feature_url = "https://alerts.weather.gov/"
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
            "url": feature_url,
        })
        for abbr in states:
            entry = by_state.setdefault(
                abbr, {"level": "amber", "count": 0, "events": []}
            )
            entry["count"] += 1
            if event not in entry["events"]:
                entry["events"].append(event)
            if level == "red":
                entry["level"] = "red"

    alerts.sort(key=lambda alert: (alert["level"] != "red", alert["expires"]))
    return {
        **base,
        "available": True,
        "count": len(alerts),
        "alerts": alerts,
        "by_state": by_state,
        "message": None if alerts else "No matching active NWS alerts.",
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
            "url": f"https://alerts.weather.gov/{states[0].lower()}" if states else "https://www.weather.gov/",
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
