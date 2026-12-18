"""ML training configuration for Heavy Snowfall (Random Forest, XGBoost, HistGradientBoosting)."""

from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from xgboost import XGBClassifier

from apps.ml_engine.training.base_trainer import CategoryTrainingConfig

FEATURE_COLUMNS = [
    "latitude",
    "longitude",
    "state_fips_num",
    "month_sin",
    "month_cos",
    "doy_sin",
    "doy_cos",
    "temperature_2m_max",
    "temperature_2m_min",
    "temperature_2m_mean",
    "precipitation_sum",
    "rain_sum",
    "precipitation_hours",
    "wind_speed_10m_max",
    "wind_gusts_10m_max",
    "freezing_flag",
]


def build_candidates() -> dict[str, object]:
    return {
        "RandomForest": RandomForestClassifier(
            n_estimators=150,
            max_depth=16,
            class_weight="balanced_subsample",
            random_state=42,
            n_jobs=-1,
        ),
        "XGBoost": XGBClassifier(
            n_estimators=250,
            learning_rate=0.05,
            max_depth=6,
            subsample=0.85,
            eval_metric="logloss",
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
    category="snowfall",
    task_type="classification",
    target_column="risk_label",
    feature_columns=FEATURE_COLUMNS,
    primary_metric="roc_auc",
    higher_is_better=True,
    build_candidates=build_candidates,
)
