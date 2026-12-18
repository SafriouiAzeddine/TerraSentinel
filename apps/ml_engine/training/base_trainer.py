"""Shared chronological training, evaluation, and automatic best-model selection pipeline."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import joblib
import numpy as np
import pandas as pd
from django.conf import settings

from apps.ml_engine.evaluation.metrics import evaluate_classification, evaluate_regression


@dataclass
class CategoryTrainingConfig:
    category: str
    task_type: str  # "classification" or "regression"
    target_column: str
    feature_columns: list[str]
    primary_metric: str
    higher_is_better: bool
    build_candidates: Callable[[], dict[str, object]]


def chronological_split(
    df: pd.DataFrame,
    train_frac: float = 0.70,
    val_frac: float = 0.15,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split dataset chronologically by date to prevent temporal data leakage."""
    ordered = df.sort_values("date").reset_index(drop=True)
    n = len(ordered)
    train_end = int(n * train_frac)
    val_end = int(n * (train_frac + val_frac))
    return ordered.iloc[:train_end], ordered.iloc[train_end:val_end], ordered.iloc[val_end:]


def run_training_pipeline(cfg: CategoryTrainingConfig) -> dict:
    """Load cleaned dataset, split chronologically, train 3 candidates, evaluate, and save best model."""
    data_path = settings.BASE_DIR / "data" / "processed" / cfg.category / f"{cfg.category}_clean.parquet"
    if not data_path.exists():
        raise FileNotFoundError(
            f"Cleaned dataset not found at {data_path}. Run 'python manage.py build_datasets --category {cfg.category}' first."
        )

    df = pd.read_parquet(data_path)
    missing_cols = [c for c in cfg.feature_columns + [cfg.target_column, "date"] if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Missing required columns for {cfg.category}: {missing_cols}")

    df = df.dropna(subset=cfg.feature_columns + [cfg.target_column, "date"]).copy()
    train_df, val_df, test_df = chronological_split(df)

    X_train = train_df[cfg.feature_columns].to_numpy(dtype=np.float32)
    y_train = train_df[cfg.target_column].to_numpy()
    X_val = val_df[cfg.feature_columns].to_numpy(dtype=np.float32)
    y_val = val_df[cfg.target_column].to_numpy()
    X_test = test_df[cfg.feature_columns].to_numpy(dtype=np.float32)
    y_test = test_df[cfg.target_column].to_numpy()

    candidates = cfg.build_candidates()
    if len(candidates) != 3:
        raise ValueError(f"Expected 3 candidate algorithms for {cfg.category}, got {len(candidates)}")

    results: dict[str, dict] = {}
    trained_models: dict[str, object] = {}

    for name, model in candidates.items():
        print(f"[{cfg.category}] Training candidate: {name} on {len(X_train):,} rows...")
        model.fit(X_train, y_train)
        trained_models[name] = model

        if cfg.task_type == "classification":
            val_pred = model.predict(X_val)
            val_prob = model.predict_proba(X_val)[:, 1] if hasattr(model, "predict_proba") else None
            test_pred = model.predict(X_test)
            test_prob = model.predict_proba(X_test)[:, 1] if hasattr(model, "predict_proba") else None
            val_metrics = evaluate_classification(y_val, val_pred, val_prob)
            test_metrics = evaluate_classification(y_test, test_pred, test_prob)
        else:
            val_pred = model.predict(X_val)
            test_pred = model.predict(X_test)
            val_metrics = evaluate_regression(y_val, val_pred)
            test_metrics = evaluate_regression(y_test, test_pred)

        results[name] = {
            "validation": val_metrics,
            "test": test_metrics,
        }

    # Select best model on validation primary_metric
    def _score(item: tuple[str, dict]) -> float:
        val_m = item[1]["validation"].get(cfg.primary_metric)
        if val_m is None:
            return float("-inf") if cfg.higher_is_better else float("inf")
        return float(val_m)

    best_name = max(results.items(), key=_score)[0] if cfg.higher_is_better else min(results.items(), key=_score)[0]
    best_model = trained_models[best_name]
    best_test_score = results[best_name]["test"].get(cfg.primary_metric)

    # Save best model & metadata
    model_dir = settings.BASE_DIR / "apps" / "ml_engine" / "models" / cfg.category
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = model_dir / "best_model.joblib"
    joblib.dump(best_model, model_path)

    version = datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")
    metadata = {
        "category": cfg.category,
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "task_type": cfg.task_type,
        "target_column": cfg.target_column,
        "feature_columns": cfg.feature_columns,
        "primary_metric": cfg.primary_metric,
        "primary_metric_value": best_test_score,
        "selected_model": best_name,
        "split_sizes": {
            "train": len(train_df),
            "validation": len(val_df),
            "test": len(test_df),
        },
        "date_splits": {
            "train_end": str(train_df["date"].max().date()),
            "val_end": str(val_df["date"].max().date()),
            "test_end": str(test_df["date"].max().date()),
        },
        "candidates": results,
    }

    (model_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    eval_dir = settings.BASE_DIR / "apps" / "ml_engine" / "evaluation"
    eval_dir.mkdir(parents=True, exist_ok=True)
    (eval_dir / f"{cfg.category}_evaluation.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return metadata
