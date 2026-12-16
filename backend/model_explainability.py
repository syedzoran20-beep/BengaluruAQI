from fastapi import APIRouter, Query
import pandas as pd


def build_explainability_router(
    pollution_df,
    forecast_df,
    weather_df,
    safe_float,
    date_string
):
    """
    Evidence-based explanations for:
    1. Extreme PM2.5 observations.
    2. Large next-day persistence-reference errors.

    This does not claim to establish the physical cause of pollution.
    """

    router = APIRouter()

    @router.get("/api/model-explanations")
    def model_explanations(
        limit: int = Query(200, ge=1, le=1000)
    ):

        pollution = pollution_df.copy()

        pollution["pm25"] = pd.to_numeric(
            pollution["pm25"],
            errors="coerce"
        )

        pollution = pollution.dropna(
            subset=["date", "station", "pm25"]
        )

        pollution = pollution.sort_values(
            ["station", "date"]
        )

        # ------------------------------------------
        # WEATHER CONTEXT
        # ------------------------------------------

        weather_columns = [
            "temperature_mean",
            "humidity_mean",
            "wind_speed_mean",
            "precipitation_total",
            "surface_pressure_mean"
        ]

        available_weather = [
            c for c in weather_columns
            if c in weather_df.columns
        ]

        weather = weather_df.copy()

        if not weather.empty:

            weather["date"] = pd.to_datetime(
                weather["date"],
                errors="coerce"
            )

            for column in available_weather:
                weather[column] = pd.to_numeric(
                    weather[column],
                    errors="coerce"
                )

        weather_by_date = {
            row["date"]: row
            for _, row in weather.dropna(
                subset=["date"]
            ).iterrows()
        } if not weather.empty else {}

        # ------------------------------------------
        # 1. EXTREME PM2.5 READINGS
        # ------------------------------------------

        high_readings = []

        all_by_date = {
            date: group
            for date, group in pollution.groupby("date")
        }

        for station, group in pollution.groupby("station"):

            group = group.sort_values(
                "date"
            ).reset_index(drop=True)

            flagged = group[
                group["pm25"] > 300
            ]

            for index, row in flagged.iterrows():

                prior = group.iloc[
                    max(0, index - 7):index
                ]["pm25"].dropna()

                baseline = (
                    float(prior.median())
                    if len(prior) >= 5
                    else None
                )

                value = float(row["pm25"])

                reasons = [
                    (
                        f"The recorded daily PM2.5 value is "
                        f"{value:.2f} µg/m³, above the project's "
                        f"300 µg/m³ review threshold."
                    )
                ]

                if baseline is not None:

                    delta = value - baseline

                    pct = (
                        delta / baseline * 100
                        if baseline > 0
                        else None
                    )

                    if pct is not None:
                        reasons.append(
                            f"It is {delta:.2f} µg/m³ "
                            f"({pct:.1f}%) above the median "
                            f"of the previous {len(prior)} "
                            f"recorded observations "
                            f"({baseline:.2f} µg/m³)."
                        )
                    else:
                        reasons.append(
                            "The previous-observation median is "
                            f"{baseline:.2f} µg/m³. A percentage "
                            "comparison is not meaningful for "
                            "a zero baseline."
                        )

                else:

                    reasons.append(
                        "Fewer than five preceding observations "
                        "are available, so a reliable local "
                        "baseline could not be calculated."
                    )

                # Same-date station comparison
                same_day = all_by_date.get(row["date"])

                peer_rises = []

                if same_day is not None:

                    peers = same_day[
                        same_day["station"] != station
                    ]

                    for _, peer in peers.iterrows():

                        peer_rises.append(
                            f"{peer['station']} recorded "
                            f"{float(peer['pm25']):.2f} µg/m³ "
                            "on the same date"
                        )

                if peer_rises:

                    reasons.append(
                        "Same-date station context: "
                        + "; ".join(peer_rises[:4])
                        + "."
                    )

                else:

                    reasons.append(
                        "No same-date peer observation was "
                        "available for cross-station comparison."
                    )

                # Weather context
                weather_row = weather_by_date.get(
                    row["date"]
                )

                weather_context = {}

                if weather_row is not None:

                    for col in available_weather:

                        val = safe_float(
                            weather_row.get(col)
                        )

                        if val is not None:
                            weather_context[col] = val

                    if weather_context:

                        reasons.append(
                            "Weather information is included as "
                            "supporting context only. It cannot "
                            "establish the cause of this reading."
                        )

                high_readings.append({

                    "date": date_string(row["date"]),

                    "station": station,

                    "pm25": safe_float(value),

                    "baseline_pm25": safe_float(
                        baseline
                    ),

                    "increase_pm25": (
                        safe_float(value - baseline)
                        if baseline is not None
                        else None
                    ),

                    "increase_percent": (
                        safe_float(
                            (value - baseline)
                            / baseline * 100
                        )
                        if baseline is not None
                        and baseline > 0
                        else None
                    ),

                    "flag_type": "EXTREME_VALUE_REVIEW",

                    "severity": "high",

                    "explanation": " ".join(reasons),

                    "recommended_action": (
                        "Check the original source record, daily "
                        "aggregation and nearby station observations. "
                        "Retain the value unless source verification "
                        "identifies a data error."
                    ),

                    "weather_context": weather_context,

                    "evidence_basis": (
                        "Observed PM2.5 value, preceding station "
                        "history and same-date station context."
                    )
                })

        high_readings.sort(
            key=lambda x: (
                x["date"],
                x["pm25"]
            ),
            reverse=True
        )

        # ------------------------------------------
        # 2. LARGE FORECAST ERRORS
        # Persistence reference: tomorrow = today
        # ------------------------------------------

        forecast_errors = []

        f = forecast_df.copy()

        required = {
            "date",
            "station",
            "pm25",
            "target_next_day_pm25"
        }

        error_threshold = None

        if required.issubset(f.columns):

            f["pm25"] = pd.to_numeric(
                f["pm25"],
                errors="coerce"
            )

            f["target_next_day_pm25"] = pd.to_numeric(
                f["target_next_day_pm25"],
                errors="coerce"
            )

            f = f.dropna(
                subset=[
                    "date",
                    "station",
                    "pm25",
                    "target_next_day_pm25"
                ]
            )

            f["persistence_error"] = (
                f["target_next_day_pm25"] - f["pm25"]
            )

            f["absolute_error"] = (
                f["persistence_error"].abs()
            )

            if not f.empty:

                q1 = float(
                    f["absolute_error"].quantile(0.25)
                )

                q3 = float(
                    f["absolute_error"].quantile(0.75)
                )

                iqr = q3 - q1

                error_threshold = max(
                    20.0,
                    q3 + 1.5 * iqr
                )

                flagged = f[
                    f["absolute_error"] >= error_threshold
                ].copy()

                for _, row in flagged.nlargest(
                    limit,
                    "absolute_error"
                ).iterrows():

                    current = float(row["pm25"])

                    actual = float(
                        row["target_next_day_pm25"]
                    )

                    err = actual - current

                    reasons = [

                        (
                            f"The next-day observed PM2.5 was "
                            f"{actual:.2f} µg/m³ while the "
                            f"persistence reference predicted "
                            f"{current:.2f} µg/m³."
                        )
                    ]

                    if err > 0:

                        reasons.append(
                            f"The actual value rose by "
                            f"{err:.2f} µg/m³. The persistence "
                            "reference under-predicted the next day."
                        )

                    else:

                        reasons.append(
                            f"The actual value fell by "
                            f"{abs(err):.2f} µg/m³. The persistence "
                            "reference over-predicted the next day."
                        )

                    reasons.append(
                        f"The absolute error ({abs(err):.2f} µg/m³) "
                        f"exceeds the dataset-derived review "
                        f"threshold ({error_threshold:.2f} µg/m³)."
                    )

                    weather_context = {}

                    for col in available_weather:

                        if col in row.index:

                            val = safe_float(
                                row.get(col)
                            )

                            if val is not None:
                                weather_context[col] = val

                    forecast_errors.append({

                        "date": date_string(row["date"]),

                        "station": row["station"],

                        "actual_pm25": safe_float(actual),

                        "reference_prediction_pm25": safe_float(
                            current
                        ),

                        "signed_error_pm25": safe_float(err),

                        "absolute_error_pm25": safe_float(
                            abs(err)
                        ),

                        "flag_type": (
                            "LARGE_PERSISTENCE_REFERENCE_ERROR"
                        ),

                        "severity": "high",

                        "explanation": " ".join(reasons),

                        "recommended_action": (
                            "Inspect the preceding pollution trend, "
                            "station coverage and weather features "
                            "for this date. Compare against saved "
                            "row-level ML predictions before drawing "
                            "conclusions about trained ML models."
                        ),

                        "weather_context": weather_context,

                        "evidence_basis": (
                            "Observed next-day target versus same-day "
                            "PM2.5 persistence reference; threshold "
                            "derived from the absolute-error distribution."
                        )
                    })

        forecast_errors.sort(
            key=lambda x: x["absolute_error_pm25"],
            reverse=True
        )

        # ------------------------------------------
        # API RESPONSE
        # ------------------------------------------

        return {

            "generated_at": pd.Timestamp.now(
                tz="Asia/Kolkata"
            ).isoformat(),

            "data_as_of_date": (
                date_string(pollution["date"].max())
                if not pollution.empty
                else None
            ),

            "engine": (
                "Evidence-based explainable diagnostic rules"
            ),

            "high_reading_review_threshold_pm25": 300,

            "high_reading_review_count": len(
                high_readings
            ),

            "high_reading_reviews": high_readings[:limit],

            "forecast_error_reference": (
                "Persistence baseline: next-day prediction "
                "equals current-day PM2.5"
            ),

            "forecast_error_threshold_pm25": safe_float(
                error_threshold
            ),

            "forecast_error_count": len(
                forecast_errors
            ),

            "forecast_error_reviews": (
                forecast_errors[:limit]
            ),

            "important_limitations": [

                "High-value flags are review prompts, "
                "not proof that a reading is wrong.",

                "Weather and station comparisons provide "
                "context, not proof of causation.",

                "The current model-results artifact contains "
                "aggregate metrics, not row-level predictions "
                "from each trained ML model.",

                "Forecast-error explanations refer only to "
                "the persistence reference. They are not "
                "Random Forest, Linear Regression or "
                "HistGradientBoosting residuals."
            ]
        }

    return router