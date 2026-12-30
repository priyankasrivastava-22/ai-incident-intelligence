"use strict";

let currentAnomaliesPage = 1;
let currentAnomaliesTotalPages = 1;

function anomalyElement(id) {
    return document.getElementById(id);
}

function escapeAnomalyHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}

function formatAnomalyDate(value) {
    if (!value) return "—";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) return "—";

    return date.toLocaleString();
}

function getAnomalyFilters() {
    return {
        severity: anomalyElement("anomalySeverityFilter").value,
        service: anomalyElement("anomalyServiceFilter").value.trim(),
        anomaly_type: anomalyElement("anomalyTypeFilter").value.trim()
    };
}

function renderAnomaliesList(items) {
    const table = anomalyElement("anomalyManagementTable");

    if (!items || items.length === 0) {
        table.innerHTML =
            '<tr><td colspan="6" class="empty-state">No anomalies match the selected filters.</td></tr>';
        return;
    }

    table.innerHTML = items.map(item => {
        const severity = escapeAnomalyHtml(item.severity || "unknown");

        return `
            <tr>
                <td>${escapeAnomalyHtml(item.service)}</td>
                <td>${escapeAnomalyHtml(item.anomaly_type)}</td>
                <td>
                    <span class="pill ${severity.toLowerCase()}">${severity}</span>
                </td>
                <td>${Number.isFinite(Number(item.anomaly_score))
                    ? Number(item.anomaly_score).toFixed(4)
                    : "—"}</td>
                <td>${escapeAnomalyHtml(formatAnomalyDate(item.timestamp))}</td>
                <td title="${escapeAnomalyHtml(item.description)}">
                    ${escapeAnomalyHtml(item.description)}
                </td>
            </tr>
        `;
    }).join("");
}

async function loadAnomalies(page = 1) {
    const table = anomalyElement("anomalyManagementTable");
    const errorTarget = anomalyElement("anomalyFilterError");
    const refreshButton = anomalyElement("refreshAnomaliesButton");

    errorTarget.textContent = "";
    table.innerHTML =
        '<tr><td colspan="6" class="empty-state">Loading anomalies...</td></tr>';

    refreshButton.disabled = true;
    refreshButton.textContent = "Loading...";

    try {
        const response = await API.searchAnomalies({
            ...getAnomalyFilters(),
            page,
            page_size: 10
        });

        currentAnomaliesPage = response.page || page;
        currentAnomaliesTotalPages = response.total_pages || 0;

        renderAnomaliesList(response.items);

        anomalyElement("anomalyResultsCount").textContent =
            `${response.total} matching anomalies`;

        anomalyElement("anomalyPaginationInfo").textContent =
            response.total_pages > 0
                ? `Page ${response.page} of ${response.total_pages}`
                : "No pages";

        anomalyElement("previousAnomaliesPage").disabled =
            currentAnomaliesPage <= 1;

        anomalyElement("nextAnomaliesPage").disabled =
            currentAnomaliesPage >= currentAnomaliesTotalPages;

    } catch (error) {
        console.error("Anomaly request failed:", error);

        table.innerHTML =
            '<tr><td colspan="6" class="empty-state">Unable to retrieve anomalies.</td></tr>';

        anomalyElement("anomalyResultsCount").textContent =
            "Anomaly data unavailable";

        anomalyElement("anomalyPaginationInfo").textContent =
            "Pagination unavailable";

        errorTarget.textContent = error.message ||
            "Unable to load anomalies. Please try again.";
    } finally {
        refreshButton.disabled = false;
        refreshButton.textContent = "Refresh anomalies";
    }
}

function initializeAnomalyManagement() {
    const form = anomalyElement("anomalyFilterForm");

    if (!form) return;

    form.addEventListener("submit", event => {
        event.preventDefault();
        loadAnomalies(1);
    });

    anomalyElement("clearAnomalyFilters").addEventListener("click", () => {
        form.reset();
        loadAnomalies(1);
    });

    anomalyElement("refreshAnomaliesButton").addEventListener("click", () => {
        loadAnomalies(currentAnomaliesPage);
    });

    anomalyElement("previousAnomaliesPage").addEventListener("click", () => {
        if (currentAnomaliesPage > 1) {
            loadAnomalies(currentAnomaliesPage - 1);
        }
    });

    anomalyElement("nextAnomaliesPage").addEventListener("click", () => {
        if (currentAnomaliesPage < currentAnomaliesTotalPages) {
            loadAnomalies(currentAnomaliesPage + 1);
        }
    });

    document.querySelectorAll('a[href="#anomalies"]').forEach(link => {
        link.addEventListener("click", () => {
            if (API.getToken()) {
                loadAnomalies(1);
            }
        });
    });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeAnomalyManagement);
} else {
    initializeAnomalyManagement();
}