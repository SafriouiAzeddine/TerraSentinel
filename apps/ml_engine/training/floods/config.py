"""ML training configuration for Floods (Random Forest, LightGBM, Logistic Regression)."""

from lightgbm import LGBMClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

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
    "magnitude",
    "duration_hours",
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
        "LightGBM": LGBMClassifier(
            n_estimators=250,
            learning_rate=0.05,
            num_leaves=31,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        ),
        "LogisticRegression": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=500, class_weight="balanced", random_state=42)),
        ]),
    }


CONFIG = CategoryTrainingConfig(
    category="floods",
    task_type="classification",
    target_column="risk_label",
    feature_columns=FEATURE_COLUMNS,
    # F2-score weights recall 2x higher than precision to prioritize catching dangerous flood events
    primary_metric="f2",
    higher_is_better=True,
    build_candidates=build_candidates,
)
