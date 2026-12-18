"""Management command to ingest, clean, validate, and report on all 6 environmental datasets."""

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.data_engineering.dataset_metadata.categories import CATEGORY_SLUGS
from apps.data_engineering.ingestion.noaa_ghcn_daily import download_noaa_ghcn_categories
from apps.data_engineering.ingestion.noaa_storm_events import download_and_extract_noaa_categories
from apps.data_engineering.preprocessing.pipelines import run_category_preprocessing


class Command(BaseCommand):
    help = "Download real environmental datasets (>=100k records/category), clean them, and generate quality reports."

    def add_arguments(self, parser):
        parser.add_argument(
            "--skip-download",
            action="store_true",
            help="Skip downloading raw data and run preprocessing on existing raw files.",
        )
        parser.add_argument(
            "--category",
            type=str,
            default="all",
            help="Category slug to process, or 'all'.",
        )

    def handle(self, *args, **options):
        data_dir = settings.BASE_DIR / "data"
        raw_dir = data_dir / "raw"
        target_cats = CATEGORY_SLUGS if options["category"] == "all" else [options["category"]]

        if not options["skip_download"]:
            om_cats = [c for c in target_cats if c in ("drought", "snowfall", "precipitation", "heatwaves")]
            if om_cats:
                self.stdout.write("Ingesting NOAA GHCN-Daily historical station observations (1995-2025, 51 US stations)...")
                download_noaa_ghcn_categories(raw_dir, categories=om_cats, start_date="1995-01-01", end_date="2025-12-31")

            noaa_cats = [c for c in target_cats if c in ("floods", "storms")]
            if noaa_cats:
                self.stdout.write("Ingesting NOAA NCEI Storm Events Database (1996-2025)...")
                download_and_extract_noaa_categories(raw_dir, categories=noaa_cats, start_year=1996, end_year=2025)

        for cat in target_cats:
            self.stdout.write(f"Cleaning & preprocessing category: {cat}...")
            report = run_category_preprocessing(cat, data_dir)
            self.stdout.write(
                self.style.SUCCESS(
                    f"[{cat}] cleaned={report.cleaned_record_count:,} "
                    f"(original={report.original_record_count:,}, "
                    f"100k_min={'PASS' if report.meets_100k_minimum else 'FAIL'})"
                )
            )
