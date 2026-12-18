"""API views for historical data quality reports and multi-category overview."""

import json

from django.conf import settings
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.climate_events.services.query_service import summary_for_category
from apps.data_engineering.dataset_metadata.categories import CATEGORIES, CATEGORY_SLUGS


@api_view(["GET"])
def data_quality_reports_view(request):
    """Quality reports from data/ when present, else the committed summary.

    The deployed site has no data/ folder, so each category falls back to
    the quality report captured in data_samples/summary.json by
    `python manage.py export_data_samples`, and finally to an explicit
    "not available" entry. This endpoint never raises on missing files.
    """
    reports_dir = settings.BASE_DIR / "data" / "reports" / "data_quality"
    reports = {}
    for slug in CATEGORY_SLUGS:
        report = None
        p = reports_dir / f"{slug}_quality_report.json"
        if p.exists():
            try:
                report = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                report = None
        if report is None:
            summary = summary_for_category(slug)
            if summary and isinstance(summary.get("quality_report"), dict):
                report = summary["quality_report"]
        if report is None:
            report = {
                "category": slug,
                "name": CATEGORIES[slug]["name"],
                "available": False,
                "cleaned_record_count": 0,
            }
        reports[slug] = report
    return Response({"reports": reports})
