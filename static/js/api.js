/* SupportFlow AI - API client | Was made by Oleh Datsyk
 * Thin fetch wrapper around every backend REST endpoint. */

const API = (() => {
  async function request(path, options = {}) {
    const opts = Object.assign({ headers: {} }, options);
    if (opts.body && typeof opts.body !== "string") {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    let response;
    try {
      response = await fetch(path, opts);
    } catch (err) {
      throw new Error("Network error - could not reach the server.");
    }
    let data = null;
    try {
      data = await response.json();
    } catch (err) {
      data = null;
    }
    if (!response.ok) {
      const detail = (data && data.detail) ? data.detail : `Request failed (${response.status})`;
      const message = Array.isArray(detail) ? detail.map(d => d.msg).join("; ") : detail;
      throw new Error(message);
    }
    return data;
  }

  function qs(params) {
    const clean = {};
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== "") clean[k] = v;
    });
    const s = new URLSearchParams(clean).toString();
    return s ? `?${s}` : "";
  }

  return {
    health: () => request("/api/health"),

    createTicket: (payload) => request("/api/tickets", { method: "POST", body: payload }),
    listTickets: (filters) => request(`/api/tickets${qs(filters)}`),
    getTicket: (id) => request(`/api/tickets/${id}`),
    updateTicket: (id, payload) => request(`/api/tickets/${id}`, { method: "PATCH", body: payload }),
    reprocessTicket: (id, providerMode) => request(`/api/tickets/${id}/reprocess${qs({ provider_mode: providerMode })}`, { method: "POST" }),
    getTicketWorkflow: (id) => request(`/api/tickets/${id}/workflow`),
    respondToTicket: (id, payload) => request(`/api/tickets/${id}/respond`, { method: "POST", body: payload }),
    reopenTicket: (id) => request(`/api/tickets/${id}/reopen`, { method: "POST" }),
    closeTicket: (id) => request(`/api/tickets/${id}/close`, { method: "POST" }),
    addNote: (id, payload) => request(`/api/tickets/${id}/notes`, { method: "POST", body: payload }),
    getNotes: (id) => request(`/api/tickets/${id}/notes`),
    getHumanReviewQueue: () => request("/api/tickets/human-review"),

    listArticles: (filters) => request(`/api/knowledge-base${qs(filters)}`),
    getArticle: (id) => request(`/api/knowledge-base/${id}`),
    createArticle: (payload) => request("/api/knowledge-base", { method: "POST", body: payload }),
    updateArticle: (id, payload) => request(`/api/knowledge-base/${id}`, { method: "PUT", body: payload }),
    deleteArticle: (id) => request(`/api/knowledge-base/${id}`, { method: "DELETE" }),
    toggleArticle: (id) => request(`/api/knowledge-base/${id}/toggle`, { method: "PATCH" }),

    getAnalyticsSummary: () => request("/api/analytics/summary"),
    getAnalyticsCharts: () => request("/api/analytics/charts"),

    getProviderStatus: () => request("/api/providers/status"),
    getProviderLogs: (limit) => request(`/api/providers/logs${qs({ limit })}`),

    getAgents: () => request("/api/agents"),

    getSettings: () => request("/api/settings"),
    updateSettings: (payload) => request("/api/settings", { method: "PUT", body: payload }),
  };
})();
