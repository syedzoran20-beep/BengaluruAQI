(() => {
    "use strict";

    const $ = id => document.getElementById(id);

    const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, c => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[c]);

    const fmt = value =>
        value == null || !Number.isFinite(Number(value))
            ? "--"
            : Number(value).toFixed(2);

    const dateFmt = value => {
        if (!value) return "--";

        const d = new Date(`${String(value).slice(0, 10)}T00:00:00`);

        return Number.isNaN(d.getTime())
            ? value
            : d.toLocaleDateString("en-IN", {
                day: "numeric",
                month: "short",
                year: "numeric"
            });
    };

    const css = `
    .xai-wrap {
        margin: 24px 0;
        padding: 22px;
        border: 1px solid rgba(147,165,205,.2);
        border-radius: 16px;
        background: rgba(17,28,53,.72);
        color: #edf2ff;
    }

    .xai-head {
        display: flex;
        justify-content: space-between;
        gap: 14px;
        align-items: flex-start;
        flex-wrap: wrap;
    }

    .xai-head h3 { margin: 5px 0 8px; }

    .xai-head p, .xai-note {
        color: #9aa9c6;
        line-height: 1.55;
    }

    .xai-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
        gap: 12px;
        margin: 18px 0;
    }

    .xai-stat {
        padding: 14px;
        border: 1px solid rgba(147,165,205,.16);
        border-radius: 11px;
        background: rgba(255,255,255,.025);
    }

    .xai-stat span {
        display: block;
        font-size: 11px;
        color: #9aa9c6;
        letter-spacing: .8px;
    }

    .xai-stat strong {
        display: block;
        font-size: 25px;
        margin-top: 7px;
    }

    .xai-tabs {
        display: flex;
        gap: 8px;
        flex-wrap: wrap;
        margin: 18px 0;
    }

    .xai-tabs button {
        padding: 9px 13px;
        border-radius: 9px;
        border: 1px solid rgba(147,165,205,.24);
        background: #111c35;
        color: #dce5f7;
        cursor: pointer;
    }

    .xai-tabs button.active {
        border-color: #9365f5;
        background: rgba(147,101,245,.2);
    }

    .xai-list {
        display: grid;
        gap: 12px;
    }

    .xai-card {
        padding: 16px;
        border: 1px solid rgba(147,165,205,.17);
        border-radius: 12px;
        background: rgba(255,255,255,.025);
    }

    .xai-card-top {
        display: flex;
        justify-content: space-between;
        gap: 10px;
        flex-wrap: wrap;
    }

    .xai-card h4 { margin: 0 0 5px; }

    .xai-meta {
        font-size: 12px;
        color: #9aa9c6;
    }

    .xai-pill {
        font-size: 10px;
        font-weight: 800;
        padding: 5px 9px;
        border-radius: 20px;
        background: rgba(245,166,91,.15);
        color: #f5b46f;
        height: max-content;
    }

    .xai-values {
        display: flex;
        gap: 16px;
        flex-wrap: wrap;
        margin: 12px 0;
        color: #dce5f7;
        font-size: 13px;
    }

    .xai-explain {
        padding: 12px;
        border-left: 3px solid #9365f5;
        background: rgba(147,101,245,.08);
        border-radius: 6px;
        line-height: 1.6;
    }

    .xai-action {
        margin-top: 10px;
        color: #9edbc9;
        line-height: 1.5;
    }

    .xai-empty {
        padding: 18px;
        text-align: center;
        color: #9aa9c6;
    }

    @media(max-width:600px) {
        .xai-wrap { padding: 15px; }
        .xai-head { display: block; }
    }
    `;

    let payload = null;
    let activeTab = "readings";

    function insertPanel() {
        if ($("modelExplainability")) return true;

        const anchor = $("modelMae");

        const host =
            anchor?.closest(".panel") ||
            anchor?.closest("section") ||
            document.querySelector(".model-evaluation");

        if (!host) return false;

        const style = document.createElement("style");
        style.id = "modelExplainabilityStyles";
        style.textContent = css;
        document.head.appendChild(style);

        const section = document.createElement("section");
        section.id = "modelExplainability";
        section.className = "xai-wrap";

        section.innerHTML = `
            <div class="xai-head">
                <div>
                    <span class="section-kicker">AI / MODEL EXPLAINABILITY</span>
                    <h3>Why were these values flagged?</h3>
                    <p>
                        Evidence-based explanations for extreme PM2.5 readings
                        and unusually large next-day forecast errors.
                    </p>
                </div>

                <button
                    id="refreshModelExplanations"
                    class="anomaly-button"
                    type="button">
                    REFRESH ANALYSIS
                </button>
            </div>

            <div id="xaiStats" class="xai-grid">
                <div class="xai-empty">Analysing flagged values...</div>
            </div>

            <div class="xai-tabs">
                <button type="button" data-xai-tab="readings" class="active">
                    High PM2.5 readings
                </button>

                <button type="button" data-xai-tab="errors">
                    Large forecast errors
                </button>
            </div>

            <div id="xaiList" class="xai-list">
                <div class="xai-empty">Generating explanations...</div>
            </div>

            <p id="xaiNote" class="xai-note">
                Explanations are based on measured data and transparent rules.
                They do not prove the physical cause of pollution.
            </p>
        `;

        host.insertAdjacentElement("afterend", section);

        section.querySelectorAll("[data-xai-tab]").forEach(button => {
            button.addEventListener("click", () => {
                activeTab = button.dataset.xaiTab;

                section.querySelectorAll("[data-xai-tab]").forEach(b => {
                    b.classList.toggle("active", b === button);
                });

                render();
            });
        });

        $("refreshModelExplanations").addEventListener("click", load);

        return true;
    }

    function renderCards(items, type) {
        const list = $("xaiList");
        list.replaceChildren();

        if (!items?.length) {
            list.innerHTML = `
                <div class="xai-empty">
                    No ${type === "readings"
                        ? "extreme readings"
                        : "large persistence-reference errors"}
                    were flagged by the current review rules.
                </div>
            `;
            return;
        }

        items.forEach(item => {
            const card = document.createElement("article");
            card.className = "xai-card";

            const isReading = type === "readings";

            const valueLine = isReading
                ? `PM2.5: <b>${fmt(item.pm25)} µg/m³</b>
                   · Previous baseline: <b>${fmt(item.baseline_pm25)} µg/m³</b>
                   · Increase: <b>${fmt(item.increase_pm25)} µg/m³</b>`
                : `Actual next day: <b>${fmt(item.actual_pm25)} µg/m³</b>
                   · Persistence reference: <b>${fmt(item.reference_prediction_pm25)} µg/m³</b>
                   · Absolute error: <b>${fmt(item.absolute_error_pm25)} µg/m³</b>`;

            card.innerHTML = `
                <div class="xai-card-top">
                    <div>
                        <h4>${escapeHtml(item.station)}</h4>
                        <div class="xai-meta">${escapeHtml(dateFmt(item.date))}</div>
                    </div>

                    <span class="xai-pill">
                        ${isReading ? "EXTREME VALUE REVIEW" : "LARGE REFERENCE ERROR"}
                    </span>
                </div>

                <div class="xai-values">${valueLine}</div>

                <div class="xai-explain">
                    <b>AI EXPLANATION</b><br>
                    ${escapeHtml(item.explanation)}
                </div>

                <div class="xai-action">
                    <b>Recommended next step:</b>
                    ${escapeHtml(item.recommended_action)}
                </div>
            `;

            list.appendChild(card);
        });
    }

    function render() {
        if (!payload) return;

        const stats = $("xaiStats");

        stats.innerHTML = `
            <div class="xai-stat">
                <span>EXTREME READINGS</span>
                <strong>${Number(payload.high_reading_review_count || 0).toLocaleString("en-IN")}</strong>
            </div>

            <div class="xai-stat">
                <span>LARGE REFERENCE ERRORS</span>
                <strong>${Number(payload.forecast_error_count || 0).toLocaleString("en-IN")}</strong>
            </div>

            <div class="xai-stat">
                <span>REVIEW THRESHOLD</span>
                <strong>300</strong>
                <small>µg/m³ PM2.5</small>
            </div>

            <div class="xai-stat">
                <span>ERROR THRESHOLD</span>
                <strong>${fmt(payload.forecast_error_threshold_pm25)}</strong>
                <small>µg/m³ · dataset-derived</small>
            </div>
        `;

        renderCards(
            activeTab === "readings"
                ? payload.high_reading_reviews
                : payload.forecast_error_reviews,
            activeTab
        );

        $("xaiNote").textContent = activeTab === "readings"
            ? "High readings are review flags, not automatic data errors. The explanation compares the value with its preceding station history and available same-date/weather context."
            : "Important: these per-row errors are measured against the persistence reference (tomorrow = today). The current saved evaluation report contains aggregate ML metrics, not row-level predictions from the trained ML candidates. These are not labelled as ML-model residuals.";
    }

    async function load() {
        if (!insertPanel()) return;

        $("xaiList").innerHTML = `
            <div class="xai-empty">
                Analysing the dataset and preparing explanations...
            </div>
        `;

        try {
            const response = await fetch("/api/model-explanations?limit=200");

            if (!response.ok) {
                throw new Error(`API request failed (${response.status})`);
            }

            payload = await response.json();
            render();

        } catch (error) {
            console.error("Model explainability error:", error);

            $("xaiList").innerHTML = `
                <div class="xai-empty">
                    Could not load explanations: ${escapeHtml(error.message)}.
                    Confirm that the backend router is connected and restart the API.
                </div>
            `;
        }
    }

    function start() {
        if (insertPanel()) {
            load();
        } else {
            console.warn(
                "Model explainability panel: could not find #modelMae. " +
                "Ensure the model evaluation section exists before loading this script."
            );
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();