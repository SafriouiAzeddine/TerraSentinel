"""ML training configuration for Storms (LightGBM, RandomForest, HistGradientBoosting)."""

from lightgbm import LGBMClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier

from apps.ml_engine.training.base_trainer import CategoryTrainingConfig

FEATURE_COLUMNS = [
    "latitude",
    "longitude",
    "state_fips_num",
    "month_sin",
    "month_cos",
    "doy_sin",
    "doy_cos",
    "event_type_code",
    "duration_hours",
]


def build_candidates() -> dict[str, object]:
    return {
        "LightGBM": LGBMClassifier(
            n_estimators=250,
            learning_rate=0.05,
            num_leaves=31,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        ),
        "RandomForest": RandomForestClassifier(
            n_estimators=150,
            max_depth=16,
            class_weight="balanced_subsample",
            random_state=42,
            n_jobs=-1,
        ),
        "HistGradientBoosting": HistGradientBoostingClassifier(
            max_iter=200,
            learning_rate=0.06,
            max_depth=8,
            class_weight="balanced",
            random_state=42,
        ),
    }


CONFIG = CategoryTrainingConfig(
    category="storms",
    task_type="classification",
    target_column="risk_label",
    feature_columns=FEATURE_COLUMNS,
    primary_metric="f1",
    higher_is_better=True,
    build_candidates=build_candidates,
)
