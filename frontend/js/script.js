const $ = id => document.getElementById(id);

let historyChart = null;
let comparisonChart = null;
let correlationChart = null;

let stationMap = null;
const stationMarkers = {};

let selectedStation = "Bapuji Nagar";

const stations = [
    "Bapuji Nagar",
    "BTM Layout",
    "Hombegowda Nagar",
    "Peenya",
    "Hebbal, Bengaluru - KSPCB",
    "Jayanagar 5th Block, Bengaluru - KSPCB",
    "Jigani, Bengaluru - KSPCB",
    "Kasturi Nagar, Bengaluru - KSPCB",
    "RVCE-Mailasandra, Bengaluru - KSPCB",
    "Shivapura_Peenya, Bengaluru - KSPCB",
    "Silk Board, Bengaluru - KSPCB"
];

const stationCoordinates = {
    "Bapuji Nagar": [12.959, 77.568],
    "BTM Layout": [12.916, 77.604],
    "Hombegowda Nagar": [12.940, 77.600],
    "Peenya": [13.030, 77.520],
    "Hebbal, Bengaluru - KSPCB": [13.035, 77.597],
    "Jayanagar 5th Block, Bengaluru - KSPCB": [12.925, 77.583],
    "Jigani, Bengaluru - KSPCB": [12.784, 77.632],
    "Kasturi Nagar, Bengaluru - KSPCB": [13.010, 77.660],
    "RVCE-Mailasandra, Bengaluru - KSPCB": [12.923, 77.500],
    "Shivapura_Peenya, Bengaluru - KSPCB": [13.067, 77.516],
    "Silk Board, Bengaluru - KSPCB": [12.917, 77.623]
};

const chartColors = [
    "#9365f5", "#367bfa", "#f5a65b", "#b7a5ff",
    "#42bda8", "#e078a5", "#d4a64d", "#68a6d9",
    "#a58bd8", "#72b66b", "#db805e"
];

function setText(id, value, suffix = "") {
    const element = $(id);
    if (element && value !== undefined && value !== null) {
        element.textContent = `${value}${suffix}`;
    }
}

function number(value, digits = 1) {
    if (value === undefined || value === null || value === "") return "--";
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed.toFixed(digits) : "--";
}

function formatDate(value) {
    if (!value) return "--";

    const date = new Date(`${String(value).slice(0, 10)}T00:00:00`);

    if (Number.isNaN(date.getTime())) return String(value);

    return date.toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric"
    });
}

async function api(path) {
    const response = await fetch(path);

    if (!response.ok) {
        let message = `Request failed (${response.status})`;

        try {
            const error = await response.json();
            message = error.detail?.message || error.detail || message;
        } catch (_) {}

        throw new Error(message);
    }

    return response.json();
}

function chartEmpty(id, message) {
    const element = $(id);
    if (element) {
        element.textContent = message;
        element.style.display = "grid";
    }
}

function chartReady(id) {
    const element = $(id);
    if (element) element.style.display = "none";
}

function baseChartOptions() {
    return {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 650 },
        interaction: { intersect: false, mode: "index" },
        plugins: {
            legend: {
                labels: {
                    color: "#a7b4d0",
                    usePointStyle: true,
                    padding: 18,
                    boxWidth: 8
                }
            },
            tooltip: {
                backgroundColor: "#111c35",
                titleColor: "#b7a5ff",
                bodyColor: "#edf2ff",
                borderColor: "rgba(147,101,245,.35)",
                borderWidth: 1,
                padding: 12
            }
        },
        scales: {
            x: {
                grid: { display: false },
                border: { display: false },
                ticks: {
                    color: "#929fbd",
                    maxTicksLimit: 8,
                    maxRotation: 0
                }
            },
            y: {
                beginAtZero: true,
                border: { display: false },
                grid: { color: "rgba(151,174,225,.10)" },
                ticks: { color: "#929fbd", padding: 9 }
            }
        }
    };
}

// --------------------------------------------------
// ANALYTICS LAB: BUILD UI
// --------------------------------------------------

function createAnalyticsSection() {
    if ($("analyticsLab")) return;

    const about = document.querySelector(".about-panel");
    if (!about) return;

    const section = document.createElement("section");
    section.id = "analyticsLab";
    section.className = "analytics-lab section-block";

    section.innerHTML = `
        <div class="section-heading">
            <div>
                <span class="section-kicker">07 / DEEP DATA INTELLIGENCE</span>
                <h2>Inside the numbers.</h2>
                <p>Explore station differences, atmospheric relationships and dataset coverage.</p>
            </div>
            <span class="section-note"><i class="fa-solid fa-chart-simple"></i> DATA-DRIVEN ANALYSIS</span>
        </div>

        <div class="analytics-stat-grid">
            <article class="analytics-stat">
                <span>HISTORICAL READINGS</span>
                <strong id="analyticsRecords">--</strong>
                <small>Pollution records</small>
            </article>
            <article class="analytics-stat">
                <span>MONITORING STATIONS</span>
                <strong id="analyticsStations">--</strong>
                <small>Available locations</small>
            </article>
            <article class="analytics-stat">
                <span>AVERAGE PM2.5</span>
                <strong id="analyticsMean">--</strong>
                <small>µg/m³ · Dataset-wide</small>
            </article>
            <article class="analytics-stat">
                <span>DATA THROUGH</span>
                <strong id="analyticsLatest">--</strong>
                <small>Latest pollution observation</small>
            </article>
        </div>

        <article class="panel analytics-panel">
            <div class="panel-heading">
                <div>
                    <span class="section-kicker">08 / COMPARATIVE ANALYSIS</span>
                    <h2>Eleven stations. One comparison.</h2>
                    <p>Compare actual daily PM2.5 observations across the monitoring network.</p>
                </div>
                <div class="range-select">
                    <i class="fa-regular fa-calendar"></i>
                    <select id="comparisonRange" aria-label="Comparison period">
                        <option value="30">30 days</option>
                        <option value="90">90 days</option>
                        <option value="180">6 months</option>
                        <option value="365">1 year</option>
                    </select>
                </div>
            </div>
            <div class="analytics-chart-container">
                <canvas id="comparisonChart"></canvas>
                <div id="comparisonEmpty" class="chart-empty">Loading station comparison...</div>
            </div>
            <div class="analytics-footnote" id="comparisonNote">
                Comparison uses a shared calendar window. Missing observations are not filled.
            </div>
        </article>

        <article class="panel analytics-panel">
            <div class="panel-heading">
                <div>
                    <span class="section-kicker">09 / WEATHER RELATIONSHIPS</span>
                    <h2>When weather meets pollution.</h2>
                    <p>Explore how meteorological variables are associated with PM2.5.</p>
                </div>
                <div class="analytics-controls">
                    <select id="correlationStation" aria-label="Correlation station">
                        <option value="">All stations</option>
                        <option value="Bapuji Nagar">Bapuji Nagar</option>
                        <option value="BTM Layout">BTM Layout</option>
                        <option value="Hombegowda Nagar">Hombegowda Nagar</option>
                        <option value="Peenya">Peenya</option>
                        <option value="Hebbal, Bengaluru - KSPCB">Hebbal, Bengaluru - KSPCB</option>
                        <option value="Jayanagar 5th Block, Bengaluru - KSPCB">Jayanagar 5th Block, Bengaluru - KSPCB</option>
                        <option value="Jigani, Bengaluru - KSPCB">Jigani, Bengaluru - KSPCB</option>
                        <option value="Kasturi Nagar, Bengaluru - KSPCB">Kasturi Nagar, Bengaluru - KSPCB</option>
                        <option value="RVCE-Mailasandra, Bengaluru - KSPCB">RVCE-Mailasandra, Bengaluru - KSPCB</option>
                        <option value="Shivapura_Peenya, Bengaluru - KSPCB">Shivapura_Peenya, Bengaluru - KSPCB</option>
                        <option value="Silk Board, Bengaluru - KSPCB">Silk Board, Bengaluru - KSPCB</option>
                    </select>
                    <select id="correlationVariable" aria-label="Weather variable">
                        <option value="temperature_mean">Temperature</option>
                        <option value="humidity_mean">Humidity</option>
                        <option value="wind_speed_mean">Wind speed</option>
                        <option value="precipitation_total">Precipitation</option>
                        <option value="surface_pressure_mean">Surface pressure</option>
                    </select>
                </div>
            </div>

            <div class="correlation-summary">
                <div>
                    <span>PEARSON CORRELATION</span>
                    <strong id="correlationValue">--</strong>
                </div>
                <p id="correlationDescription">Select a variable to explore its relationship with PM2.5.</p>
            </div>

            <div class="analytics-chart-container scatter-container">
                <canvas id="correlationChart"></canvas>
                <div id="correlationEmpty" class="chart-empty">Loading weather relationships...</div>
            </div>
            <div class="analytics-footnote" id="correlationNote">
                Correlation indicates association, not causation.
            </div>
        </article>

        <article class="panel analytics-panel">
            <div class="panel-heading">
                <div>
                    <span class="section-kicker">10 / DATA QUALITY & COVERAGE</span>
                    <h2>Know the data behind the insight.</h2>
                    <p>Historical coverage for each monitoring station.</p>
                </div>
                <div class="analytics-download">
                    <i class="fa-solid fa-download"></i>
                    <button id="downloadCsv" type="button">EXPORT CSV</button>
                </div>
            </div>

            <div id="coverageGrid" class="coverage-grid">
                <div class="coverage-message">Loading station coverage...</div>
            </div>

            <div class="analytics-footnote" id="coverageNote">
                Coverage measures calendar-day availability between each station's first and last observation.
            </div>
        </article>

        <article class="panel analytics-panel quality-panel">
            <div class="panel-heading">
                <div>
                    <span class="section-kicker">11 / DATA QUALITY INTELLIGENCE</span>
                    <h2>Trust the data. Understand its limits.</h2>
                    <p>Freshness, observation density, source mix and readings requiring review.</p>
                </div>
                <span class="quality-refresh-label">
                    <i class="fa-solid fa-shield-halved"></i> DATA AUDIT
                </span>
            </div>

            <div id="qualitySummary" class="quality-summary">
                <div class="coverage-message">Loading data quality intelligence...</div>
            </div>

            <div id="qualityGrid" class="quality-grid">
                <div class="coverage-message">Analysing monitoring stations...</div>
            </div>

            <div id="qualityNote" class="analytics-footnote">
                Data quality information is being loaded.
            </div>
        </article>

        <div class="analytics-disclaimer">
            <i class="fa-solid fa-circle-info"></i>
            <span>All analytics are based on historical records. Weather correlations do not establish causation, and this platform is not connected to live air-quality sensors.</span>
        </div>
    `;

    about.parentNode.insertBefore(section, about);

    $("comparisonRange").addEventListener("change", loadComparison);
    $("correlationStation").addEventListener("change", loadCorrelation);
    $("correlationVariable").addEventListener("change", updateCorrelationChart);
    $("downloadCsv").addEventListener("click", downloadHistoryCsv);
}

// --------------------------------------------------
// HISTORY CHART
// --------------------------------------------------

function renderHistoryChart(labels, values) {
    if (!labels?.length || !values?.length) {
        if (historyChart) {
            historyChart.destroy();
            historyChart = null;
        }
        chartEmpty("historyEmpty", "No historical readings available for this period.");
        return;
    }

    const canvas = $("historyChart");

    if (!canvas || typeof Chart === "undefined") {
        chartEmpty("historyEmpty", "Chart library could not be loaded.");
        return;
    }

    chartReady("historyEmpty");

    if (historyChart) historyChart.destroy();

    const context = canvas.getContext("2d");
    const gradient = context.createLinearGradient(0, 0, 0, 260);

    gradient.addColorStop(0, "rgba(200, 241, 105, 0.25)");
    gradient.addColorStop(1, "rgba(200, 241, 105, 0.005)");

    historyChart = new Chart(canvas, {
        type: "line",
        data: {
            labels,
            datasets: [{
                label: "PM2.5 concentration",
                data: values,
                borderColor: "#c8f169",
                backgroundColor: gradient,
                fill: true,
                tension: 0.36,
                borderWidth: 2.5,
                pointRadius: labels.length > 90 ? 0 : 2,
                pointHoverRadius: 5,
                pointBackgroundColor: "#d9ff8b",
                pointBorderColor: "#111c35",
                pointBorderWidth: 2
            }]
        },
        options: {
            ...baseChartOptions(),
            plugins: {
                ...baseChartOptions().plugins,
                legend: { display: false },
                tooltip: {
                    ...baseChartOptions().plugins.tooltip,
                    callbacks: {
                        label: context =>
                            ` PM2.5: ${number(context.parsed.y, 2)} µg/m³`
                    }
                }
            }
        }
    });
}

async function loadHistory() {
    const days = $("historyRange")?.value || 30;

    try {
        const data = await api(
            `/api/history?station=${encodeURIComponent(selectedStation)}&days=${days}`
        );

        renderHistoryChart(data.labels, data.values);

        const footer = document.querySelector(".chart-footer span:last-child");
        if (footer) {
            footer.textContent = `${data.record_count ?? data.values.length} OBSERVATIONS`;
        }
    } catch (error) {
        console.error("History error:", error);
        chartEmpty("historyEmpty", error.message);
    }
}

// --------------------------------------------------
// DASHBOARD FORECAST
// --------------------------------------------------

function updatePM25Category(value) {
    const badge = document.getElementById("pm25Category");
    const label = document.getElementById("pm25CategoryText");

    if (!badge || !label) return;

    const pm = Number(value);

    if (!Number.isFinite(pm) || pm < 0) {
        label.textContent = "Observation unavailable";
        badge.dataset.level = "unknown";
        return;
    }

    let category;
    let level;

    if (pm <= 30) {
        category = "Good";
        level = "good";
    } else if (pm <= 60) {
        category = "Satisfactory";
        level = "satisfactory";
    } else if (pm <= 90) {
        category = "Moderate";
        level = "moderate";
    } else if (pm <= 120) {
        category = "Poor";
        level = "poor";
    } else if (pm <= 250) {
        category = "Very Poor";
        level = "very-poor";
    } else {
        category = "Severe";
        level = "severe";
    }

    label.textContent = "PM2.5 level: " + category;
    badge.dataset.level = level;
}

async function loadDashboard() {
    try {
        const data = await api(
            `/api/dashboard?station=${encodeURIComponent(selectedStation)}`
        );

        setText("currentPm", number(data.current_pm25));
        updatePM25Category(data.current_pm25);
        setText("latestObservationDate", formatDate(data.data_date));

        const updated = data.updated_at
            ? new Date(data.updated_at.replace(" ", "T"))
            : null;

        setText(
            "forecastUpdated",
            updated && !Number.isNaN(updated.getTime())
                ? updated.toLocaleString("en-IN", {
                    dateStyle: "medium",
                    timeStyle: "short"
                }) + " IST"
                : "Time unavailable"
        );

        setText("forecastPm", number(data.predicted_pm25));
        setText("temperature", number(data.temperature));
        setText("humidity", number(data.humidity));

        setText("predictionNumber", number(data.predicted_pm25));
        setText("predictionLower", number(data.prediction_lower));
        setText("predictionUpper", number(data.prediction_upper));
        setText("riskStatus", data.risk_status || "Not available");
        setText("forecastDate", "Next 24 hours");

        setText(
            "forecastNote",
            data.forecast_note || "Forecast based on the latest available historical observation."
        );

        setText("weatherTemp", number(data.temperature) + " °C");
        setText("weatherHumidity", number(data.humidity) + " %");
        setText("windSpeed", number(data.wind_speed) + " km/h");
        setText("precipitation", number(data.precipitation) + " mm");

        setText(
            "weatherPressure",
            data.surface_pressure == null
                ? "--"
                : number(data.surface_pressure, 1) + " hPa"
        );

        setText(
            "weatherWindDirection",
            data.wind_direction == null
                ? "--"
                : number(data.wind_direction, 0) + "°"
        );

        setText(
            "weatherFeelsLike",
            data.apparent_temperature == null
                ? "--"
                : number(data.apparent_temperature, 1) + " °C"
        );

        setText(
            "weatherWindGusts",
            data.wind_gusts == null
                ? "--"
                : number(data.wind_gusts, 1) + " km/h"
        );

        setText(
            "weatherCloudCover",
            data.cloud_cover == null
                ? "--"
                : number(data.cloud_cover, 0) + " %"
        );

        const weatherTime = data.weather_updated_at || data.updated_at;

        const parsedWeatherTime = weatherTime
            ? new Date(weatherTime.replace(" ", "T"))
            : null;

        setText(
            "weatherUpdatedAt",
            parsedWeatherTime && !Number.isNaN(parsedWeatherTime.getTime())
                ? "Updated " + parsedWeatherTime.toLocaleString("en-IN", {
                    day: "numeric",
                    month: "short",
                    hour: "2-digit",
                    minute: "2-digit"
                }) + " IST"
                : "Update time unavailable"
        );

        const hourly = Array.isArray(data.hourly_weather)
            ? data.hourly_weather
            : [];

        const daily = Array.isArray(data.daily_weather)
            ? data.daily_weather
            : [];

        if (hourly.length) {
            renderWeatherCharts(hourly);
        } else {
            clearWeatherVisuals();
        }

        renderDailyWeather(daily);

        const sourceNote = $("weatherSourceNote");

        if (sourceNote) {
            sourceNote.textContent = data.fallback_mode
                ? "Historical fallback data — live weather provider unavailable."
                : "Weather forecast supplied by Open-Meteo. Forecast data is model-based, not a ground sensor reading.";
        }

        const forecastIntro = document.querySelector(".forecast-intro");

        if (forecastIntro) {
            forecastIntro.textContent =
                `Forecast input observation: ${formatDate(data.data_date)}. ` +
                (data.fallback_mode
                    ? "Historical fallback weather information is being displayed."
                    : "Open-Meteo atmospheric model outlook for the next 24 hours. This is not a ground-station measurement.");
        }

        updateStationSelection();

    } catch (error) {
        console.error("Dashboard error:", error);

        setText(
            "forecastNote",
            "Live forecast unavailable. Please retry when the data provider is reachable."
        );

        setText("currentPm", "--");
        setText("forecastPm", "--");
        setText("predictionNumber", "--");
        setText("predictionLower", "--");
        setText("predictionUpper", "--");
        setText("latestObservationDate", "--");
        setText("forecastUpdated", "Unavailable");
        setText("riskStatus", "Data unavailable");

        [
            "weatherTemp",
            "weatherHumidity",
            "windSpeed",
            "precipitation",
            "weatherPressure",
            "weatherWindDirection",
            "weatherFeelsLike",
            "weatherWindGusts",
            "weatherCloudCover",
            "weatherUpdatedAt"
        ].forEach(id => setText(id, "--"));

        clearWeatherVisuals();
    }
}

// --------------------------------------------------
// ADVANCED WEATHER VISUALISATIONS
// --------------------------------------------------

function weatherChartLabels(records) {
    return records.map(item => {
        const date = new Date(item.time);

        return Number.isNaN(date.getTime())
            ? item.time
            : date.toLocaleTimeString("en-IN", {
                hour: "2-digit",
                minute: "2-digit"
            });
    });
}

function renderWeatherCharts(records) {
    const temperatureCanvas = $("weatherTemperatureChart");
    const rainCanvas = $("weatherRainChart");

    if (!temperatureCanvas || !rainCanvas || typeof Chart === "undefined") {
        console.warn("Weather chart elements or Chart.js are unavailable.");
        return;
    }

    const labels = weatherChartLabels(records);

    if (
        window.__weatherTemperatureChartInstance &&
        typeof window.__weatherTemperatureChartInstance.destroy === "function"
    ) {
        window.__weatherTemperatureChartInstance.destroy();
    }

    if (
        window.__weatherRainChartInstance &&
        typeof window.__weatherRainChartInstance.destroy === "function"
    ) {
        window.__weatherRainChartInstance.destroy();
    }

    const temperatures = records.map(item =>
        item.temperature_2m == null ? null : Number(item.temperature_2m)
    );

    const rainProbabilities = records.map(item =>
        item.precipitation_probability == null
            ? null
            : Number(item.precipitation_probability)
    );

    window.__weatherTemperatureChartInstance = new Chart(temperatureCanvas, {
        type: "line",
        data: {
            labels,
            datasets: [{
                label: "Temperature",
                data: temperatures,
                borderColor: "#c8f169",
                backgroundColor: "rgba(200,241,105,0.12)",
                borderWidth: 2,
                fill: true,
                tension: 0.35,
                pointRadius: 2,
                pointHoverRadius: 5,
                spanGaps: false
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { intersect: false, mode: "index" },
            plugins: {
                legend: { display: false }
            },
            scales: {
                x: {
                    ticks: { color: "#9aa696", maxTicksLimit: 8 },
                    grid: { display: false }
                },
                y: {
                    ticks: {
                        color: "#9aa696",
                        callback: value => value + "°"
                    },
                    grid: { color: "rgba(255,255,255,0.07)" }
                }
            }
        }
    });

    window.__weatherRainChartInstance = new Chart(rainCanvas, {
        type: "bar",
        data: {
            labels,
            datasets: [{
                label: "Rain probability",
                data: rainProbabilities,
                backgroundColor: "rgba(113,190,218,0.65)",
                borderColor: "#71beda",
                borderWidth: 1,
                borderRadius: 4,
                minBarLength: 4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: context =>
                            context.raw == null
                                ? "Unavailable"
                                : context.raw + "% probability"
                    }
                }
            },
            scales: {
                x: {
                    ticks: { color: "#9aa696", maxTicksLimit: 8 },
                    grid: { display: false }
                },
                y: {
                    min: 0,
                    max: 100,
                    ticks: {
                        color: "#9aa696",
                        callback: value => value + "%"
                    },
                    grid: { color: "rgba(255,255,255,0.07)" }
                }
            }
        }
    });
}

function weatherCodeDescription(code) {
    const descriptions = {
        0: "Clear sky",
        1: "Mainly clear",
        2: "Partly cloudy",
        3: "Overcast",
        45: "Fog",
        48: "Depositing rime fog",
        51: "Light drizzle",
        53: "Moderate drizzle",
        55: "Dense drizzle",
        61: "Slight rain",
        63: "Moderate rain",
        65: "Heavy rain",
        71: "Slight snowfall",
        73: "Moderate snowfall",
        75: "Heavy snowfall",
        80: "Rain showers",
        81: "Moderate rain showers",
        82: "Violent rain showers",
        95: "Thunderstorm",
        96: "Thunderstorm with hail",
        99: "Severe thunderstorm with hail"
    };

    return descriptions[Number(code)] || "Weather conditions";
}

function renderDailyWeather(records) {
    const container = $("dailyWeatherGrid");
    if (!container) return;

    container.replaceChildren();

    if (!Array.isArray(records) || records.length === 0) {
        const message = document.createElement("p");
        message.className = "weather-loading";
        message.textContent = "Daily forecast is currently unavailable.";
        container.appendChild(message);
        return;
    }

    records.forEach(item => {
        const card = document.createElement("article");
        card.className = "daily-weather-card";

        const date = document.createElement("span");
        date.className = "daily-weather-date";

        const parsedDate = new Date(`${item.date}T00:00:00`);

        date.textContent = Number.isNaN(parsedDate.getTime())
            ? item.date
            : parsedDate.toLocaleDateString("en-IN", {
                weekday: "short",
                day: "numeric",
                month: "short"
            });

        const condition = document.createElement("strong");
        condition.className = "daily-weather-condition";
        condition.textContent = weatherCodeDescription(item.weather_code);

        const temperatures = document.createElement("div");
        temperatures.className = "daily-weather-temperatures";

        const minimum = document.createElement("span");
        minimum.textContent = item.temperature_2m_min == null
            ? "--"
            : `${Number(item.temperature_2m_min).toFixed(1)}°`;

        const maximum = document.createElement("strong");
        maximum.textContent = item.temperature_2m_max == null
            ? "--"
            : `${Number(item.temperature_2m_max).toFixed(1)}°`;

        temperatures.append(minimum, maximum);

        const rainfall = document.createElement("span");
        rainfall.className = "daily-weather-rain";
        rainfall.textContent =
            `Rain: ${item.precipitation_sum == null
                ? "--"
                : Number(item.precipitation_sum).toFixed(1) + " mm"}`;

        const probability = document.createElement("span");
        probability.className = "daily-weather-rain";
        probability.textContent =
            `Rain chance: ${item.precipitation_probability_max == null
                ? "--"
                : Number(item.precipitation_probability_max).toFixed(0) + "%"}`;

        card.append(date, condition, temperatures, rainfall, probability);
        container.appendChild(card);
    });
}

function clearWeatherVisuals() {
    if (
        window.__weatherTemperatureChartInstance &&
        typeof window.__weatherTemperatureChartInstance.destroy === "function"
    ) {
        window.__weatherTemperatureChartInstance.destroy();
        window.__weatherTemperatureChartInstance = null;
    }

    if (
        window.__weatherRainChartInstance &&
        typeof window.__weatherRainChartInstance.destroy === "function"
    ) {
        window.__weatherRainChartInstance.destroy();
        window.__weatherRainChartInstance = null;
    }

    renderDailyWeather([]);
}

// --------------------------------------------------
// MODEL METRICS
// --------------------------------------------------

async function loadModelMetrics() {
    try {
        const data = await api("/api/model-metrics");

        const selected = data.selected_method_test || {};
        const baseline = data.baseline || {};
        const ml = data.ml_model_test || {};

        const validation = data.validation || {};
        const validationBaseline = validation.persistence || {};
        const validationMl = validation.best_ml_model || {};

        setText("selectedForecastMethod", data.selected_forecasting_method || "--");

        setText(
            "selectedMlCandidate",
            `Best ML candidate: ${data.selected_ml_model || "--"}`
        );

        setText("modelMae", number(selected.MAE, 2));
        setText("modelRmse", number(selected.RMSE, 2));
        setText("modelR2", number(selected.R2, 3));

        setText("validationBaselineMae", number(validationBaseline.MAE, 3));
        setText("validationMlMae", number(validationMl.MAE, 3));

        setText("testBaselineMae", number(baseline.MAE, 3));
        setText("testMlMae", number(ml.MAE, 3));

        setText(
            "modelExplanation",
            data.reason || "Metrics from chronological validation and test datasets."
        );

    } catch (error) {
        console.error("Model metrics error:", error);
        setText("selectedForecastMethod", "Unavailable");
        setText("modelExplanation", "Model evaluation metrics could not be loaded.");
    }
}

// --------------------------------------------------
// STATION CARDS AND LATEST OBSERVATIONS
// --------------------------------------------------

function updateStationSelection() {
    document.querySelectorAll(".station-card").forEach(card => {
        card.classList.toggle(
            "selected",
            card.dataset.station === selectedStation
        );
    });

    Object.entries(stationMarkers).forEach(([station, marker]) => {
        const selected = station === selectedStation;

        marker.setStyle({
            radius: selected ? 11 : 8,
            color: selected ? "#ffffff" : "#c8f169",
            weight: selected ? 3 : 2,
            fillColor: selected ? "#c8f169" : "#6caa72",
            fillOpacity: selected ? 1 : 0.85
        });

        if (selected) marker.bringToFront();
    });
}

function createStationCards() {
    const grid = $("stationGrid");
    if (!grid) return;

    grid.innerHTML = "";

    stations.forEach(station => {
        const card = document.createElement("article");
        card.className = "station-card";
        card.dataset.station = station;

        const icon = document.createElement("div");
        icon.className = "station-card-icon";
        icon.innerHTML = '<i class="fa-solid fa-location-dot"></i>';

        const heading = document.createElement("h3");
        heading.textContent = station;

        const description = document.createElement("p");
        description.textContent = "Retrieving latest observation...";

        card.append(icon, heading, description);
        card.addEventListener("click", () => selectStation(station));
        grid.appendChild(card);
    });

    updateStationSelection();
}

async function loadStationOverview() {
    try {
        const data = await api("/api/stations");

        data.stations.forEach(item => {
            const card = [...document.querySelectorAll(".station-card")]
                .find(element => element.dataset.station === item.station);

            if (!card) return;

            const description = card.querySelector("p");

            if (description) {
                description.textContent =
                    `${number(item.pm25)} µg/m³ · ${formatDate(item.latest_date)} · ${item.category || "Recorded"}`;
            }
        });

        const selected = data.stations.find(
            item => item.station === selectedStation
        );

        if (selected) {
            setText("todayDate", new Date().toLocaleDateString("en-IN", {
                day: "numeric",
                month: "short",
                year: "numeric"
            }));

            setText("latestObservationDate", formatDate(selected.latest_date));
        }

        updateStationSelection();

    } catch (error) {
        console.error("Station overview error:", error);

        document.querySelectorAll(".station-card p").forEach(item => {
            item.textContent = "Station observations unavailable";
        });
    }
}

function selectStation(station) {
    if (!stations.includes(station)) return;

    selectedStation = station;

    if ($("stationSelect")) {
        $("stationSelect").value = station;
    }

    updateStationSelection();

    const marker = stationMarkers[station];

    if (stationMap && marker) {
        stationMap.flyTo(marker.getLatLng(), 13, {
            animate: true,
            duration: 0.6
        });

        marker.openPopup();
    }

    loadDashboard();
    loadHistory();
}

function setupMapPins() {
    const mapElement = $("bengaluruMap");

    if (!mapElement) {
        console.error("Bengaluru map container was not found.");
        return;
    }

    if (typeof L === "undefined") {
        console.error("Leaflet did not load. Check internet/CDN access.");

        mapElement.innerHTML =
            '<div class="map-error">Map library unavailable. Check your internet connection and refresh.</div>';

        return;
    }

    if (stationMap) {
        stationMap.remove();
        stationMap = null;
    }

    Object.keys(stationMarkers).forEach(key => delete stationMarkers[key]);

    stationMap = L.map(mapElement, {
        center: [12.9716, 77.5946],
        zoom: 11,
        minZoom: 9,
        maxZoom: 18,
        scrollWheelZoom: true,
        zoomControl: true
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        maxZoom: 19,
        subdomains: "abc"
    }).addTo(stationMap);

    const bounds = [];

    stations.forEach(station => {
        const coords = stationCoordinates[station];

        if (!coords || coords.length !== 2) {
            console.warn("Missing coordinates for station:", station);
            return;
        }

        const marker = L.circleMarker(coords, {
            radius: 8,
            color: "#ffffff",
            weight: 2,
            fillColor: "#29965e",
            fillOpacity: 0.95
        }).addTo(stationMap);

        marker.bindTooltip(station, {
            direction: "top",
            offset: [0, -9],
            sticky: true
        });

        marker.bindPopup(
            `<strong>${station}</strong><br>Approximate neighbourhood location`
        );

        marker.on("click", () => selectStation(station));

        stationMarkers[station] = marker;
        bounds.push(coords);
    });

    if (bounds.length > 0) {
        stationMap.fitBounds(bounds, {
            padding: [35, 35],
            maxZoom: 11
        });
    }

    updateStationSelection();

    requestAnimationFrame(() => {
        if (stationMap) {
            stationMap.invalidateSize(true);
        }
    });
}

// --------------------------------------------------
// ANALYTICS OVERVIEW
// --------------------------------------------------

async function loadAnalyticsOverview() {
    try {
        const data = await api("/api/analytics/overview");
        const dataset = data.dataset || {};
        const stats = data.pollution_statistics || {};

        setText(
            "analyticsRecords",
            Number(dataset.pollution_records || 0).toLocaleString("en-IN")
        );

        setText("analyticsStations", dataset.station_count ?? "--");
        setText("analyticsMean", number(stats.mean_pm25));
        setText("analyticsLatest", formatDate(dataset.latest_pollution_date));

    } catch (error) {
        console.error("Analytics overview error:", error);

        [
            "analyticsRecords",
            "analyticsStations",
            "analyticsMean",
            "analyticsLatest"
        ].forEach(id => setText(id, "Unavailable"));
    }
}

// --------------------------------------------------
// STATION COMPARISON CHART
// --------------------------------------------------

async function loadComparison() {
    const days = $("comparisonRange")?.value || 30;

    chartEmpty("comparisonEmpty", "Loading station comparison...");

    try {
        const data = await api(`/api/compare?days=${days}`);
        const stationData = data.stations || [];

        if (!stationData.length) {
            chartEmpty("comparisonEmpty", "No station comparison data available.");
            return;
        }

        const allLabels = [...new Set(
            stationData.flatMap(item => item.labels || [])
        )].sort();

        if (!allLabels.length) {
            chartEmpty("comparisonEmpty", "No observations found in this period.");
            return;
        }

        const datasets = stationData.map((item, index) => {
            const valueMap = new Map(
                (item.labels || []).map((date, i) => [date, item.values[i]])
            );

            return {
                label: item.station,
                data: allLabels.map(date =>
                    valueMap.has(date) ? valueMap.get(date) : null
                ),
                borderColor: chartColors[index % chartColors.length],
                backgroundColor: chartColors[index % chartColors.length],
                borderWidth: 2,
                tension: 0.3,
                spanGaps: false,
                pointRadius: allLabels.length > 90 ? 0 : 2,
                pointHoverRadius: 5
            };
        });

        if (comparisonChart) comparisonChart.destroy();

        chartReady("comparisonEmpty");

        const canvas = $("comparisonChart");

        comparisonChart = new Chart(canvas, {
            type: "line",
            data: { labels: allLabels, datasets },
            options: {
                ...baseChartOptions(),
                plugins: {
                    ...baseChartOptions().plugins,
                    tooltip: {
                        ...baseChartOptions().plugins.tooltip,
                        callbacks: {
                            label: context =>
                                `${context.dataset.label}: ${number(context.parsed.y, 2)} µg/m³`
                        }
                    }
                }
            }
        });

        setText(
            "comparisonNote",
            data.note || "Station comparison uses actual historical observations."
        );

    } catch (error) {
        console.error("Comparison error:", error);
        chartEmpty("comparisonEmpty", error.message);
    }
}

// --------------------------------------------------
// WEATHER CORRELATION CHART
// --------------------------------------------------

let correlationData = null;

const weatherLabels = {
    temperature_mean: "Temperature (°C)",
    humidity_mean: "Relative humidity (%)",
    wind_speed_mean: "Wind speed (km/h)",
    precipitation_total: "Precipitation (mm)",
    surface_pressure_mean: "Surface pressure (hPa)"
};

async function loadCorrelation() {
    const station = $("correlationStation")?.value || "";

    const query = station
        ? `?station=${encodeURIComponent(station)}`
        : "";

    chartEmpty("correlationEmpty", "Calculating weather relationships...");

    try {
        correlationData = await api(`/api/weather-correlation${query}`);
        updateCorrelationChart();

        setText(
            "correlationNote",
            correlationData.note || "Correlation represents association, not causation."
        );

    } catch (error) {
        console.error("Correlation error:", error);
        chartEmpty("correlationEmpty", error.message);
        setText("correlationValue", "--");
    }
}

function updateCorrelationChart() {
    if (!correlationData) return;

    const variable = $("correlationVariable")?.value || "temperature_mean";
    const points = correlationData.points || [];

    const validPoints = points
        .filter(point =>
            point[variable] !== null &&
            point[variable] !== undefined &&
            point.pm25 !== null &&
            point.pm25 !== undefined
        )
        .map(point => ({
            x: Number(point[variable]),
            y: Number(point.pm25),
            date: point.date,
            station: point.station
        }))
        .filter(point =>
            Number.isFinite(point.x) && Number.isFinite(point.y)
        );

    const correlation = correlationData.correlations?.[variable];

    setText("correlationValue", number(correlation, 3));

    let description = "Correlation could not be calculated for this variable.";

    if (correlation !== null && correlation !== undefined) {
        const strength = Math.abs(Number(correlation));

        const level = strength < 0.2
            ? "very weak"
            : strength < 0.4
                ? "weak"
                : strength < 0.7
                    ? "moderate"
                    : "strong";

        const direction = Number(correlation) > 0
            ? "positive"
            : Number(correlation) < 0
                ? "negative"
                : "near-zero";

        description =
            `A ${level} ${direction} linear association was observed in the matched historical records.`;
    }

    setText("correlationDescription", description);

    if (!validPoints.length) {
        if (correlationChart) {
            correlationChart.destroy();
            correlationChart = null;
        }

        chartEmpty("correlationEmpty", "No matching weather and pollution records.");
        return;
    }

    if (correlationChart) correlationChart.destroy();

    chartReady("correlationEmpty");

    correlationChart = new Chart($("correlationChart"), {
        type: "scatter",
        data: {
            datasets: [{
                label: "Daily observations",
                data: validPoints,
                backgroundColor: "rgba(147,101,245,.65)",
                borderColor: "#c8f169",
                pointRadius: 3,
                pointHoverRadius: 6
            }]
        },
        options: {
            ...baseChartOptions(),
            interaction: { mode: "nearest", intersect: true },
            plugins: {
                ...baseChartOptions().plugins,
                legend: { display: false },
                tooltip: {
                    ...baseChartOptions().plugins.tooltip,
                    callbacks: {
                        label: context => {
                            const point = context.raw;

                            return [
                                `${weatherLabels[variable]}: ${number(point.x, 2)}`,
                                `PM2.5: ${number(point.y, 2)} µg/m³`,
                                `Date: ${formatDate(point.date)}`,
                                `Station: ${point.station}`
                            ];
                        }
                    }
                }
            },
            scales: {
                x: {
                    title: {
                        display: true,
                        text: weatherLabels[variable],
                        color: "#a9b6a6"
                    },
                    grid: { color: "rgba(151,174,225,.10)" },
                    ticks: { color: "#879587" }
                },
                y: {
                    title: {
                        display: true,
                        text: "PM2.5 (µg/m³)",
                        color: "#a9b6a6"
                    },
                    beginAtZero: true,
                    grid: { color: "rgba(151,174,225,.10)" },
                    ticks: { color: "#879587" }
                }
            }
        }
    });
}

// --------------------------------------------------
// STATION COVERAGE
// --------------------------------------------------

async function loadCoverage() {
    const grid = $("coverageGrid");
    if (!grid) return;

    try {
        const data = await api("/api/coverage");

        grid.innerHTML = "";

        (data.stations || []).forEach(station => {
            const card = document.createElement("article");
            card.className = "coverage-card";

            const heading = document.createElement("h3");
            heading.textContent = station.station;

            const percentage = document.createElement("strong");

            percentage.textContent =
                station.coverage_percent === null
                    ? "--"
                    : `${number(station.coverage_percent)}%`;

            const progress = document.createElement("div");
            progress.className = "coverage-track";

            const fill = document.createElement("span");

            fill.style.width =
                `${Math.min(100, Math.max(0, Number(station.coverage_percent) || 0))}%`;

            progress.appendChild(fill);

            const dates = document.createElement("p");
            dates.textContent =
                `${formatDate(station.first_date)} — ${formatDate(station.latest_date)}`;

            const records = document.createElement("small");

            records.textContent =
                `${Number(station.actual_records).toLocaleString("en-IN")} observed days · ${Number(station.missing_calendar_days).toLocaleString("en-IN")} missing calendar days`;

            card.append(heading, percentage, progress, dates, records);
            grid.appendChild(card);
        });

        setText("coverageNote", data.note || "Calendar-day coverage summary.");

    } catch (error) {
        console.error("Coverage error:", error);
        grid.innerHTML = "";

        const message = document.createElement("p");
        message.className = "coverage-message";
        message.textContent = error.message;

        grid.appendChild(message);
    }
}

// --------------------------------------------------
// DATA QUALITY INTELLIGENCE
// --------------------------------------------------

async function loadDataQuality() {
    const summary = $("qualitySummary");
    const grid = $("qualityGrid");
    const note = $("qualityNote");

    if (!summary || !grid) return;

    try {
        const data = await api("/api/data-quality");
        const stations = Array.isArray(data.stations) ? data.stations : [];

        summary.replaceChildren();
        grid.replaceChildren();

        const statusCounts = {
            recent: 0,
            delayed: 0,
            historical: 0
        };

        let reviewTotal = 0;

        stations.forEach(station => {
            const status = String(
                station.freshness_status || "historical"
            ).toLowerCase();

            if (Object.prototype.hasOwnProperty.call(statusCounts, status)) {
                statusCounts[status]++;
            }

            reviewTotal += Number(station.high_reading_review_count) || 0;
        });

        function addSummaryCard(label, value, description) {
            const card = document.createElement("article");
            card.className = "quality-stat";

            const heading = document.createElement("span");
            heading.textContent = label;

            const strong = document.createElement("strong");
            strong.textContent = value;

            const small = document.createElement("small");
            small.textContent = description;

            card.append(heading, strong, small);
            summary.appendChild(card);
        }

        addSummaryCard(
            "DAILY RECORDS",
            Number(data.total_daily_records || 0).toLocaleString("en-IN"),
            "Loaded pollution observations"
        );

        addSummaryCard(
            "MONITORING STATIONS",
            String(data.station_count ?? stations.length),
            "Stations in the dataset"
        );

        addSummaryCard(
            "HISTORICAL STATIONS",
            String(statusCounts.historical),
            "Latest observation is over 14 days old"
        );

        addSummaryCard(
            "READINGS TO REVIEW",
            reviewTotal.toLocaleString("en-IN"),
            "PM2.5 values above 300 µg/m³"
        );

        stations.forEach(station => {
            const card = document.createElement("article");
            card.className = "quality-card";

            const status = String(
                station.freshness_status || "historical"
            ).toLowerCase();

            const headingRow = document.createElement("div");
            headingRow.className = "quality-card-heading";

            const heading = document.createElement("h3");
            heading.textContent = station.station || "Unknown station";

            const badge = document.createElement("span");
            badge.className = `quality-status status-${status}`;
            badge.textContent = status.toUpperCase();

            headingRow.append(heading, badge);

            const latest = document.createElement("p");
            latest.className = "quality-latest";

            latest.textContent =
                `Latest observation: ${formatDate(station.latest_observation)} · ` +
                `${Number(station.days_since_latest_observation || 0)} days old`;

            const coverageRow = document.createElement("div");
            coverageRow.className = "quality-coverage-row";

            const coverageLabel = document.createElement("span");
            coverageLabel.textContent = "Calendar coverage";

            const coverageValue = document.createElement("strong");

            coverageValue.textContent =
                station.coverage_percent == null
                    ? "--"
                    : `${number(station.coverage_percent)}%`;

            coverageRow.append(coverageLabel, coverageValue);

            const track = document.createElement("div");
            track.className = "coverage-track";

            const fill = document.createElement("span");

            const coverage = Math.min(
                100,
                Math.max(0, Number(station.coverage_percent) || 0)
            );

            fill.style.width = `${coverage}%`;
            track.appendChild(fill);

            const reading = station.reading_count || {};

            const average = reading.average == null
                ? "--"
                : number(reading.average);

            const median = reading.median == null
                ? "--"
                : number(reading.median);

            const density = document.createElement("p");
            density.className = "quality-detail";

            density.textContent =
                `Readings per day · average: ${average}, median: ${median}`;

            const records = document.createElement("p");
            records.className = "quality-detail";

            records.textContent =
                `${Number(station.recorded_days || 0).toLocaleString("en-IN")} recorded days · ` +
                `${Number(station.missing_calendar_days || 0).toLocaleString("en-IN")} missing days`;

            const sources = document.createElement("div");
            sources.className = "quality-sources";

            const sourceTitle = document.createElement("strong");
            sourceTitle.textContent = "DATA SOURCES";

            sources.appendChild(sourceTitle);

            const sourceCounts = station.source_counts || {};
            const sourceEntries = Object.entries(sourceCounts);

            if (sourceEntries.length) {
                sourceEntries.forEach(([source, count]) => {
                    const sourceLine = document.createElement("span");

                    sourceLine.textContent =
                        `${source}: ${Number(count).toLocaleString("en-IN")} records`;

                    sources.appendChild(sourceLine);
                });
            } else {
                const unknown = document.createElement("span");
                unknown.textContent = "Source information unavailable";
                sources.appendChild(unknown);
            }

            const missingMin = station.missing_daily_minimum_values;
            const missingMax = station.missing_daily_maximum_values;

            const missing = document.createElement("p");
            missing.className = "quality-detail";

            missing.textContent =
                `Missing daily minimum: ${missingMin == null ? "--" : Number(missingMin).toLocaleString("en-IN")} · ` +
                `Missing daily maximum: ${missingMax == null ? "--" : Number(missingMax).toLocaleString("en-IN")}`;

            const reviewCount = Number(station.high_reading_review_count) || 0;

            const review = document.createElement("div");

            review.className = reviewCount > 0
                ? "quality-review quality-review-warning"
                : "quality-review";

            const reviewHeading = document.createElement("strong");

            reviewHeading.textContent = reviewCount > 0
                ? `${reviewCount} HIGH READING(S) FLAGGED FOR REVIEW`
                : "NO HIGH READINGS FLAGGED";

            const reviewDescription = document.createElement("p");

            reviewDescription.textContent =
                "Review threshold: above 300 µg/m³. Flags do not mean the readings are invalid.";

            review.append(reviewHeading, reviewDescription);

            const examples = Array.isArray(station.high_reading_review_examples)
                ? station.high_reading_review_examples
                : [];

            if (examples.length) {
                const exampleList = document.createElement("ul");
                exampleList.className = "quality-example-list";

                examples.slice(0, 3).forEach(example => {
                    const item = document.createElement("li");

                    item.textContent =
                        `${formatDate(example.date)} · ${number(example.pm25)} µg/m³`;

                    exampleList.appendChild(item);
                });

                review.appendChild(exampleList);
            }

            card.append(
                headingRow,
                latest,
                coverageRow,
                track,
                density,
                records,
                sources,
                missing,
                review
            );

            grid.appendChild(card);
        });

        const generated = data.generated_at
            ? new Date(data.generated_at).toLocaleString("en-IN", {
                dateStyle: "medium",
                timeStyle: "short",
                timeZone: "Asia/Kolkata"
            })
            : "Unavailable";

        if (note) {
            note.textContent =
                `Dataset through ${formatDate(data.data_as_of_date)} · ` +
                `Audit generated ${generated}. ` +
                `Freshness describes the loaded dataset, not a live sensor connection.`;
        }

    } catch (error) {
        console.error("Data quality error:", error);

        summary.replaceChildren();
        grid.replaceChildren();

        const message = document.createElement("p");
        message.className = "coverage-message";

        message.textContent =
            `Unable to load data quality information: ${error.message}`;

        grid.appendChild(message);

        if (note) {
            note.textContent =
                "Check that the backend is running and /api/data-quality is available.";
        }
    }
}

// --------------------------------------------------
// CSV EXPORT
// --------------------------------------------------

function downloadHistoryCsv() {
    const days = $("historyRange")?.value || 365;

    const url =
        `/api/export/history.csv?station=${encodeURIComponent(selectedStation)}&days=${days}`;

    const link = document.createElement("a");
    link.href = url;
    link.download = "";

    document.body.appendChild(link);
    link.click();
    link.remove();
}

// --------------------------------------------------
// FIXED NAVIGATION
// --------------------------------------------------

function setupNavigation() {
    const links = Array.from(document.querySelectorAll(".nav-link"));

    // Navigation labels are explicitly connected to their correct sections.
    const navigationMap = {
        "command centre": "overview",
        "24-hour forecast": "forecast",
        "air quality trends": "history",
        "station network": "stations",
        "weather insights": "weather",
        "model evaluation": "performance",
        "about platform": "about"
    };

    function normalizeLabel(value) {
        return value
            .replace(/\s+/g, " ")
            .trim()
            .toLowerCase();
    }

    links.forEach(link => {
        const label = normalizeLabel(link.textContent);
        const targetId = navigationMap[label];

        // Use the explicit label mapping first, rather than relying on
        // the position or potentially incorrect href of a navigation link.
        const hrefTarget = link.getAttribute("href");
        const mappedTarget = targetId
            ? document.getElementById(targetId)
            : null;

        const fallbackTarget = hrefTarget && hrefTarget.startsWith("#")
            ? document.getElementById(hrefTarget.substring(1))
            : null;

        const target = mappedTarget || fallbackTarget;

        if (!target) {
            console.warn(
                "Navigation target could not be found:",
                link.textContent.trim(),
                hrefTarget
            );
            return;
        }

        // Keep the HTML link pointing to the same section as the JS mapping.
        link.setAttribute("href", `#${target.id}`);

        link.addEventListener("click", function (event) {
            event.preventDefault();

            links.forEach(item => item.classList.remove("active"));
            this.classList.add("active");

            // Update the browser hash without triggering a second jump.
            history.replaceState(null, "", `#${target.id}`);

            // Scroll to the exact target element.
            target.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        });
    });

    // Set the active navigation item based on the current URL hash.
    function updateActiveNavigation() {
        const currentHash = window.location.hash;

        links.forEach(link => {
            link.classList.toggle(
                "active",
                link.getAttribute("href") === currentHash
            );
        });
    }

    updateActiveNavigation();

    window.addEventListener("hashchange", updateActiveNavigation);
}

// --------------------------------------------------
// REVIEW 3: HELD-OUT MODEL EVALUATION
// --------------------------------------------------

let r3PredictionChart = null;
let r3ImportanceChart = null;
let r3StationChart = null;

async function loadReview3Evaluation() {
    try {
        const data = await api("/api/review3/evaluation");

        Chart.defaults.color = "#a4b39e";
        Chart.defaults.borderColor = "rgba(190,215,180,.10)";
        Chart.defaults.font.family = "Space Grotesk, sans-serif";
        Chart.defaults.font.size = 10;

        const baseline = data.metrics?.baseline || {};
        const ml = data.metrics?.ml || {};

        const fmt = (value, digits = 3) =>
            Number.isFinite(Number(value))
                ? Number(value).toFixed(digits)
                : "--";

        setText("r3-baseline-mae", fmt(baseline.MAE));
        setText("r3-ml-mae", fmt(ml.MAE));
        setText("r3-baseline-rmse", fmt(baseline.RMSE));
        setText("r3-ml-r2", fmt(ml.R2));

        setText(
            "review3-period",
            `${data.test_period.start} to ${data.test_period.end} · ${data.test_period.samples.toLocaleString()} test samples`
        );

        const daily = data.daily_predictions || [];
        const importance = data.feature_importance || [];
        const stations = data.station_comparison || [];

        if (typeof Chart === "undefined") {
            throw new Error("Chart.js is unavailable.");
        }

        if (r3PredictionChart) r3PredictionChart.destroy();
        if (r3ImportanceChart) r3ImportanceChart.destroy();
        if (r3StationChart) r3StationChart.destroy();

        r3PredictionChart = new Chart(
            document.getElementById("r3-prediction-chart"),
            {
                type: "line",
                data: {
                    labels: daily.map(x => x.target_date),
                    datasets: [
                        {
                            label: "Actual PM2.5",
                            borderColor: "#c8f169",
                            backgroundColor: "rgba(200,241,105,.10)",
                            borderWidth: 2,
                            data: daily.map(x => x.actual_next_day_pm25),
                            pointRadius: 0,
                            tension: 0.25
                        },
                        {
                            label: "Persistence baseline",
                            borderColor: "#72c7a3",
                            backgroundColor: "rgba(114,199,163,.08)",
                            borderDash: [6, 4],
                            data: daily.map(x => x.baseline_prediction),
                            borderWidth: 2,
                            pointRadius: 0,
                            tension: 0.25
                        },
                        {
                            label: "ML prediction",
                            borderColor: "#8eaeff",
                            backgroundColor: "rgba(142,174,255,.08)",
                            borderDash: [3, 3],
                            data: daily.map(x => x.ml_prediction),
                            borderWidth: 2,
                            pointRadius: 0,
                            tension: 0.25
                        }
                    ]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    interaction: { mode: "index", intersect: false },
                    scales: {
                        x: {
                            ticks: {
                                maxTicksLimit: 10,
                                maxRotation: 0
                            }
                        },
                        y: {
                            title: {
                                display: true,
                                text: "PM2.5 (µg/m³)"
                            }
                        }
                    }
                }
            }
        );

        r3ImportanceChart = new Chart(
            document.getElementById("r3-importance-chart"),
            {
                type: "bar",
                data: {
                    labels: importance.map(x => x.feature),
                    datasets: [{
                        label: "Increase in MAE",
                        backgroundColor: "rgba(200,241,105,.72)",
                        hoverBackgroundColor: "#d9ff8b",
                        borderRadius: 5,
                        barThickness: 15,
                        data: importance.map(x => x.importance_mean)
                    }]
                },
                options: {
                    indexAxis: "y",
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: { display: false }
                    }
                }
            }
        );

        r3StationChart = new Chart(
            document.getElementById("r3-station-chart"),
            {
                type: "bar",
                data: {
                    labels: stations.map(x => x.station),
                    datasets: [
                        {
                            label: "Persistence MAE",
                            backgroundColor: "rgba(114,199,163,.78)",
                            borderRadius: 4,
                            data: stations.map(x => x.baseline_mae)
                        },
                        {
                            label: "ML MAE",
                            backgroundColor: "rgba(200,241,105,.78)",
                            borderRadius: 4,
                            data: stations.map(x => x.ml_mae)
                        }
                    ]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    scales: {
                        y: { beginAtZero: true }
                    }
                }
            }
        );

        const winner = Number(baseline.MAE) < Number(ml.MAE)
            ? "The persistence baseline"
            : "The ML model";

        setText(
            "r3-conclusion",
            `${winner} achieved the lower test MAE. Persistence: MAE ${fmt(baseline.MAE)}, RMSE ${fmt(baseline.RMSE)}, R² ${fmt(baseline.R2)}. ` +
            `HistGradientBoosting: MAE ${fmt(ml.MAE)}, RMSE ${fmt(ml.RMSE)}, R² ${fmt(ml.R2)}. ` +
            `Current PM2.5 was the most influential ML feature in the post-hoc permutation importance analysis. ` +
            `These results show that a simple persistence forecast can outperform the trained ML candidate on this held-out test period.`
        );

    } catch (error) {
        console.error("Review 3 evaluation error:", error);
        setText("review3-period", "Evaluation data could not be loaded.");
        setText("r3-conclusion", error.message);
    }
}

// --------------------------------------------------
// INITIALIZATION
// --------------------------------------------------

function initializeDashboard() {
    createAnalyticsSection();
    createStationCards();
    setupMapPins();
    setupNavigation();

    $("stationSelect")?.addEventListener("change", event => {
        selectStation(event.target.value);
    });

    $("historyRange")?.addEventListener("change", loadHistory);

    loadDashboard();
    loadHistory();
    loadModelMetrics();
    loadReview3Evaluation();
    loadStationOverview();

    loadAnalyticsOverview();
    loadComparison();
    loadCorrelation();
    loadCoverage();
    loadDataQuality();
}

function updateCurrentDate() {
    setText("todayDate", new Date().toLocaleDateString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric"
    }));
}

document.addEventListener("DOMContentLoaded", () => {
    initializeDashboard();
    updateCurrentDate();
    setInterval(updateCurrentDate, 60000);
});