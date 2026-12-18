"""Evaluation report reader for Heavy Snowfall models."""

from apps.ml_engine.services.registry import load_model_metadata


def get_evaluation_summary() -> dict | None:
    return load_model_metadata("snowfall")
