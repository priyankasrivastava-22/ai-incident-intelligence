function formatNumber(value) {
    if (value === null || value === undefined) return "—";
    return Number(value).toLocaleString();
}

function formatLatency(value) {
    if (value === null || value === undefined) return "—";
    return `${Number(value).toFixed(2)} ms`;
}

function formatRate(value) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) {
        return "—";
    }

    // The API already supplies the error rate as a percentage.
    return `${Number(value).toFixed(2)}%`;
}

function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, (character) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[character]);
}

function setText(id, value) {
    document.getElementById(id).textContent = value;
}

function renderServices(items) {
    const target = document.getElementById("servicesTable");

    if (!items || items.length === 0) {
        target.innerHTML =
            '<tr><td colspan="4" class="empty-state">No service statistics available yet.</td></tr>';
        return;
    }

    target.innerHTML = items.map(item => `
        <tr>
            <td>${escapeHtml(item.service)}</td>
            <td>${formatNumber(item.total_events)}</td>
            <td>${formatNumber(item.error_count)}</td>
            <td>${formatRate(item.error_rate)}</td>
        </tr>
    `).join("");
}

function renderIncidents(items) {
    const target = document.getElementById("incidentsTable");

    // The Overview no longer contains the old incidents table.
    // Incident data is displayed in the dedicated Investigation section.
    if (!target) {
        return;
    }

    if (!items || items.length === 0) {
        target.innerHTML =
            '<tr><td colspan="5" class="empty-state">No incidents recorded yet.</td></tr>';
        return;
    }

    target.innerHTML = items.map(item => `
        <tr>
            <td title="${escapeHtml(item.incident_key)}">${escapeHtml(item.title)}</td>
            <td>${escapeHtml(item.service)}</td>
            <td><span class="pill ${escapeHtml(item.severity).toLowerCase()}">${escapeHtml(item.severity)}</span></td>
            <td><span class="pill ${escapeHtml(item.status).toLowerCase()}">${escapeHtml(item.status)}</span></td>
            <td>${escapeHtml(item.environment)}</td>
        </tr>
    `).join("");
}

function renderAnomalies(items) {
    const target = document.getElementById("anomaliesTable");

    // The dedicated Anomaly Management page owns the anomaly results table.
    if (!target) {
        return;
    }

    if (!items || items.length === 0) {
        target.innerHTML =
            '<tr><td colspan="5" class="empty-state">No anomalies recorded yet.</td></tr>';
        return;
    }

    target.innerHTML = items.map(item => `
        <tr>
            <td>${escapeHtml(item.service)}</td>
            <td>${escapeHtml(item.anomaly_type)}</td>
            <td><span class="pill ${escapeHtml(item.severity).toLowerCase()}">${escapeHtml(item.severity)}</span></td>
            <td>${Number(item.anomaly_score).toFixed(4)}</td>
            <td title="${escapeHtml(item.description)}">${escapeHtml(item.description)}</td>
        </tr>
    `).join("");
}

async function loadDashboard() {
    const refreshButton = document.getElementById("refreshButton");
    refreshButton.disabled = true;
    refreshButton.textContent = "Refreshing...";

    setText("apiStatus", "Connected");

    const requests = await Promise.allSettled([
        API.getErrorSummary(),
        API.getServices(),
        API.getLatency(),
        API.getIncidents(),
        API.getAnomalies()
    ]);

    const [errors, services, latency, incidents, anomalies] = requests;

    function handleFailure(result, section) {
        if (result.status === "rejected") {
            console.error(`${section} request failed:`, result.reason);
            return true;
        }
        return false;
    }

    let failures = 0;

    if (!handleFailure(errors, "Error analytics")) {
        setText("totalEvents", formatNumber(errors.value.total_events));
        setText("errorCount", formatNumber(errors.value.error_count));
        setText("errorRate", formatRate(errors.value.error_rate));
    } else {
        failures++;
        setText("totalEvents", "Unavailable");
        setText("errorCount", "Unavailable");
        setText("errorRate", "Unavailable");
    }

    if (!handleFailure(latency, "Latency analytics")) {
        setText("averageLatency", formatLatency(latency.value.average_latency));
        setText("p95Latency", formatLatency(latency.value.p95_latency));
        setText("p99Latency", formatLatency(latency.value.p99_latency));
    } else {
        failures++;
        setText("averageLatency", "Unavailable");
        setText("p95Latency", "Unavailable");
        setText("p99Latency", "Unavailable");
    }

    if (!handleFailure(services, "Service analytics")) {
        renderServices(services.value);
    } else {
        failures++;
        document.getElementById("servicesTable").innerHTML =
            '<tr><td colspan="4" class="empty-state">Unable to load service statistics.</td></tr>';
    }

    if (!handleFailure(incidents, "Incidents")) {
        const incidentData = incidents.value;
        setText("incidentCount", formatNumber(incidentData.total));
        renderIncidents(incidentData.items);
    } else {
        failures++;
        setText("incidentCount", "Unavailable");
        renderIncidents([]);
    }

    if (!handleFailure(anomalies, "Anomalies")) {
        const anomalyData = anomalies.value;
        setText("anomalyCount", formatNumber(anomalyData.total));
        renderAnomalies(anomalyData.items);
    } else {
        failures++;
        setText("anomalyCount", "Unavailable");
        renderAnomalies([]);
    }

    setText("apiStatus", failures === 0 ? "Connected" : "Partial data");

    setText(
        "lastUpdated",
        `Last refreshed: ${new Date().toLocaleTimeString()}`
    );

    refreshButton.disabled = false;
    refreshButton.textContent = "Refresh data";
}

document.getElementById("refreshButton").addEventListener("click", loadDashboard);
