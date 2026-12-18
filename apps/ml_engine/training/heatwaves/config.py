"""ML training configuration for Heatwaves (XGBoost Regressor, LightGBM Regressor, Random Forest Regressor)."""

from lightgbm import LGBMRegressor
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor

from apps.ml_engine.training.base_trainer import CategoryTrainingConfig

FEATURE_COLUMNS = [
    "latitude",
    "longitude",
    "state_fips_num",
    "month_sin",
    "month_cos",
    "doy_sin",
    "doy_cos",
    "temperature_2m_min",
    "temperature_2m_mean",
    "apparent_temperature_min",
    "et0_fao_evapotranspiration",
    "shortwave_radiation_sum",
    "wind_speed_10m_max",
    "precipitation_sum",
]


def build_candidates() -> dict[str, object]:
    return {
        "XGBRegressor": XGBRegressor(
            n_estimators=250,
            learning_rate=0.05,
            max_depth=6,
            subsample=0.85,
            random_state=42,
            n_jobs=-1,
        ),
        "LGBMRegressor": LGBMRegressor(
            n_estimators=250,
            learning_rate=0.05,
            num_leaves=31,
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        ),
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=120,
            max_depth=14,
            random_state=42,
            n_jobs=-1,
        ),
    }


CONFIG = CategoryTrainingConfig(
    category="heatwaves",
    task_type="regression",
    target_column="severity_score",
    feature_columns=FEATURE_COLUMNS,
    primary_metric="rmse",
    higher_is_better=False,
    build_candidates=build_candidates,
)
