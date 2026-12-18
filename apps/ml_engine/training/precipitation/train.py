"""Training entry point for Extreme Precipitation category (DO NOT RUN AUTOMATICALLY)."""

from apps.ml_engine.training.base_trainer import run_training_pipeline
from apps.ml_engine.training.precipitation.config import CONFIG


def train() -> dict:
    return run_training_pipeline(CONFIG)


if __name__ == "__main__":
    import os
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    res = train()
    print(f"Selected model: {res['selected_model']} ({res['primary_metric']}={res['primary_metric_value']})")
