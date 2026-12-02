import csv
import json
import math
from pathlib import Path
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


# ============================================================
# PROJECT PATHS AND SETTINGS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent

POLLUTION_DIR = BASE_DIR / "datasets" / "raw" / "pollution"
WEATHER_FILE = BASE_DIR / "datasets" / "raw" / "weather" / "bengaluru_weather_hourly.csv"

PROCESSED_DIR = BASE_DIR / "datasets" / "processed"
REPORT_DIR = BASE_DIR / "reports"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

IST = "Asia/Kolkata"

STATIONS = {
    "bapuji_nagar": {
        "name": "Bapuji Nagar",
        "old": "bapuji_nagar_2017_2023.csv",
        "new": "bapuji_nagar_2024_2025.csv",
    },
    "btm_layout": {
        "name": "BTM Layout",
        "old": "btm_layout_2017_2023.csv",
        "new": "btm_layout_2024_2025..csv",
    },
    "hombe_gowda": {
        "name": "Hombegowda Nagar",
        "old": "hombe_gowda_2017_2023.csv",
        "new": "hombe_gowda_2024_2025.csv",
    },
    "peenya": {
        "name": "Peenya",
        "old": "peenya_2017_2023.csv",
        "new": "peenya_2024_2025.csv",
    },
}

OLD_MIN_READINGS = 12
NEW_MIN_READINGS = 48
WEATHER_MIN_HOURS = 18


# ============================================================
# GENERAL HELPERS
# ============================================================

def parse_number(value):
    try:
        number = float(value)
        if math.isfinite(number) and number >= 0:
            return number
    except (ValueError, TypeError):
        pass

    return None


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, default=str)


# ============================================================
# PROCESS OLD MONTHLY POLLUTION FILES
# ============================================================

def process_old_file(path, station_key, station_name):
    daily_records = []
    current_month = None

    with open(path, "r", encoding="utf-8-sig",
              errors="replace", newline="") as file:

        reader = csv.reader(file)

        for row in reader:
            if not row or not row[0].strip():
                continue

            first = row[0].strip()

            if first == "Year":
                continue

            # Month heading, for example January-2017
            if "-" in first and any(char.isalpha() for char in first):
                try:
                    current_month = datetime.strptime(
                        first, "%B-%Y"
                    )
                except ValueError:
                    current_month = None
                continue

            if current_month is None:
                continue

            try:
                day = int(first)
                date = datetime(
                    current_month.year,
                    current_month.month,
                    day
                ).date()
            except (ValueError, TypeError):
                continue

            readings = [
                parse_number(value)
                for value in row[1:25]
            ]

            valid = [value for value in readings if value is not None]

            if len(valid) >= OLD_MIN_READINGS:
                daily_records.append({
                    "date": pd.Timestamp(date),
                    "station": station_name,
                    "station_key": station_key,
                    "pm25": float(np.mean(valid)),
                    "reading_count": len(valid),
                    "source": "historical_hourly",
                })

    return pd.DataFrame(daily_records)


# ============================================================
# PROCESS NEW 15-MINUTE POLLUTION FILES
# ============================================================

def process_new_file(path, station_key, station_name):
    df = pd.read_csv(
        path,
        encoding="utf-8-sig",
        low_memory=False
    )

    pm_column = next(
        (
            column for column in df.columns
            if str(column).strip().casefold().startswith("pm2.5")
        ),
        None
    )

    timestamp_column = next(
        (
            column for column in df.columns
            if str(column).strip().casefold() == "timestamp"
        ),
        None
    )

    if pm_column is None or timestamp_column is None:
        raise ValueError(
            f"Required columns not found in {path.name}"
        )

    timestamps = pd.to_datetime(
        df[timestamp_column],
        errors="coerce",
        utc=True
    ).dt.tz_convert(IST)

    pm_values = pd.to_numeric(
        df[pm_column],
        errors="coerce"
    )

    valid_mask = (
        timestamps.notna()
        & pm_values.notna()
        & np.isfinite(pm_values)
        & (pm_values >= 0)
    )

    clean = pd.DataFrame({
        "date": timestamps.dt.date,
        "pm25": pm_values,
        "valid": valid_mask,
    })

    clean = clean[valid_mask].copy()

    clean["date"] = pd.to_datetime(clean["date"])

    daily = (
        clean.groupby("date")
        .agg(
            pm25=("pm25", "mean"),
            reading_count=("pm25", "count"),
            minimum_pm25=("pm25", "min"),
            maximum_pm25=("pm25", "max"),
        )
        .reset_index()
    )

    # Require at least 48 valid 15-minute observations per day.
    daily = daily[daily["reading_count"] >= NEW_MIN_READINGS].copy()

    daily["station"] = station_name
    daily["station_key"] = station_key
    daily["source"] = "new_15min"

    return daily


# ============================================================
# LOAD ALL POLLUTION STATIONS
# ============================================================

def load_pollution():
    all_frames = []
    station_report = {}

    for key, details in STATIONS.items():
        print(f"\nProcessing station: {details['name']}")

        old_path = POLLUTION_DIR / details["old"]
        new_path = POLLUTION_DIR / details["new"]

        if not old_path.exists():
            raise FileNotFoundError(old_path)

        if not new_path.exists():
            raise FileNotFoundError(new_path)

        old_df = process_old_file(
            old_path, key, details["name"]
        )

        new_df = process_new_file(
            new_path, key, details["name"]
        )

        combined = pd.concat(
            [old_df, new_df],
            ignore_index=True
        )

        # Prefer newer 15-minute data if a date overlaps.
        combined["priority"] = combined["source"].map({
            "historical_hourly": 1,
            "new_15min": 2,
        })

        duplicate_dates = int(
            combined.duplicated(["station_key", "date"]).sum()
        )

        combined = (
            combined.sort_values("priority")
            .drop_duplicates(
                subset=["station_key", "date"],
                keep="last"
            )
            .drop(columns="priority")
            .sort_values("date")
            .reset_index(drop=True)
        )

        all_frames.append(combined)

        station_report[key] = {
            "station_name": details["name"],
            "historical_usable_days": int(len(old_df)),
            "new_usable_days": int(len(new_df)),
            "combined_unique_days": int(len(combined)),
            "overlapping_dates_resolved": duplicate_dates,
            "first_date": str(combined["date"].min().date())
                if not combined.empty else None,
            "last_date": str(combined["date"].max().date())
                if not combined.empty else None,
            "days_with_daily_mean_above_300": int(
                (combined["pm25"] > 300).sum()
            ),
        }

        print("Historical usable days:", len(old_df))
        print("New usable days:", len(new_df))
        print("Combined unique days:", len(combined))
        print("Duplicate dates resolved:", duplicate_dates)


    # ========================================================
    # LOAD ADDITIONAL GREATER BENGALURU STATIONS
    # ========================================================

    extra_path = (
        PROCESSED_DIR / "greater_bengaluru_daily_pm25.csv"
    )

    if extra_path.exists():
        print("\\nLoading additional Greater Bengaluru stations...")

        extra = pd.read_csv(extra_path)

        required_columns = [
            "date", "station", "station_key", "pm25",
            "reading_count", "source",
            "minimum_pm25", "maximum_pm25"
        ]

        missing = [
            col for col in required_columns
            if col not in extra.columns
        ]

        if missing:
            raise ValueError(
                f"Greater Bengaluru dataset missing columns: {missing}"
            )

        extra = extra[required_columns].copy()
        extra["date"] = pd.to_datetime(
            extra["date"], errors="raise"
        )

        if extra.duplicated(["station_key", "date"]).any():
            raise ValueError(
                "Duplicate station-days found in Greater Bengaluru data."
            )

        existing = pd.concat(all_frames, ignore_index=True)

        existing_keys = set(zip(
            existing["station_key"].astype(str),
            pd.to_datetime(existing["date"]).dt.strftime("%Y-%m-%d")
        ))

        extra_keys = set(zip(
            extra["station_key"].astype(str),
            extra["date"].dt.strftime("%Y-%m-%d")
        ))

        overlap = existing_keys.intersection(extra_keys)

        if overlap:
            raise ValueError(
                f"Found {len(overlap)} overlapping station-days. "
                "Merge cancelled."
            )

        for key, group in extra.groupby("station_key"):
            if key in STATIONS:
                raise ValueError(
                    f"Station key already exists in original stations: {key}"
                )

            all_frames.append(group.copy())

            station_name = str(group["station"].iloc[0])

            station_report[key] = {
                "station_name": station_name,
                "historical_usable_days": 0,
                "new_usable_days": int(len(group)),
                "combined_unique_days": int(len(group)),
                "overlapping_dates_resolved": 0,
                "first_date": str(group["date"].min().date()),
                "last_date": str(group["date"].max().date()),
                "days_with_daily_mean_above_300": int(
                    (group["pm25"] > 300).sum()
                ),
            }

            print(
                f"Added {station_name}: {len(group)} daily records"
            )
    else:
        print("No additional Greater Bengaluru dataset found.")

    return pd.concat(all_frames, ignore_index=True), station_report


# ============================================================
# PROCESS HOURLY WEATHER DATA
# ============================================================

def load_weather():
    if not WEATHER_FILE.exists():
        raise FileNotFoundError(WEATHER_FILE)

    # The weather CSV has three metadata rows before its header.
    weather = pd.read_csv(
        WEATHER_FILE,
        skiprows=3,
        encoding="utf-8-sig"
    )

    weather.columns = [
        str(column).strip()
        for column in weather.columns
    ]

    def find_column(prefix):
        return next(
            (
                column for column in weather.columns
                if column.casefold().startswith(prefix.casefold())
            ),
            None
        )

    time_col = find_column("time")
    temp_col = find_column("temperature_2m")
    humidity_col = find_column("relative_humidity_2m")
    wind_col = find_column("wind_speed_10m")
    direction_col = find_column("wind_direction_10m")
    rain_col = find_column("precipitation")
    pressure_col = find_column("surface_pressure")

    required = [
        time_col, temp_col, humidity_col,
        wind_col, direction_col, rain_col, pressure_col
    ]

    if any(column is None for column in required):
        raise ValueError(
            f"Weather columns are incomplete: {weather.columns.tolist()}"
        )

    weather["date"] = pd.to_datetime(
        weather[time_col],
        errors="coerce"
    ).dt.normalize()

    numeric_columns = [
        temp_col, humidity_col, wind_col,
        direction_col, rain_col, pressure_col
    ]

    for column in numeric_columns:
        weather[column] = pd.to_numeric(
            weather[column],
            errors="coerce"
        )

    # Circular encoding avoids treating 359° and 1° as far apart.
    radians = np.deg2rad(weather[direction_col])
    weather["wind_direction_sin"] = np.sin(radians)
    weather["wind_direction_cos"] = np.cos(radians)

    weather_daily = (
        weather.dropna(subset=["date"])
        .groupby("date")
        .agg(
            temperature_mean=(temp_col, "mean"),
            humidity_mean=(humidity_col, "mean"),
            wind_speed_mean=(wind_col, "mean"),
            wind_direction_sin=("wind_direction_sin", "mean"),
            wind_direction_cos=("wind_direction_cos", "mean"),
            precipitation_total=(rain_col, "sum"),
            surface_pressure_mean=(pressure_col, "mean"),
            weather_hours=(time_col, "count"),
        )
        .reset_index()
    )

    weather_daily = weather_daily[
        weather_daily["weather_hours"] >= WEATHER_MIN_HOURS
    ].copy()

    print("\nWeather hourly records:", len(weather))
    print("Weather usable daily records:", len(weather_daily))
    print("Weather first date:", weather_daily["date"].min())
    print("Weather last date:", weather_daily["date"].max())

    return weather_daily


# ============================================================
# BUILD NEXT-DAY FORECASTING DATASET
# ============================================================

def build_model_dataset(pollution, weather):
    pollution = pollution.copy()
    pollution["date"] = pd.to_datetime(pollution["date"])

    # Weather for the same day as the prediction origin.
    daily = pollution.merge(
        weather,
        on="date",
        how="inner"
    )

    # Add exact calendar-day historical PM2.5 lags.
    for lag in [1, 2, 3, 7]:
        lag_data = pollution[
            ["station_key", "date", "pm25"]
        ].copy()

        # Make date D correspond to the observation from D-lag.
        lag_data["date"] = (
            lag_data["date"] + pd.Timedelta(days=lag)
        )

        lag_data = lag_data.rename(
            columns={"pm25": f"pm25_lag_{lag}"}
        )

        daily = daily.merge(
            lag_data,
            on=["station_key", "date"],
            how="left"
        )

    # Target is the actual PM2.5 observation on the next calendar day.
    future = pollution[
        ["station_key", "date", "pm25"]
    ].copy()

    future["date"] = (
        future["date"] - pd.Timedelta(days=1)
    )

    future = future.rename(
        columns={"pm25": "target_next_day_pm25"}
    )

    daily = daily.merge(
        future,
        on=["station_key", "date"],
        how="left"
    )

    # Require an actual next-day target and all four exact daily lags.
    lag_columns = [
        "pm25_lag_1",
        "pm25_lag_2",
        "pm25_lag_3",
        "pm25_lag_7",
    ]

    before = len(daily)

    daily = daily.dropna(
        subset=["target_next_day_pm25"] + lag_columns
    ).copy()

    daily = daily.sort_values(
        ["station_key", "date"]
    ).reset_index(drop=True)

    daily["target_date"] = (
        daily["date"] + pd.Timedelta(days=1)
    )

    daily["target_next_day_pm25"] = (
        daily["target_next_day_pm25"].astype(float)
    )

    print("\nRows before target/lag filtering:", before)
    print("Rows after target/lag filtering:", len(daily))

    return daily


# ============================================================
# MAIN PIPELINE
# ============================================================

def main():
    print("\n" + "=" * 75)
    print("BENGALURU AIR QUALITY DATA PREPARATION")
    print("=" * 75)

    pollution, station_report = load_pollution()

    pollution_output = (
        PROCESSED_DIR / "daily_station_pm25.csv"
    )

    pollution.to_csv(
        pollution_output,
        index=False
    )

    print("\nCombined daily pollution rows:", len(pollution))
    print("Saved:", pollution_output)

    weather = load_weather()

    weather_output = (
        PROCESSED_DIR / "daily_weather.csv"
    )

    weather.to_csv(
        weather_output,
        index=False
    )

    print("Saved:", weather_output)

    model_data = build_model_dataset(
        pollution,
        weather
    )

    model_output = (
        PROCESSED_DIR / "next_day_pm25_dataset.csv"
    )

    model_data.to_csv(
        model_output,
        index=False
    )

    report = {
        "project": "Bengaluru Air Quality Forecasting",
        "prediction_target": "Next-day PM2.5",
        "timezone": IST,
        "pollution_thresholds": {
            "historical_minimum_hourly_readings": OLD_MIN_READINGS,
            "new_minimum_15_minute_readings": NEW_MIN_READINGS,
        },
        "weather_minimum_hourly_readings": WEATHER_MIN_HOURS,
        "stations": station_report,
        "total_daily_pollution_records": int(len(pollution)),
        "total_daily_weather_records": int(len(weather)),
        "total_model_dataset_records": int(len(model_data)),
        "model_dataset_first_date": (
            str(model_data["date"].min().date())
            if not model_data.empty else None
        ),
        "model_dataset_last_date": (
            str(model_data["date"].max().date())
            if not model_data.empty else None
        ),
        "model_dataset_columns": model_data.columns.tolist(),
        "important_note": (
            "The target is next-calendar-day PM2.5. "
            "Weather features are from the prediction-origin day. "
            "No missing pollution targets are fabricated."
        ),
    }

    report_output = (
        REPORT_DIR / "data_preparation_report.json"
    )

    save_json(report_output, report)

    print("\n" + "=" * 75)
    print("DATA PREPARATION COMPLETED")
    print("=" * 75)

    print("Daily pollution rows:", len(pollution))
    print("Daily weather rows:", len(weather))
    print("Final next-day training rows:", len(model_data))

    print("\nOUTPUT FILES:")
    print(pollution_output)
    print(weather_output)
    print(model_output)
    print(report_output)

    print("\nSTATION SUMMARY:")
    for key, info in station_report.items():
        print(
            info["station_name"],
            "| Historical:", info["historical_usable_days"],
            "| New:", info["new_usable_days"],
            "| Combined:", info["combined_unique_days"],
        )


if __name__ == "__main__":
    main()
