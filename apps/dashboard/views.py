"""Main dashboard template view for ClimaGuard USA."""

import json

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from apps.data_engineering.dataset_metadata.categories import (
    CATEGORIES,
    OTHER_CATEGORY_SLUGS,
    WINTER_CATEGORY_SLUGS,
)
from apps.data_engineering.dataset_metadata.us_states import US_STATES


@ensure_csrf_cookie
def dashboard_home(request):
    context = {
        "categories": CATEGORIES,
        "winter_slugs": WINTER_CATEGORY_SLUGS,
        "other_slugs": OTHER_CATEGORY_SLUGS,
        "states": US_STATES,
        "zoom_thresholds": settings.MAP_ZOOM_THRESHOLDS,
        "zoom_thresholds_json": json.dumps(settings.MAP_ZOOM_THRESHOLDS),
    }
    return render(request, "dashboard/index.html", context)


def service_worker(request):
    """Serve the PWA service worker from the site root.

    A service worker can only control pages at or below its own URL path,
    so /sw.js (root scope) is required even though the file lives in
    static/js/pwa/.
    """
    path = settings.BASE_DIR / "static" / "js" / "pwa" / "sw.js"
    response = HttpResponse(path.read_bytes(), content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"
    return response


def web_manifest(request):
    """Serve the PWA manifest with the correct content type."""
    path = settings.BASE_DIR / "static" / "manifest.webmanifest"
    return HttpResponse(path.read_bytes(), content_type="application/manifest+json")


def offline_page(request):
    """Emergency numbers + checklist page, cached by the service worker."""
    return render(request, "dashboard/offline.html")
