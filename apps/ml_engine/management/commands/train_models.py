"""Management command for manually training ClimaGuard USA ML models."""

from django.core.management.base import BaseCommand, CommandError

from apps.data_engineering.dataset_metadata.categories import CATEGORY_SLUGS
from apps.ml_engine.training.drought.train import train as train_drought
from apps.ml_engine.training.floods.train import train as train_floods
from apps.ml_engine.training.heatwaves.train import train as train_heatwaves
from apps.ml_engine.training.precipitation.train import train as train_precipitation
from apps.ml_engine.training.snowfall.train import train as train_snowfall
from apps.ml_engine.training.storms.train import train as train_storms

TRAINERS = {
    "drought": train_drought,
    "snowfall": train_snowfall,
    "floods": train_floods,
    "precipitation": train_precipitation,
    "storms": train_storms,
    "heatwaves": train_heatwaves,
}


class Command(BaseCommand):
    help = "Manually train, evaluate, and select the best ML model for one or all environmental categories."

    def add_arguments(self, parser):
        parser.add_argument(
            "--category",
            type=str,
            default="all",
            choices=["all", *CATEGORY_SLUGS],
            help="Environmental category to train, or 'all'.",
        )

    def handle(self, *args, **options):
        cat = options["category"]
        targets = CATEGORY_SLUGS if cat == "all" else [cat]

        for target in targets:
            if target not in TRAINERS:
                raise CommandError(f"Unsupported category: {target}")
            self.stdout.write(f"Starting 3-algorithm training & evaluation for '{target}'...")
            meta = TRAINERS[target]()
            self.stdout.write(
                self.style.SUCCESS(
                    f"[{target}] Selected '{meta['selected_model']}' "
                    f"({meta['primary_metric']}={meta['primary_metric_value']}) "
                    f"version={meta['version']}"
                )
            )
