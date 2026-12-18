"""ML training configuration for Extreme Precipitation (XGBoost, LightGBM, ExtraTrees)."""

from lightgbm import LGBMClassifier
from sklearn.ensemble import ExtraTreesClassifier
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
    "rain_sum",
    "snowfall_sum",
    "precipitation_hours",
    "wind_speed_10m_max",
    "wind_gusts_10m_max",
    "shortwave_radiation_sum",
]


def build_candidates() -> dict[str, object]:
    return {
        "XGBoost": XGBClassifier(
            n_estimators=250,
            learning_rate=0.05,
            max_depth=6,
            subsample=0.85,
            eval_metric="logloss",
            random_state=42,
            n_jobs=-1,
        ),
        "LightGBM": LGBMClassifier(
            n_estimators=250,
            learning_rate=0.05,
            num_leaves=31,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        ),
        "ExtraTrees": ExtraTreesClassifier(
            n_estimators=150,
            max_depth=18,
            class_weight="balanced_subsample",
            random_state=42,
            n_jobs=-1,
        ),
    }


CONFIG = CategoryTrainingConfig(
    category="precipitation",
    task_type="classification",
    target_column="risk_label",
    feature_columns=FEATURE_COLUMNS,
    primary_metric="f1",
    higher_is_better=True,
    build_candidates=build_candidates,
)
