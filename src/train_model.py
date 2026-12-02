import json
import os
import warnings
from datetime import datetime

import joblib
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

warnings.filterwarnings("ignore")

# --------------------------------------------------
# PATHS
# --------------------------------------------------

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_PATH = os.path.join(
    BASE_DIR, "datasets", "processed", "next_day_pm25_dataset.csv"
)

MODEL_DIR = os.path.join(BASE_DIR, "models")
REPORT_DIR = os.path.join(BASE_DIR, "reports")

os.makedirs(MODEL_DIR, exist_ok=True)
os.makedirs(REPORT_DIR, exist_ok=True)

MODEL_PATH = os.path.join(MODEL_DIR, "best_pm25_model.joblib")
REPORT_PATH = os.path.join(REPORT_DIR, "model_results.json")

# --------------------------------------------------
# FEATURES
# --------------------------------------------------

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
]

CATEGORICAL_FEATURES = ["station_key"]

FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
TARGET = "target_next_day_pm25"

# --------------------------------------------------
# LOAD DATA
# --------------------------------------------------

print("\n" + "=" * 70)
print("BENGALURU AIR QUALITY - MODEL TRAINING")
print("=" * 70)

df = pd.read_csv(DATA_PATH)
df["date"] = pd.to_datetime(df["date"])

df = df.sort_values(["date", "station"]).reset_index(drop=True)

required = FEATURES + [TARGET, "date", "station"]

missing_columns = [c for c in required if c not in df.columns]
if missing_columns:
    raise ValueError(f"Missing required columns: {missing_columns}")

if df[required].isnull().any().any():
    raise ValueError("Missing values found in model features or target.")

print("\nDataset records:", len(df))
print("Stations:", df["station"].nunique())
print("Date range:", df["date"].min().date(), "to", df["date"].max().date())
print("Scikit-learn version:", sklearn.__version__)

# --------------------------------------------------
# CHRONOLOGICAL SPLIT BY UNIQUE CALENDAR DATE
# --------------------------------------------------

unique_dates = np.array(sorted(df["date"].unique()))

train_end = int(len(unique_dates) * 0.70)
validation_end = int(len(unique_dates) * 0.85)

train_dates = set(unique_dates[:train_end])
validation_dates = set(unique_dates[train_end:validation_end])
test_dates = set(unique_dates[validation_end:])

train_df = df[df["date"].isin(train_dates)].copy()
validation_df = df[df["date"].isin(validation_dates)].copy()
test_df = df[df["date"].isin(test_dates)].copy()

print("\nCHRONOLOGICAL DATA SPLIT")
print("-" * 50)

for name, part in [
    ("Training", train_df),
    ("Validation", validation_df),
    ("Testing", test_df),
]:
    print(
        f"{name:12} | {len(part):5} rows | "
        f"{part['date'].min().date()} to {part['date'].max().date()}"
    )

if train_df.empty or validation_df.empty or test_df.empty:
    raise ValueError("One of the chronological data splits is empty.")

X_train = train_df[FEATURES]
y_train = train_df[TARGET]

X_val = validation_df[FEATURES]
y_val = validation_df[TARGET]

X_test = test_df[FEATURES]
y_test = test_df[TARGET]

# --------------------------------------------------
# PREPROCESSING
# --------------------------------------------------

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

def create_preprocessor():
    return ColumnTransformer(
        transformers=[
            ("numeric", SimpleImputer(strategy="median"), NUMERIC_FEATURES),
            ("station", encoder, CATEGORICAL_FEATURES),
        ],
        remainder="drop"
    )

# --------------------------------------------------
# EVALUATION FUNCTION
# --------------------------------------------------

def evaluate(actual, predicted):
    return {
        "MAE": round(float(mean_absolute_error(actual, predicted)), 3),
        "RMSE": round(float(np.sqrt(mean_squared_error(actual, predicted))), 3),
        "R2": round(float(r2_score(actual, predicted)), 4),
    }

# --------------------------------------------------
# BASELINE
# --------------------------------------------------

baseline_validation = evaluate(
    y_val,
    validation_df["pm25"]
)

baseline_test = evaluate(
    y_test,
    test_df["pm25"]
)

print("\nPERSISTENCE BASELINE")
print("Validation:", baseline_validation)
print("Test:", baseline_test)

# --------------------------------------------------
# MODELS
# --------------------------------------------------

models = {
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
    ),
}

validation_results = {}
trained_models = {}

print("\nTRAINING AND VALIDATION")
print("=" * 70)

for name, estimator in models.items():
    print(f"\nTraining {name}...")

    pipeline = Pipeline([
        ("preprocessor", create_preprocessor()),
        ("model", estimator)
    ])

    pipeline.fit(X_train, y_train)

    predictions = pipeline.predict(X_val)
    predictions = np.maximum(predictions, 0)

    results = evaluate(y_val, predictions)

    validation_results[name] = results
    trained_models[name] = pipeline

    print("Validation results:", results)

# --------------------------------------------------
# SELECT BEST ML MODEL USING VALIDATION MAE
# --------------------------------------------------

best_ml_name = min(
    validation_results,
    key=lambda name: validation_results[name]["MAE"]
)

print("\nBest ML candidate:", best_ml_name)

# --------------------------------------------------
# REFIT BEST ML MODEL ON TRAINING + VALIDATION
# --------------------------------------------------

combined_train = pd.concat(
    [train_df, validation_df],
    ignore_index=True
)

best_model = Pipeline([
    ("preprocessor", create_preprocessor()),
    ("model", models[best_ml_name])
])

print("\nRefitting best ML candidate on training + validation data...")

best_model.fit(
    combined_train[FEATURES],
    combined_train[TARGET]
)

# --------------------------------------------------
# COMPARE PERSISTENCE AND ML USING VALIDATION RESULTS
# --------------------------------------------------

ml_test_predictions = np.maximum(
    best_model.predict(X_test),
    0
)

ml_test_results = evaluate(y_test, ml_test_predictions)

if baseline_validation["MAE"] <= validation_results[best_ml_name]["MAE"]:
    selected_forecasting_method = "Persistence Baseline"
    test_predictions = test_df["pm25"].to_numpy()
else:
    selected_forecasting_method = best_ml_name
    test_predictions = ml_test_predictions

test_results = evaluate(y_test, test_predictions)

print("\n" + "=" * 70)
print("SELECTED FORECASTING METHOD:", selected_forecasting_method)
print("=" * 70)

print("\nVALIDATION COMPARISON")
print("Persistence:", baseline_validation)
print("Best ML:", validation_results[best_ml_name])

print("\nFINAL UNSEEN TEST RESULTS - SELECTED METHOD")
print(test_results)

print("\nUNSEEN TEST RESULTS - BEST ML CANDIDATE")
print(ml_test_results)

print("\nPERSISTENCE TEST RESULTS")
print(baseline_test)

# --------------------------------------------------
# STATION-WISE TEST RESULTS - SELECTED METHOD
# --------------------------------------------------

station_results = {}
ml_station_results = {}

test_output = test_df[["station", "date", TARGET]].copy()
test_output["prediction"] = test_predictions
test_output["ml_prediction"] = ml_test_predictions

for station, group in test_output.groupby("station"):
    station_results[station] = evaluate(
        group[TARGET],
        group["prediction"]
    )

    ml_station_results[station] = evaluate(
        group[TARGET],
        group["ml_prediction"]
    )

print("\nSTATION-WISE TEST PERFORMANCE - SELECTED METHOD")
print("-" * 50)

for station, results in station_results.items():
    print(station, results)

# SAVE MODEL
# --------------------------------------------------

joblib.dump(best_model, MODEL_PATH)

# --------------------------------------------------
# SAVE RESULTS
# --------------------------------------------------

report = {
    "project": "Bengaluru Air Quality Forecasting",
    "target": "Next-day PM2.5",
    "created_at": datetime.now().isoformat(timespec="seconds"),
    "dataset_records": int(len(df)),
    "unique_dates": int(len(unique_dates)),
    "features": FEATURES,
    "split": {
        "training": int(len(train_df)),
        "validation": int(len(validation_df)),
        "testing": int(len(test_df)),
        "training_start": str(train_df["date"].min().date()),
        "training_end": str(train_df["date"].max().date()),
        "validation_start": str(validation_df["date"].min().date()),
        "validation_end": str(validation_df["date"].max().date()),
        "testing_start": str(test_df["date"].min().date()),
        "testing_end": str(test_df["date"].max().date()),
    },
    "validation_results": {
        **validation_results,
        "Persistence Baseline": baseline_validation,
    },
    "selected_model": best_ml_name,
    "selected_forecasting_method": selected_forecasting_method,
    "baseline_validation_results": baseline_validation,
    "baseline_test_results": baseline_test,
    "ml_test_results": ml_test_results,
    "test_results": test_results,
    "station_test_results": station_results,
    "ml_station_test_results": ml_station_results,
    "model_path": "models/best_pm25_model.joblib",
}

with open(REPORT_PATH, "w", encoding="utf-8") as file:
    json.dump(report, file, indent=4)

print("\n" + "=" * 70)
print("MODEL TRAINING COMPLETED")
print("=" * 70)
print("Selected ML candidate:", best_ml_name)
print("Selected forecasting method:", selected_forecasting_method)
print("Model saved:", MODEL_PATH)
print("Report saved:", REPORT_PATH)
print("=" * 70)
