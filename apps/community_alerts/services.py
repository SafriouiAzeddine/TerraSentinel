"""Services for Community Alerts: validation, rate limiting, and geocoding."""

from __future__ import annotations

import hashlib
from pathlib import PurePosixPath
from typing import Any

import requests
from django.conf import settings
from django.core.cache import cache

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_VIDEO_EXTS = {".mp4", ".webm", ".mov"}
MAX_ATTACHMENTS_PER_REPORT = 4

REPORT_RATE_LIMIT_COUNT = 5
REPORT_RATE_LIMIT_WINDOW_SECONDS = 300  # 5 reports per 5 minutes per client

NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
GEOCODE_USER_AGENT = "TerraSentinel/1.0 (community hazard alerts)"


def client_fingerprint(request) -> str:
    """Return a privacy-preserving SHA-256 fingerprint for rate limiting & duplicate vote prevention."""
    if getattr(request, "user", None) and request.user.is_authenticated:
        raw = f"user:{request.user.pk}"
    else:
        if not request.session.session_key:
            try:
                request.session.save()
            except Exception:
                pass
        sid = request.session.session_key or ""
        xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
        ip = xff.split(",")[0].strip() if xff else request.META.get("REMOTE_ADDR", "")
        raw = f"anon:{sid}:{ip}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def check_report_rate_limit(fingerprint: str) -> bool:
    """Return True if the client may submit a new report, False if rate-limited."""
    key = f"cg_community_rate_{fingerprint}"
    count = cache.get(key, 0)
    if count >= REPORT_RATE_LIMIT_COUNT:
        return False
    cache.set(key, count + 1, timeout=REPORT_RATE_LIMIT_WINDOW_SECONDS)
    return True


def validate_uploaded_media(uploaded_file) -> tuple[str | None, str | None]:
    """Validate uploaded attachment type and size. Returns (media_type, error)."""
    filename = uploaded_file.name or ""
    ext = PurePosixPath(filename.replace("\\", "/")).suffix.lower()
    size = int(getattr(uploaded_file, "size", 0) or 0)

    if ext in ALLOWED_IMAGE_EXTS:
        if size > settings.MAX_IMAGE_MB * 1024 * 1024:
            return None, f"Image '{filename}' exceeds {settings.MAX_IMAGE_MB} MB limit."
        signature = uploaded_file.read(12)
        uploaded_file.seek(0)
        valid_signature = (
            (ext in {".jpg", ".jpeg"} and signature.startswith(b"\xff\xd8\xff"))
            or (ext == ".png" and signature.startswith(b"\x89PNG\r\n\x1a\n"))
            or (ext == ".webp" and signature[:4] == b"RIFF" and signature[8:12] == b"WEBP")
        )
        if not valid_signature:
            return None, f"File '{filename}' does not contain valid image data."
        return "image", None
    if ext in ALLOWED_VIDEO_EXTS:
        if not settings.VIDEO_UPLOADS_ENABLED:
            if settings.VERCEL:
                return None, "Video uploads are disabled on Vercel. Please upload an image instead."
            return None, "Video uploads are disabled by server configuration."
        if size > settings.MAX_VIDEO_MB * 1024 * 1024:
            return None, f"Video '{filename}' exceeds {settings.MAX_VIDEO_MB} MB limit."
        signature = uploaded_file.read(12)
        uploaded_file.seek(0)
        valid_signature = (
            (ext in {".mp4", ".mov"} and len(signature) >= 12 and signature[4:8] == b"ftyp")
            or (ext == ".webm" and signature.startswith(b"\x1a\x45\xdf\xa3"))
        )
        if not valid_signature:
            return None, f"File '{filename}' does not contain valid video data."
        return "video", None
    allowed = ", ".join(sorted(ALLOWED_IMAGE_EXTS | ALLOWED_VIDEO_EXTS))
    return None, f"Unsupported file type '{ext}'. Allowed: {allowed}."


def reverse_geocode_location(lat: float, lon: float) -> dict[str, str]:
    """Best-effort reverse geocoding via OpenStreetMap Nominatim (never raises)."""
    cache_key = f"cg_revgeo_{round(lat, 3)}_{round(lon, 3)}"
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    result: dict[str, str] = {"address": "", "city": "", "county": "", "state": "", "zip_code": ""}
    try:
        resp = requests.get(
            NOMINATIM_REVERSE_URL,
            params={"lat": lat, "lon": lon, "format": "jsonv2", "addressdetails": 1},
            headers={"User-Agent": GEOCODE_USER_AGENT},
            timeout=5,
        )
        if resp.status_code == 200:
            data = resp.json()
            addr: dict[str, Any] = data.get("address") or {}
            road = addr.get("road") or addr.get("pedestrian") or ""
            house = addr.get("house_number") or ""
            result["address"] = f"{house} {road}".strip() or str(data.get("display_name") or "")[:180]
            result["city"] = (
                addr.get("city") or addr.get("town") or addr.get("village")
                or addr.get("hamlet") or ""
            )
            result["county"] = addr.get("county") or ""
            result["state"] = addr.get("state") or ""
            result["zip_code"] = addr.get("postcode") or ""
    except (requests.RequestException, ValueError):
        pass

    cache.set(cache_key, result, timeout=3600)
    return result
