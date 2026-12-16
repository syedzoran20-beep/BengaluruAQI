import io
import json
import re
import time
import threading
import urllib.request
import urllib.error
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from backend.model_explainability import build_explainability_router


# ==================================================
# OPEN-METEO RESPONSE CACHE
# ==================================================

OPEN_METEO_CACHE = {}
OPEN_METEO_CACHE_LOCK = threading.Lock()
OPEN_METEO_CACHE_TTL = 900

_original_urlopen = urllib.request.urlopen


def cached_urlopen(url, *args, **kwargs):
    url_string = (
        url.full_url
        if hasattr(url, "full_url")
        else str(url)
    )

    if "open-meteo.com" not in url_string:
        return _original_urlopen(url, *args, **kwargs)

    now = time.time()

    with OPEN_METEO_CACHE_LOCK:
        cached = OPEN_METEO_CACHE.get(url_string)

        if cached and now - cached["time"] < OPEN_METEO_CACHE_TTL:
            return io.BytesIO(cached["data"])

    try:
        response = _original_urlopen(url, *args, **kwargs)

        with response:
            data = response.read()

        with OPEN_METEO_CACHE_LOCK:
            OPEN_METEO_CACHE[url_string] = {
                "data": data,
                "time": time.time()
            }

        return io.BytesIO(data)

    except urllib.error.HTTPError as error:
        if error.code == 429:
            with OPEN_METEO_CACHE_LOCK:
                cached = OPEN_METEO_CACHE.get(url_string)

            if cached:
                print("Open-Meteo: using cached response after HTTP 429")
                return io.BytesIO(cached["data"])

        raise

    except Exception:
        with OPEN_METEO_CACHE_LOCK:
            cached = OPEN_METEO_CACHE.get(url_string)

        if cached:
            print("Open-Meteo: using cached response after connection failure")
            return io.BytesIO(cached["data"])

        raise


urllib.request.urlopen = cached_urlopen


# ==================================================
# PROJECT PATHS
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

FRONTEND_DIR = BASE_DIR / "frontend"
CSS_DIR = FRONTEND_DIR / "css"
JS_DIR = FRONTEND_DIR / "js"
ASSETS_DIR = FRONTEND_DIR / "assets"

PROCESSED_DIR = BASE_DIR / "datasets" / "processed"
REPORT_DIR = BASE_DIR / "reports"

POLLUTION_PATH = PROCESSED_DIR / "daily_station_pm25.csv"
FORECAST_DATA_PATH = PROCESSED_DIR / "next_day_pm25_dataset.csv"
WEATHER_PATH = PROCESSED_DIR / "daily_weather.csv"
REPORT_PATH = REPORT_DIR / "model_results.json"


# ==================================================
# APPLICATION
# ==================================================

app = FastAPI(
    title="Bengaluru Air Quality Forecasting API",
    description=(
        "Historical PM2.5 analytics, station comparison, "
        "pollution anomaly intelligence and forecasting"
    ),
    version="2.2.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/css", StaticFiles(directory=str(CSS_DIR)), name="css")
app.mount("/js", StaticFiles(directory=str(JS_DIR)), name="js")
app.mount("/assets", StaticFiles(directory=str(ASSETS_DIR)), name="assets")


# ==================================================
# LOAD DATA
# ==================================================

def load_csv(path):
    if not path.exists():
        raise FileNotFoundError(
            f"Required dataset not found: {path}"
        )

    df = pd.read_csv(path)

    if "date" in df.columns:
        df["date"] = pd.to_datetime(
            df["date"],
            errors="coerce"
        )

    return df


pollution_df = load_csv(POLLUTION_PATH)
forecast_df = load_csv(FORECAST_DATA_PATH)
weather_df = load_csv(WEATHER_PATH)

pollution_df = pollution_df.dropna(
    subset=["date", "station", "pm25"]
).copy()

forecast_df = forecast_df.dropna(
    subset=["date", "station", "target_next_day_pm25"]
).copy()

weather_df = weather_df.dropna(
    subset=["date"]
).copy()

pollution_df["pm25"] = pd.to_numeric(
    pollution_df["pm25"],
    errors="coerce"
)

pollution_df = pollution_df.dropna(
    subset=["pm25"]
)

pollution_df = pollution_df.sort_values(
    ["station", "date"]
).reset_index(drop=True)

forecast_df = forecast_df.sort_values(
    "date"
).reset_index(drop=True)

weather_df = weather_df.sort_values(
    "date"
).reset_index(drop=True)


# ==================================================
# METRICS
# ==================================================

def load_metrics():
    if not REPORT_PATH.exists():
        return {}

    with open(
        REPORT_PATH,
        "r",
        encoding="utf-8"
    ) as file:
        return json.load(file)


metrics = load_metrics()

baseline_metrics = metrics.get(
    "baseline_test_results",
    {}
)

ml_metrics = metrics.get(
    "ml_test_results",
    metrics.get("test_results", {})
)


# ==================================================
# HELPER FUNCTIONS
# ==================================================

def safe_float(value):
    if value is None or pd.isna(value):
        return None

    return round(float(value), 2)


def get_station_data(station):
    rows = forecast_df[
        forecast_df["station"] == station
    ]

    if rows.empty:
        raise HTTPException(
            status_code=404,
            detail=f"No forecasting records found for {station}"
        )

    return rows.sort_values("date")


def validate_station(station):
    available = (
        pollution_df["station"]
        .dropna()
        .unique()
        .tolist()
    )

    if station not in available:
        raise HTTPException(
            status_code=404,
            detail={
                "message": f"No historical data found for {station}",
                "available_stations": sorted(available)
            }
        )


def pm25_category(value):
    if value <= 30:
        return "Good"
    if value <= 60:
        return "Satisfactory"
    if value <= 90:
        return "Moderate"
    if value <= 120:
        return "Poor"
    if value <= 250:
        return "Very Poor"
    return "Severe"


def date_string(value):
    if value is None or pd.isna(value):
        return None

    return str(pd.to_datetime(value).date())



import time
import threading
import urllib.request
import json

# --------------------------------------------------
# OPEN-METEO RESPONSE CACHE
# --------------------------------------------------

OPEN_METEO_CACHE = {}
OPEN_METEO_CACHE_LOCK = threading.Lock()
OPEN_METEO_REQUEST_LOCK = threading.Lock()

OPEN_METEO_CACHE_DURATION = 1800  # 30 minutes


def fetch_open_meteo_json(url):

    cache_key = url
    current_time = time.time()

    # Check cache first
    with OPEN_METEO_CACHE_LOCK:
        cached_entry = OPEN_METEO_CACHE.get(cache_key)

        if cached_entry:
            cache_age = current_time - cached_entry["timestamp"]

            if cache_age < OPEN_METEO_CACHE_DURATION:
                print(f"Open-Meteo cache hit ({int(cache_age)} seconds old)")
                return cached_entry["data"]

    # Allow only one Open-Meteo request at a time
    with OPEN_METEO_REQUEST_LOCK:

        # Check cache again because another request may have populated it
        with OPEN_METEO_CACHE_LOCK:
            cached_entry = OPEN_METEO_CACHE.get(cache_key)

            if cached_entry:
                cache_age = time.time() - cached_entry["timestamp"]

                if cache_age < OPEN_METEO_CACHE_DURATION:
                    print("Open-Meteo cache hit after waiting")
                    return cached_entry["data"]

        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "BengaluruAirQualityForecast/1.0"
            }
        )

        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                fresh_data = json.loads(
                    response.read().decode("utf-8")
                )

            with OPEN_METEO_CACHE_LOCK:
                OPEN_METEO_CACHE[cache_key] = {
                    "data": fresh_data,
                    "timestamp": time.time()
                }

            print("Open-Meteo fresh response cached successfully")

            return fresh_data

        except Exception as error:

            # Reuse the last successful response, even if expired
            with OPEN_METEO_CACHE_LOCK:
                cached_entry = OPEN_METEO_CACHE.get(cache_key)

            if cached_entry:
                print(f"Using stale Open-Meteo cache. Error: {error}")
                return cached_entry["data"]

            raise



# ==================================================
# ROUTES: MAIN
# ==================================================

@app.get("/")
def home():
    return FileResponse(
        FRONTEND_DIR / "index.html"
    )


@app.get("/api/health")
def health():
    return {
        "status": "online",
        "project": "Bengaluru Air Quality Forecasting",
        "pollution_records": int(len(pollution_df)),
        "forecast_records": int(len(forecast_df)),
        "stations": sorted(
            pollution_df["station"].unique().tolist()
        ),
        "latest_available_reading": date_string(
            pollution_df["date"].max()
        ),
        "data_type": "Historical dataset",
        "live_sensor_connected": False
    }


# ==================================================
# ROUTES: DASHBOARD
# ==================================================

@app.get("/api/dashboard")
def dashboard(
    station: str = Query("Bapuji Nagar")
):
    validate_station(station)

    coordinates = {
        "Bapuji Nagar": (12.959, 77.568),
        "BTM Layout": (12.916, 77.604),
        "Hombegowda Nagar": (12.94, 77.6),
        "Peenya": (13.03, 77.52),
        "Hebbal, Bengaluru - KSPCB": (13.035, 77.597),
        "Jayanagar 5th Block, Bengaluru - KSPCB": (12.925, 77.583),
        "Jigani, Bengaluru - KSPCB": (12.784, 77.632),
        "Kasturi Nagar, Bengaluru - KSPCB": (13.01, 77.66),
        "RVCE-Mailasandra, Bengaluru - KSPCB": (12.923, 77.5),
        "Shivapura_Peenya, Bengaluru - KSPCB": (13.067, 77.516),
        "Silk Board, Bengaluru - KSPCB": (12.917, 77.623)
    }

    latitude, longitude = coordinates[station]

    air_url = (
        "https://air-quality-api.open-meteo.com/v1/air-quality"
        f"?latitude={latitude}&longitude={longitude}"
        "&current=pm2_5&hourly=pm2_5"
        "&forecast_days=3&timezone=Asia%2FKolkata"
    )

    weather_url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={latitude}&longitude={longitude}"
        "&current=temperature_2m,relative_humidity_2m,"
        "apparent_temperature,precipitation,rain,showers,"
        "weather_code,cloud_cover,surface_pressure,"
        "wind_speed_10m,wind_direction_10m,wind_gusts_10m"
        "&hourly=temperature_2m,relative_humidity_2m,"
        "precipitation_probability,precipitation,wind_speed_10m"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
        "precipitation_sum,precipitation_probability_max,sunrise,sunset"
        "&forecast_days=3"
        "&timezone=Asia%2FKolkata"
    )

    # --------------------------------------------------
    # 1. FETCH WEATHER INDEPENDENTLY
    # --------------------------------------------------

    weather = None
    weather_error = None
    weather_live = False

    try:
        weather = fetch_open_meteo_json(weather_url)
        weather_live = True
        print(f"Live weather loaded successfully for {station}")

    except Exception as error:
        weather_error = str(error)
        print(f"Weather API unavailable: {weather_error}")

    # --------------------------------------------------
    # 2. FETCH AIR QUALITY INDEPENDENTLY
    # --------------------------------------------------

    air = None
    air_error = None
    air_live = False

    try:
        air = fetch_open_meteo_json(air_url)

        current_time = air["current"]["time"]
        current_pm25 = air["current"]["pm2_5"]

        hourly_times = air["hourly"]["time"]
        hourly_values = air["hourly"]["pm2_5"]

        future_values = [
            float(value)
            for timestamp, value in zip(
                hourly_times,
                hourly_values
            )
            if timestamp > current_time and value is not None
        ][:24]

        if current_pm25 is None or not future_values:
            raise ValueError(
                "The live air-quality provider returned incomplete data."
            )

        air_live = True

    except Exception as error:
        air_error = str(error)
        print(f"Air-quality API unavailable: {air_error}")

    # --------------------------------------------------
    # 3. PREPARE WEATHER DATA
    # --------------------------------------------------

    current_weather = {}
    hourly_weather = []
    daily_weather = []

    if weather_live and weather is not None:

        current_weather = weather.get("current", {})
        hourly_data = weather.get("hourly", {})
        daily_data = weather.get("daily", {})

        hourly_fields = [
            "temperature_2m",
            "relative_humidity_2m",
            "precipitation_probability",
            "precipitation",
            "wind_speed_10m"
        ]

        weather_current_time = current_weather.get("time")

        hourly_times = hourly_data.get("time", [])

        for index, timestamp in enumerate(hourly_times):

            if (
                weather_current_time
                and timestamp < weather_current_time
            ):
                continue

            item = {
                "time": timestamp
            }

            for field in hourly_fields:
                values = hourly_data.get(field, [])

                item[field] = (
                    safe_float(values[index])
                    if index < len(values)
                    else None
                )

            hourly_weather.append(item)

            if len(hourly_weather) >= 24:
                break

        daily_fields = [
            "weather_code",
            "temperature_2m_max",
            "temperature_2m_min",
            "precipitation_sum",
            "precipitation_probability_max",
            "sunrise",
            "sunset"
        ]

        daily_dates = daily_data.get("time", [])

        for index, forecast_date in enumerate(daily_dates):

            item = {
                "date": forecast_date
            }

            for field in daily_fields:
                values = daily_data.get(field, [])

                value = (
                    values[index]
                    if index < len(values)
                    else None
                )

                if field in ("sunrise", "sunset"):
                    item[field] = value
                else:
                    item[field] = safe_float(value)

            daily_weather.append(item)

        weather_source = "Open-Meteo Forecast API"
        weather_updated_at = current_weather.get("time")

    else:

        # Historical weather fallback
        weather_source = "Historical weather dataset"

        if not weather_df.empty:

            weather_row = weather_df.sort_values(
                "date"
            ).iloc[-1]

            current_weather = {
                "temperature_2m": safe_float(
                    weather_row.get("temperature_mean")
                ),
                "relative_humidity_2m": safe_float(
                    weather_row.get("humidity_mean")
                ),
                "wind_speed_10m": safe_float(
                    weather_row.get("wind_speed_mean")
                ),
                "precipitation": safe_float(
                    weather_row.get("precipitation_total")
                ),
                "surface_pressure": safe_float(
                    weather_row.get("surface_pressure_mean")
                ),
                "time": str(weather_row["date"])
            }

            weather_updated_at = str(weather_row["date"])

        else:
            weather_updated_at = None

    # --------------------------------------------------
    # 4. COMMON WEATHER RESPONSE FIELDS
    # --------------------------------------------------

    weather_fields = {
        "temperature": safe_float(
            current_weather.get("temperature_2m")
        ),
        "humidity": safe_float(
            current_weather.get("relative_humidity_2m")
        ),
        "wind_speed": safe_float(
            current_weather.get("wind_speed_10m")
        ),
        "precipitation": safe_float(
            current_weather.get("precipitation")
        ),
        "apparent_temperature": safe_float(
            current_weather.get("apparent_temperature")
        ),
        "surface_pressure": safe_float(
            current_weather.get("surface_pressure")
        ),
        "wind_direction": safe_float(
            current_weather.get("wind_direction_10m")
        ),
        "wind_gusts": safe_float(
            current_weather.get("wind_gusts_10m")
        ),
        "cloud_cover": safe_float(
            current_weather.get("cloud_cover")
        ),
        "weather_code": safe_float(
            current_weather.get("weather_code")
        ),
        "rain": safe_float(
            current_weather.get("rain")
        ),
        "showers": safe_float(
            current_weather.get("showers")
        ),
        "weather_updated_at": weather_updated_at,
        "hourly_weather": hourly_weather,
        "daily_weather": daily_weather,
        "weather_source": weather_source,
        "weather_live": weather_live
    }

    # --------------------------------------------------
    # 5. LIVE AIR QUALITY RESPONSE
    # --------------------------------------------------

    if air_live:

        prediction = sum(future_values) / len(future_values)
        lower = min(future_values)
        upper = max(future_values)

        tomorrow = (
            pd.Timestamp(current_time)
            + pd.Timedelta(days=1)
        ).date()

        return {
            "station": station,
            "data_date": current_time[:10],
            "updated_at": current_time,
            "target_date": str(tomorrow),

            "current_pm25": safe_float(current_pm25),
            "predicted_pm25": safe_float(prediction),
            "prediction_lower": safe_float(lower),
            "prediction_upper": safe_float(upper),

            "prediction_method": (
                "Open-Meteo hourly atmospheric model"
            ),

            "risk_status": pm25_category(prediction),

            **weather_fields,

            "forecast_note": (
                "Current PM2.5 and the average of the next 24 hourly "
                "modelled PM2.5 values from Open-Meteo. The displayed "
                "range is the minimum-to-maximum hourly forecast, not "
                "a formal confidence interval. These are model-based "
                "city-area estimates, not readings from a CPCB ground sensor."
            ),

            "data_source": "Open-Meteo Air Quality API",
            "live_data": True,
            "fallback_mode": False,
            "fallback_reason": None,
            "weather_error": weather_error
        }

    # --------------------------------------------------
    # 6. HISTORICAL PM2.5 FALLBACK
    # --------------------------------------------------

    historical_rows = pollution_df[
        pollution_df["station"] == station
    ].sort_values("date")

    if historical_rows.empty:
        raise HTTPException(
            status_code=404,
            detail="No historical readings available for this station."
        )

    latest = historical_rows.iloc[-1]

    historical_pm25 = safe_float(latest["pm25"])
    historical_date = pd.to_datetime(latest["date"])

    fallback_prediction = historical_pm25

    return {
        "station": station,

        "data_date": str(historical_date.date()),
        "updated_at": str(historical_date),
        "target_date": str(
            historical_date + pd.Timedelta(days=1)
        ),

        "current_pm25": historical_pm25,
        "predicted_pm25": fallback_prediction,
        "prediction_lower": fallback_prediction,
        "prediction_upper": fallback_prediction,

        "prediction_method": "Historical persistence baseline",
        "risk_status": pm25_category(fallback_prediction),

        **weather_fields,

        "forecast_note": (
            "The live air-quality service is unavailable. "
            "Showing the latest available historical PM2.5 observation "
            "and a simple persistence baseline, not a live PM2.5 forecast. "
            "Weather data is fetched independently and may still be live."
        ),

        "data_source": "Local historical pollution dataset",
        "live_data": False,
        "fallback_mode": True,
        "fallback_reason": air_error,
        "weather_error": weather_error
    }


# ==================================================
# ROUTES: HISTORICAL DATA
# ==================================================

@app.get("/api/history")
def history(
    station: str = Query("Bapuji Nagar"),
    days: int = Query(30, ge=1, le=3650)
):
    validate_station(station)

    rows = pollution_df[
        pollution_df["station"] == station
    ].copy()

    latest_date = rows["date"].max()

    start_date = latest_date - pd.Timedelta(
        days=days - 1
    )

    rows = rows[
        rows["date"] >= start_date
    ].sort_values("date")

    return {
        "station": station,
        "days_requested": days,
        "data_start": date_string(rows["date"].min()),
        "data_end": date_string(rows["date"].max()),
        "record_count": int(len(rows)),
        "labels": [
            date_string(value)
            for value in rows["date"]
        ],
        "values": [
            safe_float(value)
            for value in rows["pm25"]
        ]
    }


# ==================================================
# ROUTES: MODEL METRICS
# ==================================================

@app.get("/api/model-metrics")
def model_metrics():
    selected_method = metrics.get(
        "selected_forecasting_method",
        "Not available"
    )

    selected_ml_model = metrics.get(
        "selected_model"
    )

    validation_results = metrics.get(
        "validation_results",
        {}
    )

    return {
        "selected_forecasting_method": selected_method,
        "selected_ml_model": selected_ml_model,
        "validation": {
            "persistence": metrics.get(
                "baseline_validation_results",
                {}
            ),
            "best_ml_model": (
                validation_results.get(
                    selected_ml_model,
                    {}
                )
                if selected_ml_model
                else {}
            )
        },
        "selected_method_test": metrics.get(
            "test_results",
            {}
        ),
        "baseline": baseline_metrics,
        "ml_model_test": ml_metrics,
        "displayed_model": selected_method,
        "reason": (
            "The forecasting method was selected using validation MAE. "
            "The selected method and the best ML candidate are evaluated "
            "separately on the untouched chronological test set."
        )
    }


# ==================================================
# ROUTES: REVIEW 3 MODEL EVALUATION
# ==================================================

@app.get("/api/review3/evaluation")
def review3_evaluation():
    prediction_path = REPORT_DIR / "model_test_predictions.csv"
    importance_path = REPORT_DIR / "feature_importance.csv"
    station_path = REPORT_DIR / "station_test_comparison.csv"

    required = [prediction_path, importance_path, station_path]
    missing = [str(p.name) for p in required if not p.exists()]

    if missing:
        raise HTTPException(
            status_code=503,
            detail=f"Review 3 report files missing: {', '.join(missing)}"
        )

    try:
        predictions = pd.read_csv(prediction_path)
        importance = pd.read_csv(importance_path)
        stations = pd.read_csv(station_path)

        predictions["target_date"] = pd.to_datetime(
            predictions["target_date"], errors="coerce"
        )

        daily = (
            predictions.dropna(subset=["target_date"])
            .groupby("target_date", as_index=False)
            .agg({
                "actual_next_day_pm25": "mean",
                "baseline_prediction": "mean",
                "ml_prediction": "mean"
            })
            .sort_values("target_date")
            .tail(180)
        )

        daily["target_date"] = daily["target_date"].dt.strftime(
            "%Y-%m-%d"
        )

        importance = importance.sort_values(
            "importance_mean", ascending=False
        ).head(10)

        return {
            "test_period": {
                "start": "2024-10-03",
                "end": "2025-12-30",
                "samples": int(len(predictions))
            },
            "metrics": {
                "baseline": metrics.get("baseline_test_results", {}),
                "ml": metrics.get("ml_test_results", {})
            },
            "daily_predictions": daily.to_dict(orient="records"),
            "feature_importance": importance.to_dict(orient="records"),
            "station_comparison": stations.to_dict(orient="records")
        }

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Could not load Review 3 evaluation: {exc}"
        )


# ==================================================
# ROUTES: STATIONS
# ==================================================

@app.get("/api/stations")
def stations():
    result = []

    for station, group in pollution_df.groupby("station"):
        group = group.sort_values("date")
        latest = group.iloc[-1]

        result.append({
            "station": station,
            "latest_date": date_string(latest["date"]),
            "pm25": safe_float(latest["pm25"]),
            "category": pm25_category(
                float(latest["pm25"])
            ),
            "records": int(len(group))
        })

    return {
        "stations": sorted(
            result,
            key=lambda item: item["station"]
        )
    }


# ==================================================
# ROUTES: WEATHER
# ==================================================

@app.get("/api/weather")
def weather():
    if weather_df.empty:
        raise HTTPException(
            status_code=404,
            detail="No weather records available"
        )

    latest = weather_df.iloc[-1]

    return {
        "date": date_string(latest["date"]),
        "temperature": safe_float(
            latest.get("temperature_mean")
        ),
        "humidity": safe_float(
            latest.get("humidity_mean")
        ),
        "wind_speed": safe_float(
            latest.get("wind_speed_mean")
        ),
        "precipitation": safe_float(
            latest.get("precipitation_total")
        ),
        "pressure": safe_float(
            latest.get("surface_pressure_mean")
        )
    }


# ==================================================
# ROUTES: ANALYTICS OVERVIEW
# ==================================================

@app.get("/api/analytics/overview")
def analytics_overview():
    if pollution_df.empty:
        raise HTTPException(
            status_code=404,
            detail="No pollution records available"
        )

    latest_date = pollution_df["date"].max()
    earliest_date = pollution_df["date"].min()

    station_count = int(
        pollution_df["station"].nunique()
    )

    station_latest = []

    for station, group in pollution_df.groupby("station"):
        latest = group.sort_values("date").iloc[-1]

        station_latest.append({
            "station": station,
            "latest_date": date_string(latest["date"]),
            "pm25": safe_float(latest["pm25"]),
            "category": pm25_category(
                float(latest["pm25"])
            )
        })

    return {
        "dataset": {
            "type": "Historical observations",
            "pollution_records": int(len(pollution_df)),
            "weather_records": int(len(weather_df)),
            "forecast_records": int(len(forecast_df)),
            "station_count": station_count,
            "start_date": date_string(earliest_date),
            "latest_pollution_date": date_string(latest_date),
            "latest_weather_date": (
                date_string(weather_df["date"].max())
                if not weather_df.empty
                else None
            )
        },
        "pollution_statistics": {
            "mean_pm25": safe_float(
                pollution_df["pm25"].mean()
            ),
            "median_pm25": safe_float(
                pollution_df["pm25"].median()
            ),
            "minimum_pm25": safe_float(
                pollution_df["pm25"].min()
            ),
            "maximum_pm25": safe_float(
                pollution_df["pm25"].max()
            )
        },
        "station_latest_readings": sorted(
            station_latest,
            key=lambda item: item["station"]
        ),
        "live_sensor_connected": False
    }


# ==================================================
# ROUTES: STATION COMPARISON
# ==================================================

@app.get("/api/compare")
def compare_stations(
    days: int = Query(30, ge=1, le=3650)
):
    if pollution_df.empty:
        raise HTTPException(
            status_code=404,
            detail="No pollution records available"
        )

    end_date = pollution_df["date"].max()

    start_date = end_date - pd.Timedelta(
        days=days - 1
    )

    window = pollution_df[
        pollution_df["date"].between(
            start_date,
            end_date
        )
    ].copy()

    result = []

    for station in sorted(
        pollution_df["station"].unique()
    ):
        station_rows = window[
            window["station"] == station
        ].sort_values("date")

        all_station_rows = pollution_df[
            pollution_df["station"] == station
        ].sort_values("date")

        if all_station_rows.empty:
            continue

        latest = all_station_rows.iloc[-1]

        result.append({
            "station": station,
            "labels": [
                date_string(value)
                for value in station_rows["date"]
            ],
            "values": [
                safe_float(value)
                for value in station_rows["pm25"]
            ],
            "records_in_window": int(
                len(station_rows)
            ),
            "latest_date": date_string(
                latest["date"]
            ),
            "latest_pm25": safe_float(
                latest["pm25"]
            ),
            "latest_category": pm25_category(
                float(latest["pm25"])
            )
        })

    return {
        "days_requested": days,
        "window_start": date_string(start_date),
        "window_end": date_string(end_date),
        "stations": result,
        "note": (
            "Station series use a shared calendar window. "
            "A station may have fewer observations because its historical "
            "coverage differs. Missing dates are not filled with invented values."
        )
    }


# ==================================================
# ROUTES: WEATHER AND PM2.5 RELATIONSHIP
# ==================================================

@app.get("/api/weather-correlation")
def weather_correlation(
    station: str = Query(None),
    max_points: int = Query(600, ge=100, le=2000)
):
    pollution = pollution_df.copy()
    weather_data = weather_df.copy()

    if station:
        validate_station(station)

        pollution = pollution[
            pollution["station"] == station
        ].copy()

    weather_columns = [
        "temperature_mean",
        "humidity_mean",
        "wind_speed_mean",
        "precipitation_total",
        "surface_pressure_mean"
    ]

    available_weather_columns = [
        column
        for column in weather_columns
        if column in weather_data.columns
    ]

    if not available_weather_columns:
        raise HTTPException(
            status_code=500,
            detail="Expected weather columns were not found"
        )

    for column in available_weather_columns:
        weather_data[column] = pd.to_numeric(
            weather_data[column],
            errors="coerce"
        )

    pollution["pm25"] = pd.to_numeric(
        pollution["pm25"],
        errors="coerce"
    )

    merged = pd.merge(
        pollution[["date", "station", "pm25"]],
        weather_data[["date"] + available_weather_columns],
        on="date",
        how="inner"
    ).dropna(
        subset=["pm25"]
    )

    if merged.empty:
        return {
            "station": station,
            "records_used": 0,
            "correlations": {},
            "points": [],
            "note": (
                "No matching pollution and weather dates were found."
            )
        }

    correlations = {}

    for column in available_weather_columns:
        valid = merged[
            ["pm25", column]
        ].dropna()

        correlations[column] = (
            safe_float(
                valid["pm25"].corr(valid[column])
            )
            if len(valid) >= 3
            else None
        )

    chart_data = merged.sort_values("date")

    if len(chart_data) > max_points:
        step = max(
            1,
            len(chart_data) // max_points
        )

        chart_data = chart_data.iloc[
            ::step
        ].head(max_points)

    points = []

    for _, row in chart_data.iterrows():
        item = {
            "date": date_string(row["date"]),
            "station": row["station"],
            "pm25": safe_float(row["pm25"])
        }

        for column in available_weather_columns:
            item[column] = safe_float(
                row[column]
            )

        points.append(item)

    return {
        "station": station or "All stations",
        "records_used": int(len(merged)),
        "chart_points_returned": int(len(points)),
        "correlations": correlations,
        "points": points,
        "note": (
            "Pearson correlation describes linear association, not causation. "
            "Weather and pollution observations are matched by calendar date. "
            "Correlations across all stations may reflect differences between "
            "stations as well as changes over time."
        )
    }


# ==================================================
# ROUTES: DATA COVERAGE
# ==================================================

@app.get("/api/coverage")
def data_coverage():
    result = []

    for station, group in pollution_df.groupby("station"):
        group = group.sort_values("date")

        first_date = group["date"].min()
        last_date = group["date"].max()

        expected_days = int(
            (
                last_date.normalize()
                - first_date.normalize()
            ).days + 1
        )

        actual_records = int(
            group["date"].nunique()
        )

        missing_days = max(
            0,
            expected_days - actual_records
        )

        result.append({
            "station": station,
            "first_date": date_string(first_date),
            "latest_date": date_string(last_date),
            "actual_records": actual_records,
            "expected_calendar_days": expected_days,
            "missing_calendar_days": missing_days,
            "coverage_percent": safe_float(
                (actual_records / expected_days) * 100
            ) if expected_days else None
        })

    return {
        "stations": sorted(
            result,
            key=lambda item: item["station"]
        ),
        "note": (
            "Coverage is calculated using calendar days between the first "
            "and latest available station observations. Missing calendar "
            "days are not assumed to have zero pollution."
        )
    }


# ==================================================
# ROUTES: DATA QUALITY INTELLIGENCE
# ==================================================

@app.get("/api/data-quality")
def data_quality():
    """
    Summarises historical station coverage, source mix,
    observation density, data freshness and review flags.
    """

    today = (
        pd.Timestamp.now(tz="Asia/Kolkata")
        .normalize()
        .tz_localize(None)
    )

    station_results = []

    for station, group in pollution_df.groupby("station"):
        group = group.sort_values("date").copy()

        first_date = group["date"].min()
        latest_date = group["date"].max()

        expected_days = int(
            (
                latest_date.normalize()
                - first_date.normalize()
            ).days + 1
        )

        actual_days = int(
            group["date"].dt.normalize().nunique()
        )

        missing_days = max(
            0,
            expected_days - actual_days
        )

        days_since_latest = max(
            0,
            int(
                (
                    today - latest_date.normalize()
                ).days
            )
        )

        if days_since_latest <= 3:
            freshness_status = "recent"
        elif days_since_latest <= 14:
            freshness_status = "delayed"
        else:
            freshness_status = "historical"

        source_counts = {}

        if "source" in group.columns:
            source_counts = {
                str(key): int(value)
                for key, value in
                group["source"]
                .fillna("unknown")
                .value_counts()
                .items()
            }

        reading_stats = {
            "minimum": None,
            "median": None,
            "average": None,
            "maximum": None
        }

        if "reading_count" in group.columns:
            counts = pd.to_numeric(
                group["reading_count"],
                errors="coerce"
            ).dropna()

            if not counts.empty:
                reading_stats = {
                    "minimum": safe_float(counts.min()),
                    "median": safe_float(counts.median()),
                    "average": safe_float(counts.mean()),
                    "maximum": safe_float(counts.max())
                }

        high_readings = group[
            group["pm25"] > 300
        ].copy()

        review_dates = [
            {
                "date": date_string(row["date"]),
                "pm25": safe_float(row["pm25"])
            }
            for _, row in high_readings.nlargest(
                10,
                "pm25"
            ).iterrows()
        ]

        station_results.append({
            "station": station,
            "first_observation": date_string(first_date),
            "latest_observation": date_string(latest_date),
            "days_since_latest_observation": days_since_latest,
            "freshness_status": freshness_status,
            "recorded_days": actual_days,
            "expected_calendar_days": expected_days,
            "missing_calendar_days": missing_days,
            "coverage_percent": safe_float(
                actual_days / expected_days * 100
            ) if expected_days else None,
            "average_readings_per_recorded_day": reading_stats["average"],
            "reading_count": reading_stats,
            "source_counts": source_counts,
            "missing_daily_minimum_values": (
                int(group["minimum_pm25"].isna().sum())
                if "minimum_pm25" in group.columns
                else None
            ),
            "missing_daily_maximum_values": (
                int(group["maximum_pm25"].isna().sum())
                if "maximum_pm25" in group.columns
                else None
            ),
            "high_reading_review_count": int(
                len(high_readings)
            ),
            "high_reading_review_threshold": 300,
            "high_reading_review_examples": review_dates
        })

    station_results.sort(
        key=lambda item: item["station"]
    )

    return {
        "generated_at": pd.Timestamp.now(
            tz="Asia/Kolkata"
        ).isoformat(),
        "data_as_of_date": date_string(
            pollution_df["date"].max()
        ),
        "station_count": int(
            len(station_results)
        ),
        "total_daily_records": int(
            len(pollution_df)
        ),
        "freshness_definition": {
            "recent": (
                "Latest observation is within 3 calendar days"
            ),
            "delayed": (
                "Latest observation is 4 to 14 calendar days old"
            ),
            "historical": (
                "Latest observation is more than 14 calendar days old"
            )
        },
        "stations": station_results,
        "notes": [
            "Freshness describes the age of the latest observation in the loaded historical dataset; it does not imply a live sensor connection.",
            "Coverage is measured between each station's first and latest recorded dates. Missing days are not treated as zero pollution.",
            "Reading counts differ by source and sampling interval, so they should not be compared as identical measurement frequencies.",
            "PM2.5 values above 300 micrograms per cubic metre are flagged for review only. They are not automatically treated as invalid or removed.",
            "Missing daily minimum and maximum values do not mean the daily mean PM2.5 value is missing."
        ]
    }


# ==================================================
# ROUTES: POLLUTION ANOMALY INTELLIGENCE
# ==================================================

ANOMALY_METHODOLOGY = {
    "baseline": "Median of previous seven recorded observations",
    "minimum_baseline_records": 5,
    "detection_rules": [
        "Increase of at least 50% and 15 µg/m³",
        "Or robust anomaly score of at least 3.5 and increase of at least 10 µg/m³"
    ],
    "severity_rules": {
        "critical": "PM2.5 at least 150 µg/m³ and increase at least 25 µg/m³",
        "high": "PM2.5 at least 90 µg/m³ and increase at least 20 µg/m³",
        "medium": "PM2.5 at least 60 µg/m³ and increase at least 15 µg/m³",
        "moderate": "Detected anomaly below the above severity thresholds"
    },
    "limitations": [
        "Missing dates are not treated as zero.",
        "The baseline uses previous recorded observations, not necessarily consecutive calendar days.",
        "Weather context is daily, not hourly.",
        "An anomaly is not proof of adulteration or a specific pollution source.",
        "Reports are historical and do not represent live sensor alerts.",
        "Severity levels are project-specific triage categories, not official CPCB AQI categories."
    ]
}


def generate_anomaly_reports(station=None):
    """Generate explainable historical PM2.5 anomaly reports."""

    if pollution_df.empty:
        raise HTTPException(
            status_code=404,
            detail="No pollution records available"
        )

    all_pollution = pollution_df.copy()
    all_pollution["pm25"] = pd.to_numeric(
        all_pollution["pm25"],
        errors="coerce"
    )

    all_pollution = all_pollution.dropna(
        subset=["date", "station", "pm25"]
    )

    if station:
        validate_station(station)
        analysis_pollution = all_pollution[
            all_pollution["station"] == station
        ].copy()
    else:
        analysis_pollution = all_pollution.copy()

    station_groups = {
        name: group.sort_values("date").reset_index(drop=True)
        for name, group in all_pollution.groupby("station")
    }

    weather_columns = [
        "temperature_mean",
        "humidity_mean",
        "wind_speed_mean",
        "precipitation_total"
    ]

    weather_data = weather_df.copy()

    for column in weather_columns:
        if column in weather_data.columns:
            weather_data[column] = pd.to_numeric(
                weather_data[column],
                errors="coerce"
            )

    weather_lookup = {}

    if not weather_data.empty:
        for _, row in weather_data.iterrows():
            weather_lookup[row["date"]] = row

    reports = []

    for station_name, group in analysis_pollution.groupby("station"):
        group = group.sort_values("date").reset_index(drop=True)

        for index in range(7, len(group)):
            current = group.iloc[index]
            previous = group.iloc[index - 7:index]
            baseline_values = previous["pm25"].dropna()

            if len(baseline_values) < 5:
                continue

            current_value = float(current["pm25"])
            baseline = float(baseline_values.median())

            if baseline <= 0:
                continue

            difference = current_value - baseline

            if difference <= 0:
                continue

            percentage_change = (
                difference / baseline
            ) * 100

            deviations = (
                baseline_values - baseline
            ).abs()

            mad = float(deviations.median())

            robust_z = (
                0.6745 * difference / mad
                if mad > 0
                else (999.0 if difference >= 15 else 0.0)
            )

            percentage_rule = (
                percentage_change >= 50
                and difference >= 15
            )

            statistical_rule = (
                robust_z >= 3.5
                and difference >= 10
            )

            if not (percentage_rule or statistical_rule):
                continue

            observation_date = current["date"]
            date_text = date_string(observation_date)
            area_rises = []

            for other_name, other_group in station_groups.items():
                if other_name == station_name:
                    continue

                other_history = other_group[
                    other_group["date"] < observation_date
                ].tail(7)

                other_today = other_group[
                    other_group["date"] == observation_date
                ]

                if len(other_history) < 5 or other_today.empty:
                    continue

                other_baseline = float(
                    other_history["pm25"].median()
                )

                other_value = float(
                    other_today.iloc[0]["pm25"]
                )

                if other_baseline <= 0:
                    continue

                other_change = (
                    (other_value - other_baseline)
                    / other_baseline
                ) * 100

                if other_change >= 30:
                    area_rises.append({
                        "station": other_name,
                        "pm25": safe_float(other_value),
                        "increase_percent": safe_float(other_change)
                    })

            weather_context = {}

            weather_row = weather_lookup.get(
                observation_date
            )

            if weather_row is not None:
                for column in weather_columns:
                    if column in weather_row.index:
                        weather_context[column] = safe_float(
                            weather_row[column]
                        )

            if current_value >= 150 and difference >= 25:
                severity = "critical"
            elif (
                current_value >= 90
                and difference >= 20
                and (percentage_change >= 50 or robust_z >= 3.5)
            ):
                severity = "high"
            elif (
                current_value >= 60
                and difference >= 15
                and (percentage_change >= 50 or robust_z >= 3.5)
            ):
                severity = "medium"
            else:
                severity = "moderate"

            explanations = [
                f"PM2.5 was {safe_float(current_value)} µg/m³, compared with a recent seven-record median of {safe_float(baseline)} µg/m³.",
                f"This represents a {safe_float(percentage_change)}% increase ({safe_float(difference)} µg/m³)."
            ]

            if area_rises:
                explanations.append(
                    f"{len(area_rises)} other station(s) also showed an increase of at least 30% on this date. This may indicate a wider-area pollution episode."
                )
            else:
                explanations.append(
                    "No comparable increase was identified at the other stations with sufficient historical records on this date."
                )

            wind = weather_context.get("wind_speed_mean")
            humidity = weather_context.get("humidity_mean")
            rainfall = weather_context.get("precipitation_total")

            if wind is not None:
                explanations.append(
                    f"Recorded daily mean wind speed was {wind} km/h. Wind conditions can influence pollutant dispersion."
                )

            if humidity is not None:
                explanations.append(
                    f"Recorded daily mean humidity was {humidity}%."
                )

            if rainfall is not None:
                explanations.append(
                    f"Recorded daily precipitation was {rainfall} mm."
                )

            station_key = str(
                current.get("station_key", station_name)
            )

            report_id = (
                f"ANOM-{station_key}-"
                f"{observation_date.strftime('%Y%m%d')}"
            )

            reading_count = current.get("reading_count")

            reading_count = (
                int(reading_count)
                if pd.notna(reading_count)
                else None
            )

            reports.append({
                "report_id": report_id,
                "date": date_text,
                "station": station_name,
                "pm25": safe_float(current_value),
                "unit": "µg/m³",
                "baseline_pm25": safe_float(baseline),
                "increase_pm25": safe_float(difference),
                "increase_percent": safe_float(percentage_change),
                "robust_anomaly_score": safe_float(robust_z),
                "severity": severity,
                "status": "REVIEW REQUIRED",
                "analysis_type": "Historical explainable rule-based anomaly analysis",
                "evidence": {
                    "baseline_method": "Median of previous seven recorded observations",
                    "baseline_records": int(len(baseline_values)),
                    "other_station_increases": area_rises,
                    "other_station_count": int(len(area_rises)),
                    "weather": weather_context,
                    "source": str(current.get("source", "unknown")),
                    "reading_count": reading_count
                },
                "explanation": " ".join(explanations),
                "possible_contributors": (
                    "Weather conditions and wider-area pollution patterns may provide useful context. "
                    "These observations cannot establish the exact pollution source or prove causation."
                ),
                "recommended_action": (
                    "Verify the original station observation, inspect nearby station readings and review "
                    "local activity before attributing a pollution source."
                )
            })

    reports.sort(
        key=lambda item: (
            item["date"],
            item["increase_percent"]
        ),
        reverse=True
    )

    return reports


def _parse_report_date(value, field_name):
    parsed = pd.to_datetime(
        value,
        errors="coerce"
    )

    if pd.isna(parsed):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {field_name}. Use YYYY-MM-DD."
        )

    normalized = parsed.strftime("%Y-%m-%d")

    if str(value) != normalized:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {field_name}. Use YYYY-MM-DD."
        )

    return normalized


def filter_anomaly_reports(
    reports,
    date=None,
    start_date=None,
    end_date=None,
    severity=None
):
    """Filter generated reports after baseline analysis."""

    if date and (start_date or end_date):
        raise HTTPException(
            status_code=400,
            detail="Use either date or a date range, not both."
        )

    start_text = (
        _parse_report_date(start_date, "start_date")
        if start_date else None
    )

    end_text = (
        _parse_report_date(end_date, "end_date")
        if end_date else None
    )

    if date:
        target = _parse_report_date(date, "date")

        reports = [
            report for report in reports
            if report["date"] == target
        ]

    if start_text:
        reports = [
            report for report in reports
            if report["date"] >= start_text
        ]

    if end_text:
        reports = [
            report for report in reports
            if report["date"] <= end_text
        ]

    if start_text and end_text and start_text > end_text:
        raise HTTPException(
            status_code=400,
            detail="start_date cannot be after end_date."
        )

    if severity:
        severity = severity.lower()

        allowed = {
            "moderate",
            "medium",
            "high",
            "critical"
        }

        if severity not in allowed:
            raise HTTPException(
                status_code=400,
                detail="Invalid severity. Use moderate, medium, high or critical."
            )

        reports = [
            report for report in reports
            if report["severity"] == severity
        ]

    return reports


@app.get("/api/anomalies")
def pollution_anomalies(
    station: str = Query(None),
    limit: int = Query(100, ge=1, le=10000),
    offset: int = Query(0, ge=0),
    date: str = Query(None),
    start_date: str = Query(None),
    end_date: str = Query(None),
    severity: str = Query(None)
):
    if station:
        validate_station(station)

    reports = generate_anomaly_reports(station)

    reports = filter_anomaly_reports(
        reports,
        date,
        start_date,
        end_date,
        severity
    )

    total = len(reports)
    page = reports[offset:offset + limit]

    return {
        "generated_at": pd.Timestamp.now(
            tz="Asia/Kolkata"
        ).isoformat(),
        "data_as_of_date": date_string(
            pollution_df["date"].max()
        ),
        "data_type": "Historical observations",
        "total_anomalies": total,
        "returned_reports": page,
        "offset": offset,
        "limit": limit,
        "has_more": offset + len(page) < total,
        "methodology": ANOMALY_METHODOLOGY
    }


# ==================================================
# ROUTES: DAILY ANOMALY CALENDAR
# ==================================================

@app.get("/api/anomalies/daily-summary")
def anomaly_daily_summary(
    start_date: str = Query(None),
    end_date: str = Query(None),
    station: str = Query(None)
):
    """Return every calendar day in range, including zero-anomaly days."""

    if pollution_df.empty:
        raise HTTPException(
            status_code=404,
            detail="No pollution records available"
        )

    if station:
        validate_station(station)

    first_text = (
        _parse_report_date(start_date, "start_date")
        if start_date
        else date_string(pollution_df["date"].min())
    )

    last_text = (
        _parse_report_date(end_date, "end_date")
        if end_date
        else date_string(pollution_df["date"].max())
    )

    first_date = pd.Timestamp(first_text)
    last_date = pd.Timestamp(last_text)

    if first_date > last_date:
        raise HTTPException(
            status_code=400,
            detail="start_date cannot be after end_date."
        )

    if (last_date - first_date).days > 3660:
        raise HTTPException(
            status_code=400,
            detail="Requested date range is too large (maximum 10 years)."
        )

    reports = generate_anomaly_reports(station)

    reports = [
        report for report in reports
        if first_text <= report["date"] <= last_text
    ]

    by_date = {}

    for report in reports:
        day = report["date"]

        if day not in by_date:
            by_date[day] = {
                "total_anomalies": 0,
                "moderate": 0,
                "medium": 0,
                "high": 0,
                "critical": 0
            }

        by_date[day]["total_anomalies"] += 1
        by_date[day][report["severity"]] += 1

    daily = []

    for day in pd.date_range(
        first_date,
        last_date,
        freq="D"
    ):
        day_text = day.strftime("%Y-%m-%d")

        counts = by_date.get(
            day_text,
            {
                "total_anomalies": 0,
                "moderate": 0,
                "medium": 0,
                "high": 0,
                "critical": 0
            }
        )

        daily.append({
            "date": day_text,
            **counts
        })

    return {
        "start_date": first_text,
        "end_date": last_text,
        "days_included": len(daily),
        "total_anomalies": len(reports),
        "station": station or "All stations",
        "daily_summary": daily
    }


# ==================================================
# ROUTES: ANOMALY REPORT CSV EXPORT
# ==================================================

ANOMALY_EXPORT_COLUMNS = [
    "report_id",
    "date",
    "station",
    "pm25",
    "unit",
    "baseline_pm25",
    "increase_pm25",
    "increase_percent",
    "robust_anomaly_score",
    "severity",
    "status",
    "analysis_type",
    "explanation",
    "possible_contributors",
    "recommended_action",
    "evidence"
]


def anomaly_csv_response(reports, filename):
    rows = []

    for report in reports:
        row = report.copy()

        row["evidence"] = json.dumps(
            row.get("evidence", {}),
            ensure_ascii=False
        )

        rows.append(row)

    output = io.StringIO(newline="")

    pd.DataFrame(
        rows,
        columns=ANOMALY_EXPORT_COLUMNS
    ).to_csv(
        output,
        index=False
    )

    csv_bytes = output.getvalue().encode("utf-8-sig")

    return StreamingResponse(
        iter([csv_bytes]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


@app.get("/api/export/anomalies.csv")
def export_anomalies(
    station: str = Query(None),
    date: str = Query(None),
    start_date: str = Query(None),
    end_date: str = Query(None),
    severity: str = Query(None)
):
    if station:
        validate_station(station)

    reports = generate_anomaly_reports(station)

    reports = filter_anomaly_reports(
        reports,
        date,
        start_date,
        end_date,
        severity
    )

    if date:
        suffix = f"_{date}"
    elif start_date or end_date:
        suffix = f"_{start_date or 'start'}_to_{end_date or 'end'}"
    else:
        suffix = "_complete_archive"

    if station:
        safe_station = re.sub(
            r"[^A-Za-z0-9_-]+",
            "_",
            station
        ).strip("_")

        suffix = f"_{safe_station}{suffix}"

    return anomaly_csv_response(
        reports,
        f"bengaluru_anomaly_reports{suffix}.csv"
    )


@app.get("/api/export/anomalies/daily-summary.csv")
def export_daily_anomaly_summary(
    start_date: str = Query(None),
    end_date: str = Query(None),
    station: str = Query(None)
):
    summary = anomaly_daily_summary(
        start_date=start_date,
        end_date=end_date,
        station=station
    )

    output = io.StringIO(newline="")

    pd.DataFrame(
        summary["daily_summary"]
    ).to_csv(
        output,
        index=False
    )

    csv_bytes = output.getvalue().encode("utf-8-sig")

    return StreamingResponse(
        iter([csv_bytes]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (
                'attachment; filename="bengaluru_daily_anomaly_summary.csv"'
            )
        }
    )


# ==================================================
# ROUTES: HISTORICAL CSV EXPORT
# ==================================================

@app.get("/api/export/history.csv")
def export_history(
    station: str = Query("Bapuji Nagar"),
    days: int = Query(365, ge=1, le=3650)
):
    validate_station(station)

    rows = pollution_df[
        pollution_df["station"] == station
    ].copy()

    latest_date = rows["date"].max()

    start_date = latest_date - pd.Timedelta(
        days=days - 1
    )

    rows = rows[
        rows["date"] >= start_date
    ].sort_values("date")

    export_columns = [
        column
        for column in [
            "date",
            "station",
            "pm25",
            "reading_count",
            "source",
            "minimum_pm25",
            "maximum_pm25"
        ]
        if column in rows.columns
    ]

    output = io.StringIO()

    rows[export_columns].to_csv(
        output,
        index=False
    )

    filename_station = re.sub(
        r"[^A-Za-z0-9_-]+",
        "_",
        station
    )

    filename = (
        f"{filename_station}_pm25_history.csv"
    )

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"'
            )
        }
    )


# ==================================================
# STARTUP
# ==================================================

@app.on_event("startup")
def startup_message():

    print("\n" + "=" * 60)
    print("BENGALURU AIR API STARTED")
    print("=" * 60)

    print(
        "Pollution records:",
        len(pollution_df)
    )

    print(
        "Forecast records:",
        len(forecast_df)
    )

    print(
        "Weather records:",
        len(weather_df)
    )

    print(
        "Stations:",
        pollution_df["station"].nunique()
    )

    print(
        "Latest pollution data:",
        pollution_df["date"].max().date()
    )

    print(
        "Dashboard: http://127.0.0.1:8000"
    )

    print(
        "API documentation: http://127.0.0.1:8000/docs"
    )

    print(
        "Anomaly API: http://127.0.0.1:8000/api/anomalies"
    )

    print(
        "Anomaly CSV: http://127.0.0.1:8000/api/export/anomalies.csv"
    )

    print("=" * 60)


# ==================================================
# MODEL EXPLAINABILITY ROUTER
# ==================================================

app.include_router(
    build_explainability_router(
        pollution_df,
        forecast_df,
        weather_df,
        safe_float,
        date_string
    )
)


# ==================================================
# RUN APPLICATION
# ==================================================

if __name__ == "__main__":

    import uvicorn

    uvicorn.run(
        "backend.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True
    )

@app.get("/api/test-weather")
def test_weather():

    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=12.9716"
        "&longitude=77.5946"
        "&current=temperature_2m"
        "&timezone=Asia%2FKolkata"
    )

    try:
        data = fetch_open_meteo_json(url)

        return {
            "success": True,
            "weather": data.get("current"),
            "source": "Open-Meteo"
        }

    except urllib.error.HTTPError as error:
        return {
            "success": False,
            "status": error.code,
            "headers": dict(error.headers),
            "response": error.read().decode("utf-8", errors="replace")
        }

    except Exception as error:
        return {
            "success": False,
            "error": str(error)
        }