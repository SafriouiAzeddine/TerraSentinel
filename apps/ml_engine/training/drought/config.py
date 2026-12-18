"""ML training configuration for Drought (LightGBM, XGBoost, MLP Neural Net)."""

from lightgbm import LGBMClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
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
    "et0_fao_evapotranspiration",
    "shortwave_radiation_sum",
    "wind_speed_10m_max",
    "water_balance_mm",
    "temp_range_c",
    "precip_30d_sum",
    "et0_30d_sum",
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
        "XGBoost": XGBClassifier(
            n_estimators=250,
            learning_rate=0.05,
            max_depth=6,
            subsample=0.85,
            colsample_bytree=0.85,
            eval_metric="logloss",
            random_state=42,
            n_jobs=-1,
        ),
        "MLP_NeuralNet": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", MLPClassifier(hidden_layer_sizes=(64, 32), max_iter=40, early_stopping=True, random_state=42)),
        ]),
    }


CONFIG = CategoryTrainingConfig(
    category="drought",
    task_type="classification",
    target_column="risk_label",
    feature_columns=FEATURE_COLUMNS,
    primary_metric="f1",
    higher_is_better=True,
    build_candidates=build_candidates,
)
