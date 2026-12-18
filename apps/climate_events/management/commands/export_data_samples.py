"""Export a small precomputed historical summary for deployment.

Run this on the machine that HAS the full data/ folder:

    python manage.py export_data_samples

It writes data_samples/summary.json (a few hundred KB at most) with
per-category aggregates: KPIs, state map rows, monthly/yearly trends, the
30 most recent notable events, and the data-quality report. Commit that
file to git. The deployed site has no data/ folder, so the historical
views serve this summary instead of crashing or showing nothing.

Categories whose parquet file is missing are skipped with a warning, and
any summary entries already present for them are kept.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.climate_events.services.query_service import (
    get_dataset_filter_options,
    get_filtered_dashboard_data,
    load_category_frame,
    summary_path,
)
from apps.data_engineering.dataset_metadata.categories import CATEGORY_SLUGS


class Command(BaseCommand):
    help = "Write data_samples/summary.json from data/processed/*.parquet"

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            default=None,
            help="Output path (default: data_samples/summary.json)",
        )

    def handle(self, *args, **options):
        output = Path(options["output"]) if options["output"] else summary_path()
        output.parent.mkdir(parents=True, exist_ok=True)

        existing = {}
        if output.exists():
            try:
                existing = json.loads(output.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                existing = {}
        categories = dict(existing.get("categories") or {})

        reports_dir = settings.BASE_DIR / "data" / "reports" / "data_quality"
        for slug in CATEGORY_SLUGS:
            frame = load_category_frame(slug)
            if frame.empty:
                self.stdout.write(self.style.WARNING(
                    f"{slug}: no data/processed/{slug}/{slug}_clean.parquet "
                    "found - skipped (existing summary entry kept)."
                ))
                continue

            dashboard = get_filtered_dashboard_data(slug)
            options_data = get_dataset_filter_options(slug)
            entry = {
                "total_records": int(len(frame)),
                "min_date": options_data.get("min_date"),
                "max_date": options_data.get("max_date"),
                "kpis": dashboard.get("kpis") or {},
                "map_states": dashboard.get("map_states") or [],
                "monthly_trend": dashboard.get("monthly_trend") or [],
                "yearly_trend": dashboard.get("yearly_trend") or [],
                "recent_events": dashboard.get("recent_events") or [],
            }
            report_path = reports_dir / f"{slug}_quality_report.json"
            if report_path.exists():
                try:
                    entry["quality_report"] = json.loads(
                        report_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    pass
            categories[slug] = entry
            self.stdout.write(self.style.SUCCESS(
                f"{slug}: {entry['total_records']:,} records summarized."
            ))

        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": "Precomputed aggregates from data/processed/*.parquet "
                      "(export_data_samples). Raw data is not deployed.",
            "categories": categories,
        }
        output.write_text(json.dumps(payload, indent=1), encoding="utf-8")
        size_kb = output.stat().st_size / 1024
        self.stdout.write(self.style.SUCCESS(
            f"Wrote {output} ({size_kb:.0f} KB, {len(categories)} categories). "
            "Commit this file to git so the deployed site can serve it."
        ))
