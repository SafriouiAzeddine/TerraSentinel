"""Model registry and metadata persistence for ClimaGuard USA."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
from django.conf import settings


def get_models_dir() -> Path:
    return settings.BASE_DIR / "apps" / "ml_engine" / "models"


def get_evaluation_dir() -> Path:
    return settings.BASE_DIR / "apps" / "ml_engine" / "evaluation"


def get_category_metadata_path(category: str) -> Path:
    return get_models_dir() / category / "metadata.json"


def get_category_model_path(category: str) -> Path:
    return get_models_dir() / category / "best_model.joblib"


def load_model_metadata(category: str) -> dict[str, Any] | None:
    """Return model metadata, or None if the file is missing or unreadable."""
    path = get_category_metadata_path(category)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


@lru_cache(maxsize=6)
def _load_model_file(model_path: str):
    return joblib.load(model_path)


def load_trained_model(category: str):
    """Load a trained model once and cache it in memory.

    Returns None (instead of raising) when the model file is missing or
    cannot be unpickled, so callers can show an honest "ML unavailable"
    state. Caching matters in production: some model files are large and
    must not be re-read from disk on every request.
    """
    model_path = get_category_model_path(category)
    if not model_path.exists():
        return None
    try:
        return _load_model_file(str(model_path))
    except Exception:
        return None


def list_all_model_statuses() -> dict[str, dict[str, Any]]:
    """Return training/selection status for all 6 categories without fabricating results."""
    from apps.data_engineering.dataset_metadata.categories import CATEGORY_SLUGS

    statuses: dict[str, dict[str, Any]] = {}
    for cat in CATEGORY_SLUGS:
        meta = load_model_metadata(cat)
        model_exists = get_category_model_path(cat).exists()
        if meta and model_exists:
            statuses[cat] = {
                "trained": True,
                "selected_model": meta.get("selected_model"),
                "task_type": meta.get("task_type"),
                "primary_metric": meta.get("primary_metric"),
                "primary_metric_value": meta.get("primary_metric_value"),
                "trained_at": meta.get("trained_at"),
                "version": meta.get("version"),
                "candidates": meta.get("candidates", {}),
            }
        else:
            statuses[cat] = {
                "trained": False,
                "selected_model": None,
                "message": "Model not trained yet. Run 'python manage.py train_models --category " + cat + "'",
            }
    return statuses
