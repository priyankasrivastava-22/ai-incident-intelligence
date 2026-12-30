let currentLogsPage = 1;
let currentLogsTotalPages = 0;

function showLogMessage(elementId, message, isError = false) {
    const element = document.getElementById(elementId);
    element.textContent = message;
    element.classList.toggle("error-message", isError);
}

function setFormBusy(buttonId, busy, normalText, busyText) {
    const button = document.getElementById(buttonId);
    button.disabled = busy;
    button.textContent = busy ? busyText : normalText;
}

function formatLogTimestamp(value) {
    if (!value) return "—";

    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString();
}

document.getElementById("uploadLogForm").addEventListener("submit", async (event) => {
    event.preventDefault();

    const file = document.getElementById("logFile").files[0];

    if (!file) {
        showLogMessage("uploadResult", "Please select a log file.", true);
        return;
    }

    const formData = new FormData();
    formData.append("file", file);
    formData.append("service", document.getElementById("uploadService").value.trim());
    formData.append("environment", document.getElementById("uploadEnvironment").value.trim());

    setFormBusy("uploadButton", true, "Upload logs", "Uploading...");
    showLogMessage("uploadResult", "");

    try {
        const result = await API.uploadLogFile(formData);

        showLogMessage(
            "uploadResult",
            `Accepted: ${result.filename} | Status: ${result.processing_status} | Entries: ${result.total_entries}`
        );

        event.target.reset();
    } catch (error) {
        showLogMessage("uploadResult", error.message, true);
    } finally {
        setFormBusy("uploadButton", false, "Upload logs", "Uploading...");
    }
});

document.getElementById("manualLogForm").addEventListener("submit", async (event) => {
    event.preventDefault();

    const payload = {
        service: document.getElementById("manualService").value.trim(),
        environment: document.getElementById("manualEnvironment").value.trim(),
        content: document.getElementById("manualContent").value
    };

    setFormBusy("manualButton", true, "Submit logs", "Submitting...");
    showLogMessage("manualResult", "");

    try {
        const result = await API.submitManualLogs(payload);

        showLogMessage(
            "manualResult",
            `Accepted | Status: ${result.processing_status} | Entries: ${result.total_entries}`
        );

        event.target.reset();
    } catch (error) {
        showLogMessage("manualResult", error.message, true);
    } finally {
        setFormBusy("manualButton", false, "Submit logs", "Submitting...");
    }
});

function getLogSearchFilters(page) {
    return {
        service: document.getElementById("filterService").value.trim(),
        environment: document.getElementById("filterEnvironment").value.trim(),
        level: document.getElementById("filterLevel").value,
        status_code: document.getElementById("filterStatus").value,
        trace_id: document.getElementById("filterTrace").value.trim(),
        search: document.getElementById("filterSearch").value.trim(),
        page,
        page_size: 20,
        sort_by: "timestamp",
        sort_order: "desc"
    };
}

function renderLogResults(items) {
    const target = document.getElementById("logsTable");

    if (!items || items.length === 0) {
        target.innerHTML =
            '<tr><td colspan="7" class="empty-state">No matching log events found.</td></tr>';
        return;
    }

    target.innerHTML = items.map(item => `
        <tr>
            <td>${escapeHtml(formatLogTimestamp(item.timestamp))}</td>
            <td>${escapeHtml(item.service)}</td>
            <td><span class="pill ${escapeHtml(item.level).toLowerCase()}">${escapeHtml(item.level)}</span></td>
            <td class="log-message-cell" title="${escapeHtml(item.message)}">${escapeHtml(item.message)}</td>
            <td>${item.status_code ?? "—"}</td>
            <td>${item.response_time == null ? "—" : `${Number(item.response_time).toFixed(2)} ms`}</td>
            <td title="${escapeHtml(item.trace_id || "")}">${escapeHtml(item.trace_id || "—")}</td>
        </tr>
    `).join("");
}

async function searchLogs(page = 1) {
    const target = document.getElementById("logsTable");
    const errorTarget = document.getElementById("logsSearchError");

    errorTarget.textContent = "";
    target.innerHTML =
        '<tr><td colspan="7" class="empty-state">Searching logs...</td></tr>';

    try {
        const result = await API.searchLogs(getLogSearchFilters(page));

        currentLogsPage = result.page;
        currentLogsTotalPages = result.total_pages;

        renderLogResults(result.items);

        document.getElementById("logsPaginationInfo").textContent =
            `Page ${result.page} of ${result.total_pages} · ${formatNumber(result.total)} matching events`;

        document.getElementById("previousLogsPage").disabled =
            result.page <= 1;

        document.getElementById("nextLogsPage").disabled =
            result.page >= result.total_pages;
    } catch (error) {
        target.innerHTML =
            '<tr><td colspan="7" class="empty-state">Unable to retrieve log events.</td></tr>';

        errorTarget.textContent = error.message;
    }
}

document.getElementById("logSearchForm").addEventListener("submit", (event) => {
    event.preventDefault();
    searchLogs(1);
});

document.getElementById("clearLogFilters").addEventListener("click", () => {
    document.getElementById("logSearchForm").reset();
    searchLogs(1);
});

document.getElementById("previousLogsPage").addEventListener("click", () => {
    if (currentLogsPage > 1) {
        searchLogs(currentLogsPage - 1);
    }
});

document.getElementById("nextLogsPage").addEventListener("click", () => {
    if (currentLogsPage < currentLogsTotalPages) {
        searchLogs(currentLogsPage + 1);
    }
});

function navigateToSection(sectionId) {
    const sections = document.querySelectorAll(".main-content > section");

    sections.forEach(section => {
        if (sectionId === "overview") {
            section.classList.toggle("hidden", section.id === "logs");
        } else {
            section.classList.toggle("hidden", section.id !== sectionId);
        }
    });

    document.querySelectorAll(".nav-link").forEach(link => {
        link.classList.toggle(
            "active",
            link.getAttribute("href") === `#${sectionId}`
        );
    });
}

document.querySelectorAll(".nav-link").forEach(link => {
    link.addEventListener("click", event => {
        event.preventDefault();

        const sectionId = link.getAttribute("href").substring(1);
        navigateToSection(sectionId);
        history.replaceState(null, "", `#${sectionId}`);
    });
});
