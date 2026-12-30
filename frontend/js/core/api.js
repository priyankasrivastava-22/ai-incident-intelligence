const API = {
    tokenKey: "incident_intelligence_token",

    getToken() {
        return localStorage.getItem(this.tokenKey);
    },

    setToken(token) {
        localStorage.setItem(this.tokenKey, token);
    },

    clearToken() {
        localStorage.removeItem(this.tokenKey);
    },

    async request(path, options = {}) {
        const headers = new Headers(options.headers || {});
        const token = this.getToken();

        if (token) {
            headers.set("Authorization", `Bearer ${token}`);
        }

        if (options.body && !(options.body instanceof FormData)) {
            headers.set("Content-Type", "application/json");
        }

        const controller = new AbortController();
        const timeoutId = window.setTimeout(
            () => controller.abort(),
            15000
        );

        let response;

        try {
            response = await fetch(path, {
                ...options,
                headers,
                signal: controller.signal
            });
        } catch (error) {
            if (error.name === "AbortError") {
                throw new Error(`Request timed out after 15 seconds: ${path}`);
            }

            throw error;
        } finally {
            window.clearTimeout(timeoutId);
        }

        if (response.status === 401) {
            this.clearToken();
            window.dispatchEvent(new Event("auth-expired"));
        }

        const contentType = response.headers.get("content-type") || "";
        const data = contentType.includes("application/json")
            ? await response.json()
            : await response.text();

        if (!response.ok) {
            const message = typeof data === "object"
                ? data.detail || data.message || `Request failed (${response.status})`
                : data || `Request failed (${response.status})`;

            throw new Error(
                typeof message === "string"
                    ? message
                    : JSON.stringify(message)
            );
        }

        return data;
    },

    register(email, password) {
        return this.request("/api/v1/auth/register", {
            method: "POST",
            body: JSON.stringify({ email, password })
        });
    },

    login(email, password) {
        return this.request("/api/v1/auth/login", {
            method: "POST",
            body: JSON.stringify({ email, password })
        });
    },

    getCurrentUser() {
        return this.request("/api/v1/auth/me");
    },

    getErrorSummary() {
        return this.request("/api/v1/logs/analytics/errors");
    },

    getServices() {
        return this.request("/api/v1/logs/analytics/services");
    },

    getLatency() {
        return this.request("/api/v1/logs/analytics/latency");
    },

    getIncidents() {
        return this.request("/api/v1/incidents?page=1&page_size=5");
    },

    getAnomalies() {
        return this.request("/api/v1/anomalies?page=1&page_size=5");
    },

    searchAnomalies(params = {}) {
        const query = new URLSearchParams();

        Object.entries(params).forEach(([key, value]) => {
            if (value !== "" && value !== null && value !== undefined) {
                query.set(key, value);
            }
        });

        return this.request(`/api/v1/anomalies?${query.toString()}`);
    },

    searchIncidents(params = {}) {
        const query = new URLSearchParams();

        Object.entries(params).forEach(([key, value]) => {
            if (value !== "" && value !== null && value !== undefined) {
                query.set(key, value);
            }
        });

        return this.request(`/api/v1/incidents?${query.toString()}`);
    },

    getIncidentDetails(incidentId) {
        return this.request(
            `/api/v1/incidents/${encodeURIComponent(incidentId)}`
        );
    },

    analyzeIncidentRootCause(incidentId) {
        return this.request(
            `/api/v1/incidents/${encodeURIComponent(incidentId)}/root-cause-analysis`,
            { method: "POST" }
        );
    },

    askIncidentCopilot(incidentId, message) {
        return this.request(
            `/api/v1/incidents/${encodeURIComponent(incidentId)}/copilot`,
            {
                method: "POST",
                body: JSON.stringify({ message })
            }
        );
    },

    searchLogs(params) {
        const query = new URLSearchParams();

        Object.entries(params).forEach(([key, value]) => {
            if (value !== "" && value !== null && value !== undefined) {
                query.set(key, value);
            }
        });

        return this.request(`/api/v1/logs/search?${query.toString()}`);
    },

    uploadLogFile(formData) {
        return this.request("/api/v1/logs/upload", {
            method: "POST",
            body: formData
        });
    },

    submitManualLogs(payload) {
        return this.request("/api/v1/logs/manual", {
            method: "POST",
            body: JSON.stringify(payload)
        });
    }
};
