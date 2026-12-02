import json
import os
from datetime import datetime

import numpy as np
import pandas as pd
import sklearn

from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

# --------------------------------------------------
# PATHS AND CONFIGURATION
# --------------------------------------------------

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_PATH = os.path.join(
    BASE_DIR, "datasets", "processed", "next_day_pm25_dataset.csv"
)

REPORT_PATH = os.path.join(
    BASE_DIR, "reports", "rolling_origin_results.json"
)

os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)

INITIAL_TRAIN_RATIO = 0.55
DEVELOPMENT_RATIO = 0.85
FOLD_COUNT = 4
VALIDATION_BLOCK_RATIO = 0.075

# --------------------------------------------------
# LOAD AND VALIDATE DATA
# --------------------------------------------------

print("\n" + "=" * 75)
print("BENGALURU AIR QUALITY - ROLLING ORIGIN EVALUATION")
print("=" * 75)

df = pd.read_csv(DATA_PATH)

df["date"] = pd.to_datetime(df["date"])
df["target_date"] = pd.to_datetime(df["target_date"])

df = df.sort_values(["date", "station"]).reset_index(drop=True)

required = [
    "date", "target_date", "station", "station_key",
    "pm25", "temperature_mean", "humidity_mean",
    "wind_speed_mean", "wind_direction_sin",
    "wind_direction_cos", "precipitation_total",
    "surface_pressure_mean", "pm25_lag_1",
    "pm25_lag_2", "pm25_lag_3", "pm25_lag_7",
    "target_next_day_pm25"
]

missing = [column for column in required if column not in df.columns]

if missing:
    raise ValueError(f"Missing required columns: {missing}")

if df[required].isnull().any().any():
    raise ValueError("Missing values found in required data.")

if not (
    df["target_date"] == df["date"] + pd.Timedelta(days=1)
).all():
    raise ValueError("Target dates are not consistently one day ahead.")

# --------------------------------------------------
# NEXT-DAY SEASONAL FEATURES
# --------------------------------------------------

target_month = df["target_date"].dt.month
target_day = df["target_date"].dt.day_of_year

df["target_month_sin"] = np.sin(
    2 * np.pi * (target_month - 1) / 12
)

df["target_month_cos"] = np.cos(
    2 * np.pi * (target_month - 1) / 12
)

df["target_day_sin"] = np.sin(
    2 * np.pi * (target_day - 1) / 365.25
)

df["target_day_cos"] = np.cos(
    2 * np.pi * (target_day - 1) / 365.25
)

NUMERIC_FEATURES = [
    "pm25",
    "temperature_mean",
    "humidity_mean",
    "wind_speed_mean",
    "wind_direction_sin",
    "wind_direction_cos",
    "precipitation_total",
    "surface_pressure_mean",
    "pm25_lag_1",
    "pm25_lag_2",
    "pm25_lag_3",
    "pm25_lag_7",
    "target_month_sin",
    "target_month_cos",
    "target_day_sin",
    "target_day_cos"
]

CATEGORICAL_FEATURES = ["station_key"]

FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
TARGET = "target_next_day_pm25"

print("\nDataset records:", len(df))
print("Stations:", df["station"].nunique())
print("Scikit-learn:", sklearn.__version__)
print(
    "Observation date range:",
    df["date"].min().date(),
    "to",
    df["date"].max().date()
)

# --------------------------------------------------
# MODEL DEFINITIONS
# --------------------------------------------------

def create_models():
    return {
        "Linear Regression": LinearRegression(),

        "Random Forest": RandomForestRegressor(
            n_estimators=300,
            max_features=0.9,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1
        ),

        "HistGradientBoosting": HistGradientBoostingRegressor(
            max_iter=250,
            learning_rate=0.06,
            max_leaf_nodes=15,
            l2_regularization=2.0,
            random_state=42
        )
    }


def create_pipeline(estimator):
    try:
        encoder = OneHotEncoder(
            handle_unknown="ignore",
            sparse_output=False
        )
    except TypeError:
        encoder = OneHotEncoder(
            handle_unknown="ignore",
            sparse=False
        )

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "numeric",
                SimpleImputer(strategy="median"),
                NUMERIC_FEATURES
            ),
            (
                "station",
                encoder,
                CATEGORICAL_FEATURES
            )
        ],
        remainder="drop"
    )

    return Pipeline([
        ("preprocessor", preprocessor),
        ("model", estimator)
    ])


# --------------------------------------------------
# METRICS
# --------------------------------------------------

def evaluate(actual, predicted):
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)

    return {
        "samples": int(len(actual)),
        "MAE": round(
            float(mean_absolute_error(actual, predicted)), 3
        ),
        "RMSE": round(
            float(np.sqrt(mean_squared_error(actual, predicted))), 3
        ),
        "R2": round(
            float(r2_score(actual, predicted)), 4
        ) if len(actual) >= 2 else None
    }


# --------------------------------------------------
# CHRONOLOGICAL FOLD DEFINITIONS
# --------------------------------------------------

unique_dates = np.array(sorted(df["date"].unique()))

development_end = int(
    len(unique_dates) * DEVELOPMENT_RATIO
)

development_dates = unique_dates[:development_end]

initial_train_size = int(
    len(unique_dates) * INITIAL_TRAIN_RATIO
)

validation_block_size = int(
    len(unique_dates) * VALIDATION_BLOCK_RATIO
)

if (
    initial_train_size <= 0
    or validation_block_size <= 0
    or initial_train_size + FOLD_COUNT * validation_block_size
    > len(development_dates)
):
    raise ValueError("Insufficient dates for configured rolling folds.")

fold_results = []

print("\n" + "=" * 75)
print("ROLLING-ORIGIN FOLD EVALUATION")
print("=" * 75)

# --------------------------------------------------
# EVALUATE EACH FOLD
# --------------------------------------------------

for fold_number in range(FOLD_COUNT):

    train_end = (
        initial_train_size
        + fold_number * validation_block_size
    )

    validation_end = train_end + validation_block_size

    train_dates = development_dates[:train_end]
    validation_dates = development_dates[train_end:validation_end]

    train_df = df[df["date"].isin(train_dates)].copy()
    validation_df = df[
        df["date"].isin(validation_dates)
    ].copy()

    if train_df.empty or validation_df.empty:
        raise ValueError(f"Fold {fold_number + 1} is empty.")

    known_stations = set(train_df["station"])
    validation_stations = set(validation_df["station"])

    unseen_stations = validation_stations - known_stations

    X_train = train_df[FEATURES]
    y_train = train_df[TARGET]

    X_validation = validation_df[FEATURES]
    y_validation = validation_df[TARGET]

    baseline_predictions = validation_df["pm25"].to_numpy()

    fold_report = {
        "fold": fold_number + 1,
        "training": {
            "rows": int(len(train_df)),
            "start": str(train_df["date"].min().date()),
            "end": str(train_df["date"].max().date()),
            "stations": sorted(known_stations)
        },
        "validation": {
            "rows": int(len(validation_df)),
            "start": str(validation_df["date"].min().date()),
            "end": str(validation_df["date"].max().date()),
            "stations": sorted(validation_stations),
            "unseen_stations": sorted(unseen_stations)
        },
        "results": {}
    }

    print(f"\n{'=' * 65}")
    print(f"FOLD {fold_number + 1}")
    print(f"{'=' * 65}")

    print(
        "Training:",
        fold_report["training"]["start"],
        "to",
        fold_report["training"]["end"],
        "| Rows:",
        len(train_df)
    )

    print(
        "Validation:",
        fold_report["validation"]["start"],
        "to",
        fold_report["validation"]["end"],
        "| Rows:",
        len(validation_df)
    )

    print("Known stations:", len(known_stations))
    print("Unseen stations:", sorted(unseen_stations) or "None")

    # Persistence baseline
    fold_report["results"]["Persistence Baseline"] = {
        "overall": evaluate(
            y_validation,
            baseline_predictions
        )
    }

    # Known/unseen station baseline metrics
    known_mask = validation_df["station"].isin(
        known_stations
    ).to_numpy()

    unseen_mask = ~known_mask

    if known_mask.any():
        fold_report["results"]["Persistence Baseline"][
            "known_stations"
        ] = evaluate(
            y_validation.to_numpy()[known_mask],
            baseline_predictions[known_mask]
        )

    if unseen_mask.any():
        fold_report["results"]["Persistence Baseline"][
            "unseen_stations"
        ] = evaluate(
            y_validation.to_numpy()[unseen_mask],
            baseline_predictions[unseen_mask]
        )

    print(
        "Persistence baseline:",
        fold_report["results"]["Persistence Baseline"]["overall"]
    )

    # Train and evaluate ML models
    for model_name, estimator in create_models().items():

        print(f"\nTraining {model_name}...")

        pipeline = create_pipeline(estimator)

        pipeline.fit(X_train, y_train)

        predictions = np.maximum(
            pipeline.predict(X_validation),
            0
        )

        model_report = {
            "overall": evaluate(
                y_validation,
                predictions
            )
        }

        if known_mask.any():
            model_report["known_stations"] = evaluate(
                y_validation.to_numpy()[known_mask],
                predictions[known_mask]
            )

        if unseen_mask.any():
            model_report["unseen_stations"] = evaluate(
                y_validation.to_numpy()[unseen_mask],
                predictions[unseen_mask]
            )

        fold_report["results"][model_name] = model_report

        print("Overall:", model_report["overall"])

        if unseen_mask.any():
            print(
                "Unseen stations:",
                model_report["unseen_stations"]
            )

    fold_results.append(fold_report)


# --------------------------------------------------
# AGGREGATED FOLD COMPARISON
# --------------------------------------------------

model_names = [
    "Persistence Baseline",
    "Linear Regression",
    "Random Forest",
    "HistGradientBoosting"
]

aggregate_results = {}

for model_name in model_names:

    fold_metrics = [
        fold["results"][model_name]["overall"]
        for fold in fold_results
    ]

    aggregate_results[model_name] = {
        "mean_fold_MAE": round(
            float(np.mean([m["MAE"] for m in fold_metrics])), 3
        ),
        "mean_fold_RMSE": round(
            float(np.mean([m["RMSE"] for m in fold_metrics])), 3
        ),
        "mean_fold_R2": round(
            float(np.mean([m["R2"] for m in fold_metrics])), 4
        ),
        "total_validation_samples": int(
            sum(m["samples"] for m in fold_metrics)
        )
    }

print("\n" + "=" * 75)
print("ROLLING-ORIGIN AGGREGATE COMPARISON")
print("=" * 75)

for model_name, metrics in aggregate_results.items():
    print(f"\n{model_name}")
    print(metrics)

baseline_mae = aggregate_results[
    "Persistence Baseline"
]["mean_fold_MAE"]

best_ml_name = min(
    [
        "Linear Regression",
        "Random Forest",
        "HistGradientBoosting"
    ],
    key=lambda name: aggregate_results[name]["mean_fold_MAE"]
)

best_ml_mae = aggregate_results[best_ml_name]["mean_fold_MAE"]

if best_ml_mae < baseline_mae:
    rolling_winner = best_ml_name
else:
    rolling_winner = "Persistence Baseline"

# --------------------------------------------------
# SAVE INDEPENDENT REPORT
# --------------------------------------------------

report = {
    "project": "Bengaluru Air Quality Forecasting",
    "evaluation": "Expanding-window rolling-origin validation",
    "created_at": datetime.now().isoformat(timespec="seconds"),
    "dataset_records": int(len(df)),
    "unique_dates": int(len(unique_dates)),
    "station_count": int(df["station"].nunique()),
    "features": FEATURES,
    "seasonal_features": [
        "target_month_sin",
        "target_month_cos",
        "target_day_sin",
        "target_day_cos"
    ],
    "fold_configuration": {
        "fold_count": FOLD_COUNT,
        "initial_training_ratio": INITIAL_TRAIN_RATIO,
        "development_ratio": DEVELOPMENT_RATIO,
        "validation_block_ratio": VALIDATION_BLOCK_RATIO,
        "final_test_period_reserved": True
    },
    "aggregate_results": aggregate_results,
    "best_ml_candidate": best_ml_name,
    "rolling_validation_winner": rolling_winner,
    "fold_results": fold_results,
    "important_notes": [
        "The final chronological test period was not used in this experiment.",
        "All validation folds occur after their respective training windows.",
        "Unseen-station metrics are reported separately.",
        "OneHotEncoder ignores unknown station categories during prediction.",
        "Seasonal features are derived from the next-day target date.",
        "Persistence predicts next-day PM2.5 using current-day PM2.5.",
        "Rolling validation results are experimental and do not replace production model selection."
    ]
}

with open(REPORT_PATH, "w", encoding="utf-8") as file:
    json.dump(report, file, indent=4)

print("\n" + "=" * 75)
print("ROLLING-ORIGIN EVALUATION COMPLETED")
print("=" * 75)
print("Best ML candidate:", best_ml_name)
print("Persistence MAE:", baseline_mae)
print("Best ML MAE:", best_ml_mae)
print("Rolling validation winner:", rolling_winner)
print("Report saved:", REPORT_PATH)
print("Existing production model was not modified.")
print("=" * 75)
