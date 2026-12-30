"use strict";

let currentIncidentsPage = 1;
let currentIncidentsTotalPages = 1;
let selectedIncidentId = null;

function incidentElement(id) {
    return document.getElementById(id);
}

function incidentEscape(value) {
    if (value === null || value === undefined || value === "") {
        return "—";
    }

    if (typeof escapeHtml === "function") {
        return escapeHtml(String(value));
    }

    return String(value).replace(/[&<>"']/g, character => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[character]);
}

function incidentDate(value) {
    if (!value) return "—";

    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return incidentEscape(value);
    }

    return date.toLocaleString();
}

function incidentNumber(value, digits = 2) {
    if (value === null || value === undefined || value === "") {
        return "—";
    }

    const number = Number(value);

    return Number.isFinite(number)
        ? number.toFixed(digits)
        : "—";
}

function incidentConfidence(value) {
    if (value === null || value === undefined) return "—";

    const number = Number(value);

    if (!Number.isFinite(number)) return incidentEscape(value);

    return `${(number >= 0 && number <= 1 ? number * 100 : number).toFixed(1)}%`;
}

function setIncidentMessage(id, message, isError = false) {
    const element = incidentElement(id);
    if (!element) return;

    element.textContent = message;
    element.classList.toggle("error-message", isError);
}

function setIncidentButtonBusy(button, busy, busyText) {
    if (!button) return;

    if (busy) {
        button.dataset.originalText = button.textContent.trim();
        button.disabled = true;
        button.textContent = busyText;
    } else {
        button.disabled = false;

        if (button.dataset.originalText) {
            button.textContent = button.dataset.originalText;
            delete button.dataset.originalText;
        }
    }
}

function getIncidentFilters() {
    return {
        status: incidentElement("incidentStatusFilter")?.value || "",
        severity: incidentElement("incidentSeverityFilter")?.value || "",
        service: incidentElement("incidentServiceFilter")?.value.trim() || ""
    };
}

function resetIncidentInvestigation() {
    selectedIncidentId = null;

    incidentElement("incidentDetailPanel")?.classList.add("hidden");

    incidentElement("incidentDetailError").textContent = "";

    incidentElement("incidentSummary").innerHTML = "";

    incidentElement("incidentEvidenceList").innerHTML =
        '<p class="empty-state">Select an incident to inspect its evidence.</p>';

    incidentElement("incidentSignalsTable").innerHTML =
        '<tr><td colspan="6" class="empty-state">No incident selected.</td></tr>';

    incidentElement("rootCauseResults").innerHTML =
        '<p class="empty-state">Run root-cause analysis to view findings.</p>';

    incidentElement("copilotResponse").innerHTML =
        '<p class="empty-state">Ask a question to investigate this incident.</p>';

    setIncidentMessage("rootCauseStatus", "");
    setIncidentMessage("copilotStatus", "");
}

function renderIncidentList(items) {
    const table = incidentElement("incidentInvestigationTable");

    if (!table) return;

    if (!Array.isArray(items) || items.length === 0) {
        table.innerHTML =
            '<tr><td colspan="7" class="empty-state">No incidents found.</td></tr>';
        return;
    }

    table.innerHTML = items.map(incident => `
        <tr>
            <td>
                <strong>${incidentEscape(incident.incident_key || incident.title)}</strong>
                <div class="muted">${incidentEscape(incident.title)}</div>
            </td>
            <td>${incidentEscape(incident.service)}</td>
            <td><span class="pill">${incidentEscape(incident.severity)}</span></td>
            <td><span class="pill">${incidentEscape(incident.status)}</span></td>
            <td>${incidentEscape(incident.environment)}</td>
            <td>${incidentDate(incident.start_time)}</td>
            <td>
                <button
                    type="button"
                    class="secondary-button"
                    data-incident-id="${incidentEscape(incident.id)}">
                    Investigate
                </button>
            </td>
        </tr>
    `).join("");
}

async function loadIncidents(page = 1) {
    const table = incidentElement("incidentInvestigationTable");

    if (!table) return;

    currentIncidentsPage = Math.max(1, page);

    table.innerHTML =
        '<tr><td colspan="7" class="empty-state">Loading incidents...</td></tr>';

    setIncidentMessage("incidentListMessage", "Loading incidents...");

    try {
        const response = await API.searchIncidents({
            ...getIncidentFilters(),
            page: currentIncidentsPage,
            page_size: 10
        });

        const items = response.items || [];

        currentIncidentsPage = response.page || currentIncidentsPage;
        currentIncidentsTotalPages = Math.max(1, response.total_pages || 1);

        renderIncidentList(items);

        setIncidentMessage(
            "incidentListMessage",
            `${response.total ?? items.length} incident(s) found.`
        );

        const paginationInfo = incidentElement("incidentPaginationInfo");

        if (paginationInfo) {
            paginationInfo.textContent =
                `Page ${currentIncidentsPage} of ${currentIncidentsTotalPages}`;
        }

        incidentElement("previousIncidentsPage").disabled =
            currentIncidentsPage <= 1;

        incidentElement("nextIncidentsPage").disabled =
            currentIncidentsPage >= currentIncidentsTotalPages;

    } catch (error) {
        table.innerHTML =
            '<tr><td colspan="7" class="empty-state">Unable to load incidents.</td></tr>';

        setIncidentMessage(
            "incidentListMessage",
            error.message || "Failed to load incidents.",
            true
        );
    }
}

function renderIncidentSummary(incident) {
    const summary = incidentElement("incidentSummary");

    const fields = [
        ["Incident key", incident.incident_key],
        ["Severity", incident.severity],
        ["Status", incident.status],
        ["Service", incident.service],
        ["Environment", incident.environment],
        ["Started", incidentDate(incident.start_time)],
        ["Ended", incidentDate(incident.end_time)],
        ["Root cause", incident.root_cause],
        ["Confidence", incidentConfidence(incident.confidence)]
    ];

    summary.innerHTML = fields.map(([label, value]) => `
        <article class="metric-card">
            <span class="muted">${incidentEscape(label)}</span>
            <strong>${incidentEscape(value)}</strong>
        </article>
    `).join("");
}

function renderIncidentEvidence(evidence) {
    const container = incidentElement("incidentEvidenceList");

    if (!Array.isArray(evidence) || evidence.length === 0) {
        container.innerHTML =
            '<p class="empty-state">No normalized evidence is linked to this incident.</p>';
        return;
    }

    container.innerHTML = evidence.map(item => `
        <article class="incident-evidence-item">
            <div class="section-heading">
                <strong>${incidentEscape(item.event_type || item.source)}</strong>
                <span class="pill">${incidentEscape(item.severity)}</span>
            </div>
            <p>${incidentEscape(item.message)}</p>
            <div class="muted">
                ${incidentEscape(item.layer)} ·
                ${incidentEscape(item.service)} ·
                ${incidentDate(item.timestamp)}
            </div>
            <div class="muted">
                Host: ${incidentEscape(item.host)}
                | Trace: ${incidentEscape(item.trace_id)}
            </div>
        </article>
    `).join("");
}

function renderIncidentSignals(signals) {
    const table = incidentElement("incidentSignalsTable");

    if (!Array.isArray(signals) || signals.length === 0) {
        table.innerHTML =
            '<tr><td colspan="6" class="empty-state">No detection signals are linked to this incident.</td></tr>';
        return;
    }

    table.innerHTML = signals.map(signal => `
        <tr>
            <td>${incidentEscape(signal.signal_type)}</td>
            <td>${incidentDate(signal.signal_time)}</td>
            <td>${incidentNumber(signal.score)}</td>
            <td>${incidentNumber(signal.baseline)}</td>
            <td>${incidentNumber(signal.current_value)}</td>
            <td>${incidentNumber(signal.threshold)}</td>
        </tr>
    `).join("");
}

async function loadIncidentDetails(incidentId) {
    selectedIncidentId = incidentId;

    const panel = incidentElement("incidentDetailPanel");

    panel.classList.remove("hidden");

    incidentElement("incidentDetailTitle").textContent = "Loading incident...";
    incidentElement("incidentDetailSubtitle").textContent = "";
    incidentElement("incidentSummary").innerHTML = "";
    incidentElement("incidentEvidenceList").innerHTML =
        '<p class="empty-state">Loading evidence...</p>';

    incidentElement("incidentSignalsTable").innerHTML =
        '<tr><td colspan="6" class="empty-state">Loading signals...</td></tr>';

    incidentElement("incidentDetailError").textContent = "";

    incidentElement("rootCauseResults").innerHTML =
        '<p class="empty-state">Run root-cause analysis to view findings.</p>';

    incidentElement("copilotResponse").innerHTML =
        '<p class="empty-state">Ask a question to investigate this incident.</p>';

    setIncidentMessage("rootCauseStatus", "");
    setIncidentMessage("copilotStatus", "");

    panel.scrollIntoView({ behavior: "smooth", block: "start" });

    try {
        const response = await API.getIncidentDetails(incidentId);

        if (selectedIncidentId !== incidentId) return;

        const incident = response.incident;

        incidentElement("incidentDetailTitle").textContent =
            incident.title || incident.incident_key || "Incident details";

        incidentElement("incidentDetailSubtitle").textContent =
            `${incident.service || "Unknown service"} | ${incident.environment || "Unknown environment"}`;

        renderIncidentSummary(incident);
        renderIncidentEvidence(response.evidence || []);
        renderIncidentSignals(response.signals || []);

    } catch (error) {
        if (selectedIncidentId !== incidentId) return;

        incidentElement("incidentDetailError").textContent =
            error.message || "Unable to load incident details.";
    }
}

function renderRootCauseAnalysis(result) {
    const container = incidentElement("rootCauseResults");

    const candidates = Array.isArray(result.candidates)
        ? result.candidates
        : [];

    const candidateHtml = candidates.length
        ? candidates.map(candidate => `
            <article class="incident-analysis-card">
                <h3>${incidentEscape(candidate.label || candidate.cause)}</h3>
                <p><strong>Category:</strong> ${incidentEscape(candidate.cause)}</p>
                <p><strong>Heuristic confidence:</strong>
                    ${incidentConfidence(candidate.heuristic_confidence)}
                </p>
                <h4>Reasons</h4>
                <ul>
                    ${(candidate.reasons || []).map(reason =>
                        `<li>${incidentEscape(reason)}</li>`
                    ).join("")}
                </ul>
                <h4>Recommendations</h4>
                <ul>
                    ${(candidate.recommendations || []).map(item =>
                        `<li>${incidentEscape(item)}</li>`
                    ).join("")}
                </ul>
                <p class="muted">
                    Evidence references: ${(candidate.evidence_ids || []).length}
                    | Signal references: ${(candidate.signal_ids || []).length}
                </p>
            </article>
        `).join("")
        : '<p class="empty-state">No ranked root-cause candidates were returned.</p>';

    container.innerHTML = `
        <article class="incident-analysis-card">
            <h3>Analysis summary</h3>
            <p>${incidentEscape(result.summary)}</p>
            <p><strong>Root cause:</strong> ${incidentEscape(result.root_cause)}</p>
            <p><strong>Confidence:</strong> ${incidentConfidence(result.confidence)}</p>
            <p><strong>Confidence type:</strong> ${incidentEscape(result.confidence_type)}</p>
            <p><strong>Impact:</strong> ${incidentEscape(result.impact)}</p>
            <p class="muted">
                Evidence: ${incidentEscape(result.evidence_count)}
                | Signals: ${incidentEscape(result.signal_count)}
                | Model: ${incidentEscape(result.model)}
            </p>
        </article>

        <h3>Ranked candidates</h3>
        ${candidateHtml}

        <article class="incident-analysis-card">
            <h3>Recommendations</h3>
            <ul>
                ${(result.recommendations || []).map(item =>
                    `<li>${incidentEscape(item)}</li>`
                ).join("")}
            </ul>
        </article>
    `;
}

async function runRootCauseAnalysis() {
    if (!selectedIncidentId) {
        setIncidentMessage("rootCauseStatus", "Select an incident first.", true);
        return;
    }

    const button = incidentElement("analyzeRootCauseButton");

    setIncidentButtonBusy(button, true, "Analyzing...");
    setIncidentMessage("rootCauseStatus", "Generating root-cause analysis...");

    try {
        const result = await API.analyzeIncidentRootCause(selectedIncidentId);

        if (selectedIncidentId !== result.incident_id) return;

        renderRootCauseAnalysis(result);

        setIncidentMessage("rootCauseStatus", "Root-cause analysis completed.");

    } catch (error) {
        setIncidentMessage(
            "rootCauseStatus",
            error.message || "Root-cause analysis failed.",
            true
        );
    } finally {
        setIncidentButtonBusy(button, false);
    }
}

function renderCopilotResponse(result) {
    const container = incidentElement("copilotResponse");

    const sections = [
        ["Summary", result.summary],
        ["Evidence explanation", result.evidence_explanation],
        ["Root-cause explanation", result.root_cause_explanation],
        ["Impact explanation", result.impact_explanation],
        ["Investigation guidance", result.investigation_guidance],
        ["Uncertainty", result.uncertainty]
    ];

    container.innerHTML = `
        <article class="incident-analysis-card">
            <div class="section-heading">
                <h3>Copilot response</h3>
                <span class="pill">Rule-based copilot</span>
            </div>
            <p>${incidentEscape(result.answer)}</p>
            <p class="muted">
                Generator: ${incidentEscape(result.generator)}
                | Type: ${incidentEscape(result.generation_type)}
            </p>
        </article>

        ${sections.map(([heading, content]) => `
            <article class="incident-analysis-card">
                <h3>${incidentEscape(heading)}</h3>
                <p>${incidentEscape(content)}</p>
            </article>
        `).join("")}

        <article class="incident-analysis-card">
            <h3>Recommendations</h3>
            <ul>
                ${(result.recommendations || []).map(item =>
                    `<li>${incidentEscape(item)}</li>`
                ).join("")}
            </ul>
        </article>

        <p class="muted">
            Evidence considered: ${incidentEscape(result.evidence_count)}
            | Signals considered: ${incidentEscape(result.signal_count)}
        </p>
    `;
}

async function askIncidentCopilot(event) {
    event.preventDefault();

    if (!selectedIncidentId) {
        setIncidentMessage("copilotStatus", "Select an incident first.", true);
        return;
    }

    const question = incidentElement("copilotQuestion").value.trim();

    if (!question) {
        setIncidentMessage("copilotStatus", "Enter a question first.", true);
        return;
    }

    const incidentId = selectedIncidentId;
    const button = incidentElement("copilotSubmitButton");

    setIncidentButtonBusy(button, true, "Thinking...");
    setIncidentMessage("copilotStatus", "Preparing investigation response...");

    try {
        const result = await API.askIncidentCopilot(incidentId, question);

        if (selectedIncidentId !== incidentId) return;

        renderCopilotResponse(result);

        setIncidentMessage("copilotStatus", "Response generated.");

    } catch (error) {
        setIncidentMessage(
            "copilotStatus",
            error.message || "Copilot request failed.",
            true
        );
    } finally {
        setIncidentButtonBusy(button, false);
    }
}

function initializeIncidentInvestigation() {
    if (!incidentElement("incidentFilterForm")) return;

    incidentElement("incidentFilterForm").addEventListener("submit", event => {
        event.preventDefault();
        resetIncidentInvestigation();
        loadIncidents(1);
    });

    incidentElement("clearIncidentFilters").addEventListener("click", () => {
        incidentElement("incidentFilterForm").reset();
        resetIncidentInvestigation();
        loadIncidents(1);
    });

    incidentElement("refreshIncidentsButton").addEventListener("click", () => {
        loadIncidents(currentIncidentsPage);

        if (selectedIncidentId) {
            loadIncidentDetails(selectedIncidentId);
        }
    });

    incidentElement("previousIncidentsPage").addEventListener("click", () => {
        if (currentIncidentsPage > 1) {
            resetIncidentInvestigation();
            loadIncidents(currentIncidentsPage - 1);
        }
    });

    incidentElement("nextIncidentsPage").addEventListener("click", () => {
        if (currentIncidentsPage < currentIncidentsTotalPages) {
            resetIncidentInvestigation();
            loadIncidents(currentIncidentsPage + 1);
        }
    });

    incidentElement("incidentInvestigationTable").addEventListener("click", event => {
        const button = event.target.closest("[data-incident-id]");

        if (button) {
            loadIncidentDetails(button.getAttribute("data-incident-id"));
        }
    });

    incidentElement("closeIncidentDetails").addEventListener("click", () => {
        resetIncidentInvestigation();
    });

    incidentElement("analyzeRootCauseButton").addEventListener("click", runRootCauseAnalysis);

    incidentElement("incidentCopilotForm").addEventListener("submit", askIncidentCopilot);

    document.querySelectorAll('a[href="#incidents"]').forEach(link => {
        link.addEventListener("click", () => {
            if (API.getToken()) {
                loadIncidents(1);
            }
        });
    });

    if (API.getToken()) {
        loadIncidents(1);
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeIncidentInvestigation);
} else {
    initializeIncidentInvestigation();
}