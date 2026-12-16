from pathlib import Path
import pandas as pd

RAW_DIR = Path("datasets/raw/greater_bengaluru")
OUTPUT_DIR = Path("datasets/processed")

OUTPUT_FILE = OUTPUT_DIR / "greater_bengaluru_daily_pm25.csv"
AUDIT_FILE = OUTPUT_DIR / "greater_bengaluru_import_audit.csv"

MIN_READINGS_PER_DAY = 48
SOURCE = "greater_bengaluru_15min"

STATIONS = {
    "hebbal_2024_2025.csv": "hebbal",
    "blr-jayanagar-5th-block-kspcb-2024-25.csv": "jayanagar_5th_block",
    "blr-jigani-kspcb-2024-25.csv": "jigani",
    "blr-kasturi-nagar-kspcb-2024-25.csv": "kasturi_nagar",
    "blr-rvce-mailasandra-kspcb-2024-25.csv": "rvce_mailasandra",
    "blr-shivapura_peenya-kspcb-2024-25.csv": "shivapura_peenya",
    "blr-silk-board-kspcb-2024-25.csv": "silk_board",
}

def find_column(columns, target):
    return next(
        (c for c in columns if c.strip().lower() == target),
        None
    )

def find_pm25_column(columns):
    return next(
        (c for c in columns
         if c.strip().lower().startswith("pm2.5")),
        None
    )

def process_station(filename, station_key):
    path = RAW_DIR / filename

    if not path.exists():
        print(f"SKIPPED: File not found: {filename}")
        return None, None

    df = pd.read_csv(path, low_memory=False)

    timestamp_col = find_column(df.columns, "timestamp")
    pm25_col = find_pm25_column(df.columns)
    station_col = find_column(df.columns, "station name")

    if timestamp_col is None or pm25_col is None:
        print(f"SKIPPED: Required columns missing: {filename}")
        return None, None

    timestamps = pd.to_datetime(
        df[timestamp_col],
        utc=True,
        errors="coerce"
    ).dt.tz_convert("Asia/Kolkata")

    pm25 = pd.to_numeric(df[pm25_col], errors="coerce")

    data = pd.DataFrame({
        "timestamp": timestamps,
        "pm25": pm25
    })

    # Keep only valid timestamps and non-negative PM2.5 values.
    data = data.dropna(subset=["timestamp", "pm25"])
    data = data[data["pm25"] >= 0]

    # Restrict this dataset to calendar years 2024 and 2025 in IST.
    data = data[
        data["timestamp"].dt.year.isin([2024, 2025])
    ].copy()

    duplicate_count = int(
        data["timestamp"].duplicated().sum()
    )

    # Prevent duplicate timestamps from inflating daily counts.
    data = data.drop_duplicates(
        subset=["timestamp"],
        keep="first"
    )

    if data.empty:
        print(f"NO VALID PM2.5 DATA: {filename}")
        return None, None

    station_name = (
        df[station_col].dropna().iloc[0]
        if station_col and df[station_col].notna().any()
        else station_key
    )

    data["date"] = data["timestamp"].dt.strftime("%Y-%m-%d")

    daily = data.groupby("date").agg(
        pm25=("pm25", "mean"),
        reading_count=("pm25", "count"),
        minimum_pm25=("pm25", "min"),
        maximum_pm25=("pm25", "max")
    ).reset_index()

    # Retain days with at least 48 valid readings.
    daily = daily[
        daily["reading_count"] >= MIN_READINGS_PER_DAY
    ].copy()

    daily.insert(1, "station", station_name)
    daily.insert(2, "station_key", station_key)
    daily["source"] = SOURCE

    daily = daily[
        [
            "date",
            "station",
            "station_key",
            "pm25",
            "reading_count",
            "source",
            "minimum_pm25",
            "maximum_pm25"
        ]
    ]

    audit = {
        "filename": filename,
        "station": station_name,
        "station_key": station_key,
        "valid_readings_2024_2025": len(data),
        "duplicate_timestamps_removed": duplicate_count,
        "valid_days_before_filter": len(
            data.groupby(data["timestamp"].dt.date)
        ),
        "days_retained": len(daily),
        "days_excluded": int(
            (data.groupby(data["timestamp"].dt.date).size()
             < MIN_READINGS_PER_DAY).sum()
        ),
        "minimum_readings_per_day": MIN_READINGS_PER_DAY
    }

    print(
        f"{station_name}: "
        f"{len(data):,} valid readings | "
        f"{len(daily):,} retained days"
    )

    return daily, audit


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    daily_results = []
    audit_results = []

    print("\n===== GREATER BENGALURU IMPORT =====\n")

    for filename, station_key in STATIONS.items():
        daily, audit = process_station(filename, station_key)

        if daily is not None and not daily.empty:
            daily_results.append(daily)

        if audit is not None:
            audit_results.append(audit)

    if not daily_results:
        print("\nNo station data was imported.")
        return

    result = pd.concat(daily_results, ignore_index=True)

    result = result.sort_values(
        ["date", "station_key"]
    ).reset_index(drop=True)

    result.to_csv(OUTPUT_FILE, index=False)
    pd.DataFrame(audit_results).to_csv(
        AUDIT_FILE,
        index=False
    )

    print("\n===== IMPORT COMPLETE =====")
    print("Stations imported:", result["station_key"].nunique())
    print("Total daily records:", len(result))
    print("Date range:", result["date"].min(), "to", result["date"].max())
    print("\nRecords per station:")
    print(result.groupby("station")["date"].count().to_string())

    print("\nProcessed dataset:", OUTPUT_FILE)
    print("Audit report:", AUDIT_FILE)
    print("\nOriginal dataset was NOT modified.")


if __name__ == "__main__":
    main()
