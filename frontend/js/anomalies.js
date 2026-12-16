
(() => {
    "use strict";

    const $ = id => document.getElementById(id);

    const styles = `
        .anomaly-panel { margin-top: 24px; }
        .anomaly-controls {
            display: flex;
            flex-wrap: wrap;
            gap: 12px;
            align-items: center;
            margin: 18px 0;
        }
        .anomaly-controls select,
        .anomaly-controls input {
            min-height: 42px;
            padding: 9px 12px;
            border-radius: 9px;
            border: 1px solid rgba(147,165,205,.25);
            background: #111c35;
            color: #edf2ff;
        }
        .anomaly-button {
            border: 1px solid rgba(147,101,245,.45);
            background: rgba(147,101,245,.15);
            color: #edf2ff;
            border-radius: 9px;
            padding: 11px 15px;
            cursor: pointer;
            font-weight: 700;
        }
        .anomaly-button:hover { background: rgba(147,101,245,.3); }
        .anomaly-summary {
            display: grid;
            grid-template-columns: repeat(auto-fit,minmax(130px,1fr));
            gap: 12px;
            margin: 18px 0;
        }
        .anomaly-metric {
            padding: 16px;
            border: 1px solid rgba(147,165,205,.16);
            background: rgba(255,255,255,.025);
            border-radius: 12px;
        }
        .anomaly-metric span {
            display: block;
            color: #9aa9c6;
            font-size: 11px;
            letter-spacing: 1px;
        }
        .anomaly-metric strong {
            display: block;
            font-size: 25px;
            margin-top: 8px;
            color: #edf2ff;
        }
        .anomaly-list {
            display: grid;
            gap: 14px;
            margin-top: 18px;
        }
        .anomaly-card {
            padding: 18px;
            border: 1px solid rgba(147,165,205,.18);
            border-radius: 13px;
            background: rgba(255,255,255,.025);
        }
        .anomaly-card-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            flex-wrap: wrap;
            gap: 10px;
        }
        .anomaly-card h3 { margin: 0 0 6px; color: #edf2ff; }
        .anomaly-meta { color: #9aa9c6; font-size: 13px; }
        .anomaly-severity {
            border-radius: 20px;
            padding: 5px 11px;
            font-size: 11px;
            font-weight: 800;
            background: rgba(245,166,91,.15);
            color: #f5b46f;
        }
        .anomaly-severity.high,
        .anomaly-severity.critical {
            background: rgba(239,85,105,.16);
            color: #ff8293;
        }
        .anomaly-severity.low {
            background: rgba(66,189,168,.14);
            color: #65d5bf;
        }
        .anomaly-values {
            display: grid;
            grid-template-columns: repeat(auto-fit,minmax(115px,1fr));
            gap: 10px;
            margin: 16px 0;
        }
        .anomaly-value {
            padding: 11px;
            background: rgba(0,0,0,.13);
            border-radius: 8px;
        }
        .anomaly-value span {
            display: block;
            color: #9aa9c6;
            font-size: 11px;
        }
        .anomaly-value strong {
            display: block;
            margin-top: 5px;
            color: #edf2ff;
        }
        .anomaly-reason {
            padding: 13px;
            border-left: 3px solid #f5a65b;
            background: rgba(245,166,91,.07);
            border-radius: 5px;
            color: #e9edf8;
            line-height: 1.6;
            margin-top: 12px;
        }
        .anomaly-action {
            margin-top: 10px;
            color: #9edbc9;
            line-height: 1.5;
        }
        .anomaly-evidence {
            margin-top: 12px;
            color: #aab7d0;
            font-size: 12px;
        }
        .anomaly-evidence summary { cursor: pointer; }
        .anomaly-evidence pre {
            white-space: pre-wrap;
            overflow-wrap: anywhere;
            color: #c7d1e7;
        }
        .anomaly-message {
            padding: 20px;
            color: #aab7d0;
            text-align: center;
        }
        .anomaly-downloads {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            margin: 14px 0;
        }
        @media(max-width:600px) {
            .anomaly-controls { flex-direction: column; align-items: stretch; }
            .anomaly-controls > * { width: 100%; }
            .anomaly-downloads { flex-direction: column; }
        }
    `;

    function addStyles() {
        if ($("anomalyStyles")) return;
        const style = document.createElement("style");
        style.id = "anomalyStyles";
        style.textContent = styles;
        document.head.appendChild(style);
    }

    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]);
    }

    function number(value, digits = 1) {
        if (value === null || value === undefined || value === "") return "--";
        const parsed = Number(value);
        return Number.isFinite(parsed) ? parsed.toFixed(digits) : "--";
    }

    function formatDate(value) {
        if (!value) return "--";
        const date = new Date(`${String(value).slice(0, 10)}T00:00:00`);
        return Number.isNaN(date.getTime())
            ? String(value)
            : date.toLocaleDateString("en-IN", {
                day: "numeric",
                month: "short",
                year: "numeric"
            });
    }

    async function getJson(url) {
        const response = await fetch(url);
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

    function createAnomalySection() {
        if ($("anomalyReports")) return;

        const about = document.querySelector(".about-panel");
        if (!about) {
            console.error("Could not find .about-panel to insert anomaly reports.");
            return;
        }

        const section = document.createElement("section");
        section.id = "anomalyReports";
        section.className = "section-block panel anomaly-panel";

        const stationOptions = [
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

        section.innerHTML = `
            <div class="panel-heading">
                <div>
                    <span class="section-kicker">12 / ANOMALY INTELLIGENCE</span>
                    <h2>Flagged readings. Understand why.</h2>
                    <p>Review unusual PM2.5 readings, their baseline comparisons and recommended actions.</p>
                </div>
            </div>

            <div class="anomaly-controls">
                <select id="anomalyStation" aria-label="Filter by station">
                    <option value="">All stations</option>
                    ${stationOptions.map(station =>
                        `<option value="${escapeHtml(station)}">${escapeHtml(station)}</option>`
                    ).join("")}
                </select>

                <select id="anomalySeverity" aria-label="Filter by severity">
                    <option value="">All severity levels</option>
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="critical">Critical</option>
                </select>

                <input id="anomalyStartDate" type="date" aria-label="Start date">
                <input id="anomalyEndDate" type="date" aria-label="End date">

                <button id="filterAnomalies" class="anomaly-button" type="button">
                    APPLY FILTERS
                </button>
            </div>

            <div class="anomaly-downloads">
                <button id="downloadAnomalyCsv" class="anomaly-button" type="button">
                    <i class="fa-solid fa-file-csv"></i> DOWNLOAD FULL ANOMALY CSV
                </button>
                <button id="downloadAnomalySummaryCsv" class="anomaly-button" type="button">
                    <i class="fa-solid fa-calendar-days"></i> DOWNLOAD DAILY SUMMARY CSV
                </button>
            </div>

            <div id="anomalySummary" class="anomaly-summary">
                <div class="anomaly-message">Loading anomaly summary...</div>
            </div>

            <div id="anomalyReportsList" class="anomaly-list">
                <div class="anomaly-message">Loading flagged readings...</div>
            </div>

            <p id="anomalyNote" class="analytics-footnote">
                Anomaly flags indicate unusual patterns and should be reviewed; they do not automatically mean a sensor reading is invalid.
            </p>
        `;

        about.parentNode.insertBefore(section, about);

        $("filterAnomalies").addEventListener("click", loadAnomalyReports);
        $("downloadAnomalyCsv").addEventListener("click", downloadAnomalyCsv);
        $("downloadAnomalySummaryCsv").addEventListener("click", downloadAnomalySummaryCsv);

        loadAnomalyReports();
    }

    function getAnomalyFilters() {
        const params = new URLSearchParams();

        const station = $("anomalyStation")?.value || "";
        const severity = $("anomalySeverity")?.value || "";
        const start = $("anomalyStartDate")?.value || "";
        const end = $("anomalyEndDate")?.value || "";

        if (station) params.set("station", station);
        if (severity) params.set("severity", severity);
        if (start) params.set("start_date", start);
        if (end) params.set("end_date", end);

        return params;
    }

    function addMetric(container, label, value) {
        const card = document.createElement("article");
        card.className = "anomaly-metric";

        const heading = document.createElement("span");
        heading.textContent = label;

        const strong = document.createElement("strong");
        strong.textContent = String(value);

        card.append(heading, strong);
        container.appendChild(card);
    }

    function renderAnomalySummary(reports) {
        const container = $("anomalySummary");
        if (!container) return;

        container.replaceChildren();

        const counts = {
            total: reports.length,
            low: 0,
            medium: 0,
            high: 0,
            critical: 0
        };

        reports.forEach(report => {
            const severity = String(report.severity || "").toLowerCase();
            if (Object.prototype.hasOwnProperty.call(counts, severity)) {
                counts[severity]++;
            }
        });

        addMetric(container, "FLAGGED READINGS", counts.total);
        addMetric(container, "LOW", counts.low);
        addMetric(container, "MEDIUM", counts.medium);
        addMetric(container, "HIGH", counts.high);
        addMetric(container, "CRITICAL", counts.critical);
    }

    function renderAnomalyCard(report) {
        const card = document.createElement("article");
        card.className = "anomaly-card";

        const header = document.createElement("div");
        header.className = "anomaly-card-header";

        const titleBlock = document.createElement("div");
        const heading = document.createElement("h3");
        heading.textContent = report.station || "Unknown station";

        const meta = document.createElement("div");
        meta.className = "anomaly-meta";
        meta.textContent = formatDate(report.date);

        titleBlock.append(heading, meta);

        const severity = document.createElement("span");
        const severityText = String(report.severity || "Unclassified").toLowerCase();
        severity.className = `anomaly-severity ${severityText}`;
        severity.textContent = severityText.toUpperCase();

        header.append(titleBlock, severity);

        const values = document.createElement("div");
        values.className = "anomaly-values";

        const fields = [
            ["PM2.5 READING", `${number(report.pm25, 2)} µg/m³`],
            ["BASELINE", `${number(report.baseline_pm25, 2)} µg/m³`],
            ["INCREASE", `${number(report.increase_pm25, 2)} µg/m³`],
            ["PERCENT INCREASE", report.increase_percent == null
                ? "--"
                : `${number(report.increase_percent, 1)}%`],
            ["ANOMALY SCORE", number(report.robust_anomaly_score, 2)]
        ];

        fields.forEach(([label, value]) => {
            const item = document.createElement("div");
            item.className = "anomaly-value";

            const name = document.createElement("span");
            name.textContent = label;

            const strong = document.createElement("strong");
            strong.textContent = value;

            item.append(name, strong);
            values.appendChild(item);
        });

        const reason = document.createElement("div");
        reason.className = "anomaly-reason";

        const reasonTitle = document.createElement("strong");
        reasonTitle.textContent = "WHY WAS THIS READING FLAGGED?";

        const reasonText = document.createElement("p");
        reasonText.textContent = report.explanation ||
            "The reading was identified as unusual by the anomaly detection process. No further explanation was supplied by the backend.";

        reason.append(reasonTitle, reasonText);

        const action = document.createElement("div");
        action.className = "anomaly-action";

        const actionTitle = document.createElement("strong");
        actionTitle.textContent = "RECOMMENDED ACTION: ";

        const actionText = document.createElement("span");
        actionText.textContent = report.recommended_action ||
            "Review the reading against nearby observations and the original data source.";

        action.append(actionTitle, actionText);

        card.append(header, values, reason, action);

        if (report.evidence !== undefined && report.evidence !== null) {
            const details = document.createElement("details");
            details.className = "anomaly-evidence";

            const summary = document.createElement("summary");
            summary.textContent = "View supporting evidence";

            const pre = document.createElement("pre");
            try {
                pre.textContent = typeof report.evidence === "string"
                    ? report.evidence
                    : JSON.stringify(report.evidence, null, 2);
            } catch (_) {
                pre.textContent = String(report.evidence);
            }

            details.append(summary, pre);
            card.appendChild(details);
        }

        return card;
    }

    async function loadAnomalyReports() {
        const list = $("anomalyReportsList");
        if (!list) return;

        list.innerHTML = '<div class="anomaly-message">Loading anomaly reports...</div>';

        try {
            const params = getAnomalyFilters();
            params.set("limit", "10000");

            const data = await getJson(`/api/anomalies?${params.toString()}`);

            const reports = Array.isArray(data.returned_reports)
                ? data.returned_reports
                : Array.isArray(data.reports)
                    ? data.reports
                    : Array.isArray(data.items)
                        ? data.items
                        : [];

            renderAnomalySummary(reports);
            list.replaceChildren();

            if (!reports.length) {
                list.innerHTML = `
                    <div class="anomaly-message">
                        No anomaly reports match the selected filters.
                    </div>
                `;
            } else {
                reports.forEach(report => {
                    list.appendChild(renderAnomalyCard(report));
                });
            }

            const note = $("anomalyNote");
            if (note) {
                note.textContent = data.note ||
                    `Showing ${reports.length.toLocaleString("en-IN")} anomaly report(s). Flags indicate unusual readings and should be reviewed, not automatically treated as invalid measurements.`;
            }

        } catch (error) {
            console.error("Anomaly report error:", error);
            list.innerHTML = "";
            const message = document.createElement("div");
            message.className = "anomaly-message";
            message.textContent =
                `Could not load anomaly reports: ${error.message}. Check that the backend anomaly endpoint is available.`;
            list.appendChild(message);

            const summary = $("anomalySummary");
            if (summary) {
                summary.replaceChildren();
                addMetric(summary, "REPORTS", "Unavailable");
            }
        }
    }

    function downloadFile(url, filename) {
        const link = document.createElement("a");
        link.href = url;
        link.download = filename;
        document.body.appendChild(link);
        link.click();
        link.remove();
    }

    function downloadAnomalyCsv() {
        const params = getAnomalyFilters();
        downloadFile(
            `/api/export/anomalies.csv?${params.toString()}`,
            "bengaluru_aqi_anomaly_reports.csv"
        );
    }

    function downloadAnomalySummaryCsv() {
        const params = getAnomalyFilters();
        downloadFile(
            `/api/export/anomalies/daily-summary.csv?${params.toString()}`,
            "bengaluru_aqi_anomaly_daily_summary.csv"
        );
    }

    function initialize() {
        addStyles();
        createAnomalySection();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initialize);
    } else {
        initialize();
    }
})();
