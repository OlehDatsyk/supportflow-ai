/* SupportFlow AI - frontend application logic | Was made by Oleh Datsyk
 * Vanilla-JS single page app: hash router + page renderers, all talking to
 * the REST API defined in api.js. No build step required. */

// ---------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------
function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str === null || str === undefined ? "" : String(str);
  return div.innerHTML;
}

function slugClass(value) {
  return (value || "").toString().toLowerCase().replace(/[^a-z]/g, "");
}

function formatDate(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  if (isNaN(d)) return "-";
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function formatDuration(seconds) {
  if (seconds === null || seconds === undefined) return "-";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  if (seconds < 3600) return `${Math.round(seconds / 60)}m`;
  return `${(seconds / 3600).toFixed(1)}h`;
}

function truncateText(text, len = 140) {
  if (!text) return "";
  return text.length > len ? text.slice(0, len - 1).trim() + "..." : text;
}

let toastSeq = 0;
function toast(message, type = "info") {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  const id = ++toastSeq;
  el.className = `toast${type === "error" ? " toast-error" : type === "success" ? " toast-success" : ""}`;
  el.textContent = message;
  el.dataset.id = id;
  container.appendChild(el);
  setTimeout(() => { el.remove(); }, 4500);
}

function badgePriority(priority) {
  return `<span class="badge badge-priority-${slugClass(priority)}"><span class="badge-dot"></span>${escapeHtml(priority || "Medium")}</span>`;
}
function badgeSentiment(sentiment) {
  return `<span class="badge badge-sentiment-${slugClass(sentiment)}">${escapeHtml(sentiment || "Unknown")}</span>`;
}
function badgeStatus(status) {
  return `<span class="badge badge-status-${slugClass(status)}">${escapeHtml(status || "New")}</span>`;
}
function badgeProvider(provider) {
  if (!provider) return `<span class="badge badge-provider">Not yet processed</span>`;
  const names = { openai: "OpenAI", anthropic: "Claude", gemini: "Gemini" };
  return `<span class="badge badge-provider">Powered by ${escapeHtml(names[provider] || provider)}</span>`;
}

function confidenceColor(score) {
  if (score >= 90) return "var(--status-good)";
  if (score >= 70) return "var(--status-warning)";
  return "var(--status-critical)";
}

function confidenceMeter(score) {
  const s = score || 0;
  return `
    <div class="confidence-meter">
      <div class="confidence-bar"><div class="confidence-bar-fill" style="width:${s}%;background:${confidenceColor(s)}"></div></div>
      <div class="confidence-value">${s.toFixed(1)}%</div>
    </div>`;
}

function emptyState(icon, title, sub) {
  return `<div class="state-block"><div class="state-icon">${icon}</div><div class="state-title">${escapeHtml(title)}</div><div>${escapeHtml(sub || "")}</div></div>`;
}

function errorState(message) {
  return `<div class="state-block"><div class="state-icon">⚠️</div><div class="state-title">Something went wrong</div><div>${escapeHtml(message)}</div></div>`;
}

function loadingBlock() {
  return `<div class="loading-inline"><div class="spinner"></div> Loading...</div>`;
}

// ---------------------------------------------------------------------
// App state / cache
// ---------------------------------------------------------------------
const AppState = {
  agents: [],
  providerStatus: [],
};

async function loadAgents() {
  try {
    const data = await API.getAgents();
    AppState.agents = data.agents;
  } catch (err) { /* non-fatal */ }
}

async function refreshProviderIndicator() {
  const el = document.getElementById("provider-indicator");
  try {
    const data = await API.getProviderStatus();
    AppState.providerStatus = data.providers;
    const configured = data.providers.filter(p => p.configured).map(p => p.name);
    el.textContent = configured.length ? `AI Providers: ${configured.join(", ")}` : "No AI providers configured";
    el.title = configured.length ? "" : "Add OPENAI_API_KEY / ANTHROPIC_API_KEY / GEMINI_API_KEY to your .env file";
  } catch (err) {
    el.textContent = "AI providers unavailable";
  }
}

// ---------------------------------------------------------------------
// Router
// ---------------------------------------------------------------------
const ROUTES = {
  "dashboard": { title: "Dashboard", sub: "Overview of your support workflow", render: renderDashboard },
  "tickets": { title: "Tickets", sub: "Search, filter, and manage every support ticket", render: renderTickets },
  "workflow": { title: "Workflow", sub: "How SupportFlow AI processes a ticket end to end", render: renderWorkflowPage },
  "knowledge-base": { title: "Knowledge Base", sub: "Articles the AI uses to ground its responses (RAG)", render: renderKnowledgeBase },
  "human-review": { title: "Human Review", sub: "Tickets requiring a support agent's judgment", render: renderHumanReview },
  "analytics": { title: "Analytics", sub: "Workflow performance across all tickets", render: renderAnalytics },
  "simulator": { title: "Customer Simulator", sub: "Submit a test message and watch the workflow run live", render: renderSimulator },
  "settings": { title: "Settings", sub: "Confidence thresholds and AI provider configuration", render: renderSettings },
};

function currentRoute() {
  const hash = (location.hash || "#/dashboard").replace("#/", "");
  return ROUTES[hash] ? hash : "dashboard";
}

async function router() {
  const routeKey = currentRoute();
  const route = ROUTES[routeKey];
  document.querySelectorAll(".nav-item").forEach(el => el.classList.toggle("active", el.dataset.route === routeKey));
  document.getElementById("page-title").textContent = route.title;
  document.getElementById("page-subtitle").textContent = route.sub;
  const content = document.getElementById("page-content");
  content.innerHTML = loadingBlock();
  document.getElementById("sidebar").classList.remove("open");
  try {
    await route.render(content);
  } catch (err) {
    content.innerHTML = errorState(err.message);
  }
}

window.addEventListener("hashchange", () => { closeDrawer(); router(); });
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".nav-item").forEach(el => {
    el.addEventListener("click", () => { location.hash = `#/${el.dataset.route}`; });
  });
  document.getElementById("sidebar-toggle-btn").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("open");
  });
  loadAgents();
  refreshProviderIndicator();
  router();
});

// =======================================================================
// DASHBOARD
// =======================================================================
async function renderDashboard(content) {
  const [summary, charts, ticketsData] = await Promise.all([
    API.getAnalyticsSummary(), API.getAnalyticsCharts(), API.listTickets({ limit: 6 }),
  ]);

  content.innerHTML = `
    <div class="grid grid-cols-4 mb-16">
      ${statTile("Total Tickets", summary.total_tickets, "🎫")}
      ${statTile("Open Tickets", summary.open_tickets, "📬")}
      ${statTile("Resolved", summary.resolved_tickets, "✅")}
      ${statTile("Human Review", summary.human_review_count, "🧑‍💻")}
      ${statTile("Critical Tickets", summary.critical_tickets, "🚨")}
      ${statTile("Avg. Resolution Time", formatDuration(summary.avg_response_time_seconds), "⏱️")}
      ${statTile("Auto-Resolution Rate", `${summary.auto_resolution_rate}%`, "🤖")}
      ${statTile("AI Success Rate", `${summary.ai_success_rate}%`, "📶")}
    </div>
    <div class="grid grid-cols-2 mb-16">
      <div class="card">
        <div class="card-title">Tickets by Status</div>
        <div class="chart-wrap chart-sm"><canvas id="chart-status"></canvas></div>
        <div class="legend-row" id="legend-status"></div>
      </div>
      <div class="card">
        <div class="card-title">Tickets by Priority</div>
        <div class="chart-wrap chart-sm"><canvas id="chart-priority"></canvas></div>
        <div class="legend-row" id="legend-priority"></div>
      </div>
    </div>
    <div class="card">
      <div class="card-title">Recent Tickets <a href="#/tickets" class="btn btn-sm btn-ghost">View all -></a></div>
      <div id="recent-tickets-table"></div>
    </div>
  `;

  sfRenderBarChart("chart-status", charts.tickets_by_status, "legend-status");
  sfRenderBarChart("chart-priority", sortByPriority(charts.tickets_by_priority), "legend-priority");
  document.getElementById("recent-tickets-table").innerHTML = renderTicketsTable(ticketsData.tickets, { compact: true });
  bindTicketRowClicks(content);
}

function statTile(label, value, icon) {
  return `<div class="card stat-tile">
    <div class="stat-label">${icon} ${escapeHtml(label)}</div>
    <div class="stat-value">${value}</div>
  </div>`;
}

const PRIORITY_ORDER = ["Critical", "High", "Medium", "Low"];
function sortByPriority(items) {
  return [...items].sort((a, b) => PRIORITY_ORDER.indexOf(a.label) - PRIORITY_ORDER.indexOf(b.label));
}

// =======================================================================
// TICKETS TABLE (shared by Dashboard, Tickets, Human Review)
// =======================================================================
function renderTicketsTable(tickets, opts = {}) {
  if (!tickets.length) return emptyState("🗂️", "No tickets yet", "Tickets created by customers or the simulator will show up here.");
  const rows = tickets.map(t => `
    <tr data-ticket-id="${t.id}">
      <td class="mono text-sm">${escapeHtml(t.ticket_number)}</td>
      <td>
        <div style="font-weight:600">${escapeHtml(truncateText(t.subject, 60))}</div>
        <div class="text-muted text-sm">${escapeHtml(t.customer && (t.customer.name || t.customer.email) || "Unknown customer")}</div>
      </td>
      <td>${escapeHtml(t.category || "Uncategorized")}</td>
      <td>${badgePriority(t.priority)}</td>
      <td>${badgeSentiment(t.sentiment)}</td>
      <td>${badgeStatus(t.status)}</td>
      ${opts.compact ? "" : `<td>${t.confidence_score != null ? t.confidence_score.toFixed(0) + "%" : "-"}</td>`}
      <td class="text-muted text-sm">${formatDate(t.created_at)}</td>
    </tr>
  `).join("");

  return `<div class="table-wrap"><table>
    <thead><tr>
      <th>Ticket</th><th>Subject / Customer</th><th>Category</th><th>Priority</th><th>Sentiment</th><th>Status</th>
      ${opts.compact ? "" : "<th>Confidence</th>"}<th>Created</th>
    </tr></thead>
    <tbody>${rows}</tbody>
  </table></div>`;
}

function bindTicketRowClicks(scope) {
  scope.querySelectorAll("tr[data-ticket-id]").forEach(row => {
    row.addEventListener("click", () => openTicketDrawer(parseInt(row.dataset.ticketId, 10)));
  });
}

// =======================================================================
// TICKETS PAGE
// =======================================================================
async function renderTickets(content) {
  content.innerHTML = `
    <div class="card mb-16">
      <div class="filters-bar">
        <div class="field search"><label>Search</label><input id="f-search" placeholder="Ticket #, name, email, subject, message..."></div>
        <div class="field"><label>Status</label><select id="f-status"><option value="">All</option>${optionList(STATUSES)}</select></div>
        <div class="field"><label>Priority</label><select id="f-priority"><option value="">All</option>${optionList(PRIORITY_ORDER)}</select></div>
        <div class="field"><label>Category</label><select id="f-category"><option value="">All</option>${optionList(CATEGORIES)}</select></div>
        <div class="field"><label>Sentiment</label><select id="f-sentiment"><option value="">All</option>${optionList(SENTIMENTS)}</select></div>
        <div class="field"><button class="btn btn-primary" id="f-apply">Apply Filters</button></div>
      </div>
    </div>
    <div class="card"><div id="tickets-table-area">${loadingBlock()}</div>
      <div class="flex-between mt-12">
        <span class="text-muted text-sm" id="tickets-count"></span>
        <div class="flex-gap">
          <button class="btn btn-sm" id="tickets-prev"><- Previous</button>
          <button class="btn btn-sm" id="tickets-next">Next -></button>
        </div>
      </div>
    </div>
  `;

  let offset = 0;
  const limit = 20;

  async function load() {
    const filters = {
      search: val("f-search"), status: val("f-status"), priority: val("f-priority"),
      category: val("f-category"), sentiment: val("f-sentiment"), limit, offset,
    };
    const area = document.getElementById("tickets-table-area");
    area.innerHTML = loadingBlock();
    try {
      const data = await API.listTickets(filters);
      area.innerHTML = renderTicketsTable(data.tickets);
      bindTicketRowClicks(area);
      document.getElementById("tickets-count").textContent = `Showing ${data.tickets.length} of ${data.total} tickets`;
      document.getElementById("tickets-prev").disabled = offset === 0;
      document.getElementById("tickets-next").disabled = offset + limit >= data.total;
    } catch (err) {
      area.innerHTML = errorState(err.message);
    }
  }

  function val(id) { return document.getElementById(id).value; }

  document.getElementById("f-apply").addEventListener("click", () => { offset = 0; load(); });
  document.getElementById("f-search").addEventListener("keydown", (e) => { if (e.key === "Enter") { offset = 0; load(); } });
  document.getElementById("tickets-prev").addEventListener("click", () => { offset = Math.max(0, offset - limit); load(); });
  document.getElementById("tickets-next").addEventListener("click", () => { offset += limit; load(); });

  await load();
}

function optionList(values) {
  return values.map(v => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join("");
}

const STATUSES = ["New", "Processing", "Waiting for Customer", "Waiting for Human", "Resolved", "Closed"];
const CATEGORIES = ["Billing", "Technical Support", "Account", "Login", "Subscription", "Product", "Refund",
  "Shipping", "Complaint", "Feature Request", "General Question", "Other"];
const SENTIMENTS = ["Positive", "Neutral", "Negative", "Angry", "Urgent"];

// =======================================================================
// HUMAN REVIEW PAGE
// =======================================================================
async function renderHumanReview(content) {
  content.innerHTML = loadingBlock();
  const data = await API.getHumanReviewQueue();
  if (!data.tickets.length) {
    content.innerHTML = `<div class="card">${emptyState("✅", "Nothing needs review right now", "Tickets that AI could not confidently auto-resolve will appear here, sorted by priority.")}</div>`;
    return;
  }
  content.innerHTML = `<div class="card">
    <div class="card-title">Requires Human Review <span class="hint">${data.total} ticket${data.total === 1 ? "" : "s"} - sorted by priority</span></div>
    ${renderTicketsTable(data.tickets)}
  </div>`;
  bindTicketRowClicks(content);
}

// =======================================================================
// KNOWLEDGE BASE PAGE
// =======================================================================
async function renderKnowledgeBase(content) {
  content.innerHTML = `
    <div class="page-header">
      <div><p>The AI only uses facts from these articles (RAG) when drafting responses.</p></div>
      <button class="btn btn-primary" id="kb-new-btn">+ New Article</button>
    </div>
    <div class="filters-bar">
      <div class="field search"><label>Search</label><input id="kb-search" placeholder="Search title, content, tags..."></div>
      <div class="field"><button class="btn" id="kb-search-btn">Search</button></div>
    </div>
    <div id="kb-list">${loadingBlock()}</div>
  `;

  async function load() {
    const q = document.getElementById("kb-search").value;
    const listEl = document.getElementById("kb-list");
    listEl.innerHTML = loadingBlock();
    try {
      const data = await API.listArticles({ q });
      listEl.innerHTML = data.articles.length ? data.articles.map(articleCard).join("") :
        emptyState("📚", "No articles found", "Try a different search or create a new article.");
      listEl.querySelectorAll("[data-edit-id]").forEach(btn => btn.addEventListener("click", () => openArticleForm(parseInt(btn.dataset.editId, 10), load)));
      listEl.querySelectorAll("[data-toggle-id]").forEach(btn => btn.addEventListener("click", async () => {
        try { await API.toggleArticle(btn.dataset.toggleId); toast("Article updated", "success"); load(); }
        catch (err) { toast(err.message, "error"); }
      }));
      listEl.querySelectorAll("[data-delete-id]").forEach(btn => btn.addEventListener("click", async () => {
        if (!confirm("Delete this article permanently?")) return;
        try { await API.deleteArticle(btn.dataset.deleteId); toast("Article deleted", "success"); load(); }
        catch (err) { toast(err.message, "error"); }
      }));
    } catch (err) {
      listEl.innerHTML = errorState(err.message);
    }
  }

  document.getElementById("kb-new-btn").addEventListener("click", () => openArticleForm(null, load));
  document.getElementById("kb-search-btn").addEventListener("click", load);
  document.getElementById("kb-search").addEventListener("keydown", (e) => { if (e.key === "Enter") load(); });

  await load();
}

function articleCard(a) {
  return `<div class="kb-article-card ${a.enabled ? "" : "disabled"}">
    <div class="flex-between">
      <div class="kb-article-title">${escapeHtml(a.title)} ${a.enabled ? "" : '<span class="badge badge-status-closed">Disabled</span>'}</div>
      <div class="flex-gap">
        <button class="btn btn-sm" data-edit-id="${a.id}">Edit</button>
        <button class="btn btn-sm" data-toggle-id="${a.id}">${a.enabled ? "Disable" : "Enable"}</button>
        <button class="btn btn-sm btn-danger" data-delete-id="${a.id}">Delete</button>
      </div>
    </div>
    <div class="kb-article-meta">${escapeHtml(a.category)} ${a.tags ? "· " + escapeHtml(a.tags) : ""}</div>
    <div class="kb-article-excerpt">${escapeHtml(truncateText(a.content, 220))}</div>
  </div>`;
}

async function openArticleForm(articleId, onSaved) {
  let article = { title: "", category: "General", content: "", tags: "", enabled: true };
  if (articleId) {
    const data = await API.getArticle(articleId);
    article = data.article;
  }
  const body = `
    <div class="field"><label>Title</label><input id="kb-form-title" value="${escapeHtml(article.title)}"></div>
    <div class="field-row">
      <div class="field"><label>Category</label><select id="kb-form-category">${optionList(CATEGORIES.concat(["General"]))}</select></div>
      <div class="field"><label>Tags (comma separated)</label><input id="kb-form-tags" value="${escapeHtml(article.tags)}"></div>
    </div>
    <div class="field"><label>Content</label><textarea id="kb-form-content" style="min-height:220px">${escapeHtml(article.content)}</textarea></div>
    <div class="field"><label><input type="checkbox" id="kb-form-enabled" style="width:auto" ${article.enabled ? "checked" : ""}> Enabled (used in AI responses)</label></div>
  `;
  openDrawer(articleId ? "Edit Article" : "New Article", body, [
    { label: "Cancel", cls: "btn" },
    { label: articleId ? "Save Changes" : "Create Article", cls: "btn btn-primary", onClick: async () => {
      const payload = {
        title: document.getElementById("kb-form-title").value.trim(),
        category: document.getElementById("kb-form-category").value,
        tags: document.getElementById("kb-form-tags").value.trim(),
        content: document.getElementById("kb-form-content").value.trim(),
        enabled: document.getElementById("kb-form-enabled").checked,
      };
      if (!payload.title || !payload.content) { toast("Title and content are required.", "error"); return false; }
      try {
        if (articleId) await API.updateArticle(articleId, payload); else await API.createArticle(payload);
        toast("Article saved", "success");
        onSaved();
        return true;
      } catch (err) { toast(err.message, "error"); return false; }
    } },
  ]);
  setTimeout(() => { const sel = document.getElementById("kb-form-category"); if (sel) sel.value = article.category || "General"; }, 0);
}

// =======================================================================
// ANALYTICS PAGE
// =======================================================================
async function renderAnalytics(content) {
  const [summary, charts] = await Promise.all([API.getAnalyticsSummary(), API.getAnalyticsCharts()]);
  content.innerHTML = `
    <div class="grid grid-cols-4 mb-16">
      ${statTile("Total Tickets", summary.total_tickets, "🎫")}
      ${statTile("Auto-Resolution Rate", `${summary.auto_resolution_rate}%`, "🤖")}
      ${statTile("Human Escalation Rate", `${charts.human_escalation_rate}%`, "🧑‍💻")}
      ${statTile("AI Success Rate", `${summary.ai_success_rate}%`, "📶")}
    </div>
    <div class="grid grid-cols-2 mb-16">
      <div class="card"><div class="card-title">Tickets by Category</div>
        <div class="chart-wrap"><canvas id="c-category"></canvas></div><div class="legend-row" id="l-category"></div></div>
      <div class="card"><div class="card-title">Tickets by Priority</div>
        <div class="chart-wrap"><canvas id="c-priority"></canvas></div><div class="legend-row" id="l-priority"></div></div>
    </div>
    <div class="grid grid-cols-2 mb-16">
      <div class="card"><div class="card-title">Tickets by Sentiment</div>
        <div class="chart-wrap"><canvas id="c-sentiment"></canvas></div><div class="legend-row" id="l-sentiment"></div></div>
      <div class="card"><div class="card-title">Tickets by Status</div>
        <div class="chart-wrap"><canvas id="c-status"></canvas></div><div class="legend-row" id="l-status"></div></div>
    </div>
    <div class="card">
      <div class="card-title">AI Provider Usage <span class="hint">Successful + fallback calls, by provider</span></div>
      ${charts.ai_provider_usage.length ? `<div class="chart-wrap chart-sm"><canvas id="c-provider"></canvas></div><div class="legend-row" id="l-provider"></div>` :
        emptyState("🤖", "No AI calls logged yet", "Submit a ticket via the Customer Simulator to see provider usage here.")}
    </div>
  `;
  sfRenderBarChart("c-category", charts.tickets_by_category, "l-category");
  sfRenderBarChart("c-priority", sortByPriority(charts.tickets_by_priority), "l-priority");
  sfRenderBarChart("c-sentiment", charts.tickets_by_sentiment, "l-sentiment");
  sfRenderBarChart("c-status", charts.tickets_by_status, "l-status");
  if (charts.ai_provider_usage.length) sfRenderDoughnutChart("c-provider", charts.ai_provider_usage, "l-provider");
}

// =======================================================================
// WORKFLOW PAGE
// =======================================================================
async function renderWorkflowPage(content) {
  const ticketsData = await API.listTickets({ limit: 25 });
  content.innerHTML = `
    <div class="card mb-16">
      <div class="card-title">The SupportFlow AI Pipeline</div>
      <div class="grid grid-cols-4" style="gap:8px">
        ${["Customer Message", "AI Classification", "Sentiment", "Priority", "Knowledge Search", "Response Generation", "Confidence", "Auto Reply / Human Review"]
          .map((s, i) => `<div class="card" style="padding:10px 12px;text-align:center;font-size:12.5px;font-weight:600">${i + 1}. ${escapeHtml(s)}</div>`).join("")}
      </div>
      <p class="help-text mt-12">Every ticket runs through all 12 engine steps (see README) - this is the simplified view. Select a ticket below to see the actual run, including timing, AI provider used, and any errors.</p>
    </div>
    <div class="card">
      <div class="field"><label>Select a ticket to inspect</label>
        <select id="wf-ticket-select"><option value="">- Choose a ticket -</option>
          ${ticketsData.tickets.map(t => `<option value="${t.id}">${escapeHtml(t.ticket_number)} - ${escapeHtml(truncateText(t.subject, 50))}</option>`).join("")}
        </select>
      </div>
      <div id="wf-detail"></div>
    </div>
  `;
  document.getElementById("wf-ticket-select").addEventListener("change", async (e) => {
    const id = e.target.value;
    const detail = document.getElementById("wf-detail");
    if (!id) { detail.innerHTML = ""; return; }
    detail.innerHTML = loadingBlock();
    try {
      const data = await API.getTicketWorkflow(id);
      detail.innerHTML = data.runs.length ? data.runs.map(run => `
        <div class="divider"></div>
        <div class="flex-between mb-12">
          <strong>Run started ${formatDate(run.started_at)}</strong>
          <span class="badge ${run.status === "success" ? "badge-status-resolved" : "badge-status-waitingforhuman"}">${escapeHtml(run.status)}</span>
        </div>
        ${renderWorkflowTimeline(run.steps)}
      `).join("") : emptyState("🔀", "No workflow runs yet", "This ticket has not been processed.");
    } catch (err) { detail.innerHTML = errorState(err.message); }
  });
}

function renderWorkflowTimeline(steps) {
  if (!steps || !steps.length) return emptyState("🔀", "No steps recorded", "");
  return `<div class="workflow-timeline">${steps.map(s => {
    const dotClass = s.status === "success" ? "ok" : s.status === "failed" ? "fail" : "skip";
    const dotIcon = s.status === "success" ? "✓" : s.status === "failed" ? "✕" : "-";
    return `<div class="workflow-step">
      <div class="step-line"><div class="step-dot ${dotClass}">${dotIcon}</div><div class="step-connector"></div></div>
      <div class="step-body">
        <div class="step-title">${escapeHtml(s.name)} ${s.provider ? badgeProvider(s.provider) : ""}</div>
        <div class="step-meta">${s.duration_ms} ms${s.error ? ` · Error: ${escapeHtml(s.error)}` : ""}</div>
        ${s.result ? `<div class="step-result"><pre>${escapeHtml(JSON.stringify(s.result, null, 2))}</pre></div>` : ""}
      </div>
    </div>`;
  }).join("")}</div>`;
}

// =======================================================================
// CUSTOMER SIMULATOR PAGE
// =======================================================================
const EXAMPLE_MESSAGES = [
  "My account is locked.", "I was charged twice.", "I want a refund.",
  "My package has not arrived.", "I cannot reset my password.",
  "The product stopped working.", "The service is terrible and I want to cancel.",
  "My business account is completely inaccessible and this is affecting my whole team.",
];

async function renderSimulator(content) {
  content.innerHTML = `
    <div class="grid grid-cols-2" style="align-items:start">
      <div class="card">
        <div class="card-title">Submit a Test Ticket</div>
        <p class="help-text mb-12">Pick an example or write your own message. This creates a real ticket and runs it through the full workflow engine.</p>
        <div class="mb-16">${EXAMPLE_MESSAGES.map(m => `<span class="example-chip" data-msg="${escapeHtml(m)}">${escapeHtml(m)}</span>`).join("")}</div>
        <div class="field-row">
          <div class="field"><label>Customer name (optional)</label><input id="sim-name" placeholder="Jordan Casey"></div>
          <div class="field"><label>Customer email (optional)</label><input id="sim-email" placeholder="jordan@example.com"></div>
        </div>
        <div class="field"><label>Subject</label><input id="sim-subject" placeholder="Support request"></div>
        <div class="field"><label>Message</label><textarea id="sim-message" placeholder="Describe the issue..."></textarea></div>
        <div class="field"><label>AI Provider Mode</label>
          <select id="sim-provider">
            <option value="auto">Automatic (fallback chain)</option>
            <option value="openai">OpenAI only</option>
            <option value="anthropic">Claude only</option>
            <option value="gemini">Gemini only</option>
          </select>
        </div>
        <button class="btn btn-primary" id="sim-submit" style="width:100%">Submit Ticket & Run Workflow</button>
      </div>
      <div class="card">
        <div class="card-title">Live Result</div>
        <div id="sim-result">${emptyState("🧪", "No ticket submitted yet", "Results will appear here in real time.")}</div>
      </div>
    </div>
  `;

  content.querySelectorAll(".example-chip").forEach(chip => {
    chip.addEventListener("click", () => {
      document.getElementById("sim-message").value = chip.dataset.msg;
      if (!document.getElementById("sim-subject").value) document.getElementById("sim-subject").value = chip.dataset.msg.slice(0, 60);
    });
  });

  document.getElementById("sim-submit").addEventListener("click", async () => {
    const message = document.getElementById("sim-message").value.trim();
    const subject = document.getElementById("sim-subject").value.trim() || message.slice(0, 60);
    if (!message) { toast("Please enter a message.", "error"); return; }
    const resultEl = document.getElementById("sim-result");
    resultEl.innerHTML = loadingBlock();
    const btn = document.getElementById("sim-submit");
    btn.disabled = true;
    try {
      const payload = {
        customer_name: document.getElementById("sim-name").value.trim() || undefined,
        customer_email: document.getElementById("sim-email").value.trim() || undefined,
        subject, message,
        provider_mode: document.getElementById("sim-provider").value,
        source: "simulator",
      };
      const data = await API.createTicket(payload);
      resultEl.innerHTML = `
        <div class="flex-between mb-12">
          <strong class="mono">${escapeHtml(data.ticket.ticket_number)}</strong>
          <button class="btn btn-sm" id="sim-open-ticket">Open Full Ticket -></button>
        </div>
        <div class="flex-gap mb-12">${badgePriority(data.ticket.priority)}${badgeSentiment(data.ticket.sentiment)}${badgeStatus(data.ticket.status)}</div>
        <div class="mb-8"><strong>Category:</strong> ${escapeHtml(data.ticket.category)} &nbsp; <strong>Intent:</strong> ${escapeHtml(data.ticket.intent || "-")}</div>
        <div class="mb-12">${confidenceMeter(data.ticket.confidence_score)}</div>
        ${data.ticket.ai_response ? `<div class="response-panel mb-12"><div class="response-label">AI-Generated Response</div>${escapeHtml(data.ticket.ai_response)}</div>` : ""}
        ${data.ticket.escalation_reason ? `<div class="response-panel"><div class="response-label">Escalation Reason</div>${escapeHtml(data.ticket.escalation_reason)}</div>` : ""}
        <div class="section-title">Workflow Steps</div>
        ${renderWorkflowTimeline(data.workflow.steps)}
      `;
      document.getElementById("sim-open-ticket").addEventListener("click", () => openTicketDrawer(data.ticket.id));
      toast(`Ticket ${data.ticket.ticket_number} created`, "success");
    } catch (err) {
      resultEl.innerHTML = errorState(err.message);
      toast(err.message, "error");
    } finally {
      btn.disabled = false;
    }
  });
}

// =======================================================================
// SETTINGS PAGE
// =======================================================================
async function renderSettings(content) {
  const settings = await API.getSettings();
  content.innerHTML = `
    <div class="grid grid-cols-2" style="align-items:start">
      <div class="card">
        <div class="card-title">Confidence Thresholds</div>
        <p class="help-text mb-12">Controls when the workflow auto-resolves a ticket vs. routes it to a human agent.</p>
        <div class="field"><label>Auto-Resolve Threshold (%)</label><input type="number" id="s-auto" min="0" max="100" value="${settings.auto_resolve_threshold}"></div>
        <div class="field"><label>Human Review Threshold (%)</label><input type="number" id="s-review" min="0" max="100" value="${settings.human_review_threshold}"></div>
        <div class="help-text mb-12">Confidence ≥ Auto-Resolve -> automatic reply. Between the two -> suggested response awaiting review. Below Human Review -> mandatory human review.</div>
        <div class="field"><label>Default Provider Mode</label>
          <select id="s-provider-mode">
            <option value="auto">Automatic (fallback chain)</option>
            <option value="openai">OpenAI</option>
            <option value="anthropic">Claude</option>
            <option value="gemini">Gemini</option>
          </select>
        </div>
        <button class="btn btn-primary" id="s-save">Save Settings</button>
      </div>
      <div class="card">
        <div class="card-title">AI Provider Status</div>
        <p class="help-text mb-12">Configured via environment variables - API keys are never shown or stored in the database.</p>
        <div id="s-providers"></div>
        <div class="divider"></div>
        <div class="help-text">Fallback order in Automatic mode: ${settings.fallback_order.map(p => ({ openai: "OpenAI", anthropic: "Claude", gemini: "Gemini" }[p])).join(" -> ")}</div>
      </div>
    </div>
  `;
  document.getElementById("s-provider-mode").value = settings.default_provider_mode;
  document.getElementById("s-providers").innerHTML = settings.provider_status.map(p => `
    <div class="flex-between mb-8">
      <span>${{ openai: "OpenAI", anthropic: "Claude", gemini: "Gemini" }[p.key] || p.name}</span>
      <span class="badge ${p.configured ? "badge-sentiment-positive" : "badge-status-closed"}">${p.configured ? "Configured" : "Not Configured"}</span>
    </div>`).join("");

  document.getElementById("s-save").addEventListener("click", async () => {
    try {
      await API.updateSettings({
        auto_resolve_threshold: parseFloat(document.getElementById("s-auto").value),
        human_review_threshold: parseFloat(document.getElementById("s-review").value),
        default_provider_mode: document.getElementById("s-provider-mode").value,
      });
      toast("Settings saved", "success");
    } catch (err) { toast(err.message, "error"); }
  });
}

// =======================================================================
// TICKET DETAIL DRAWER (shared everywhere)
// =======================================================================
function openDrawer(title, bodyHtml, actions) {
  const root = document.getElementById("drawer-root");
  root.innerHTML = `
    <div class="overlay" id="drawer-overlay">
      <div class="drawer">
        <div class="drawer-header">
          <div class="drawer-title">${escapeHtml(title)}</div>
          <button class="btn btn-sm btn-ghost" id="drawer-close">✕</button>
        </div>
        <div class="drawer-body">${bodyHtml}
          ${actions ? `<div class="flex-gap mt-20" id="drawer-actions">${actions.map((a, i) => `<button class="${a.cls}" data-action-index="${i}">${escapeHtml(a.label)}</button>`).join("")}</div>` : ""}
        </div>
      </div>
    </div>
  `;
  const overlay = document.getElementById("drawer-overlay");
  overlay.addEventListener("click", (e) => { if (e.target === overlay) closeDrawer(); });
  document.getElementById("drawer-close").addEventListener("click", closeDrawer);
  if (actions) {
    document.querySelectorAll("#drawer-actions button").forEach((btn, i) => {
      btn.addEventListener("click", async () => {
        const action = actions[i];
        if (!action.onClick) { closeDrawer(); return; }
        const ok = await action.onClick();
        if (ok !== false) closeDrawer();
      });
    });
  }
}

function closeDrawer() {
  document.getElementById("drawer-root").innerHTML = "";
}

async function openTicketDrawer(ticketId) {
  const root = document.getElementById("drawer-root");
  root.innerHTML = `<div class="overlay"><div class="drawer"><div class="drawer-body">${loadingBlock()}</div></div></div>`;
  try {
    const data = await API.getTicket(ticketId);
    renderTicketDrawer(data);
  } catch (err) {
    root.innerHTML = `<div class="overlay"><div class="drawer"><div class="drawer-body">${errorState(err.message)}</div></div></div>`;
  }
}

function renderTicketDrawer(data) {
  const t = data.ticket;
  const agentOptions = `<option value="">- Unassigned -</option>` + AppState.agents.map(a => `<option value="${a.id}" ${t.assigned_agent && t.assigned_agent.id === a.id ? "selected" : ""}>${escapeHtml(a.name)}</option>`).join("");

  const body = `
    <div class="flex-between mb-8">
      <span class="mono text-muted">${escapeHtml(t.ticket_number)}</span>
      ${badgeStatus(t.status)}
    </div>
    <h3 style="margin:0 0 4px">${escapeHtml(t.subject)}</h3>
    <div class="flex-gap mb-12">${badgePriority(t.priority)}${badgeSentiment(t.sentiment)}${t.ai_provider ? badgeProvider(t.ai_provider) : ""}</div>

    <div class="response-panel mb-16">
      <div class="response-label">Customer Message</div>
      ${escapeHtml(t.message)}
      <div class="text-muted text-sm mt-8">From ${escapeHtml((t.customer && (t.customer.name || t.customer.email)) || "Unknown customer")} · ${formatDate(t.created_at)}</div>
    </div>

    <div class="grid grid-cols-2 mb-16">
      <div class="card" style="padding:12px 14px">
        <div class="card-title" style="margin-bottom:8px">Classification</div>
        <div class="text-sm"><strong>Category:</strong> ${escapeHtml(t.category || "-")}</div>
        <div class="text-sm"><strong>Intent:</strong> ${escapeHtml(t.intent || "-")}</div>
        <div class="text-sm"><strong>Sentiment:</strong> ${escapeHtml(t.sentiment)} ${t.sentiment_explanation ? `- ${escapeHtml(t.sentiment_explanation)}` : ""}</div>
      </div>
      <div class="card" style="padding:12px 14px">
        <div class="card-title" style="margin-bottom:8px">Confidence & Decision</div>
        ${confidenceMeter(t.confidence_score)}
        <div class="text-sm mt-8"><strong>Decision:</strong> ${escapeHtml(t.decision || "Pending")}</div>
        ${t.escalation_reason ? `<div class="text-sm text-muted mt-4">${escapeHtml(t.escalation_reason)}</div>` : ""}
      </div>
    </div>

    ${renderExtractedInfo(t.extracted_info)}
    ${renderKbMatches(t.kb_matches)}

    ${t.ai_response ? `<div class="response-panel"><div class="response-label">AI-Suggested Response</div>${escapeHtml(t.ai_response)}</div>` : ""}
    ${t.final_response ? `<div class="response-panel"><div class="response-label">Sent to Customer</div>${escapeHtml(t.final_response)}</div>` : ""}

    ${renderAgentActionPanel(t)}

    <div class="section-title">Ticket Controls</div>
    <div class="field"><label>Assigned Agent</label><select id="td-agent">${agentOptions}</select></div>
    <div class="flex-gap mb-16">
      <button class="btn btn-sm" id="td-reopen">Reopen</button>
      <button class="btn btn-sm" id="td-close">Close Ticket</button>
      <button class="btn btn-sm" id="td-reprocess">Re-run Workflow</button>
    </div>

    <div class="section-title">Internal Notes <span class="text-muted text-sm">(never shown to the customer)</span></div>
    <div id="td-notes">${(data.notes || []).map(noteRow).join("") || '<div class="text-muted text-sm">No internal notes yet.</div>'}</div>
    <div class="field-row mt-12">
      <div class="field" style="flex:3"><input id="td-note-input" placeholder="Add an internal note..."></div>
      <div class="field" style="flex:1"><button class="btn" id="td-note-add" style="width:100%">Add</button></div>
    </div>

    <div class="section-title">Workflow</div>
    <div id="td-workflow">${loadingBlock()}</div>
  `;

  openDrawer(`Ticket ${t.ticket_number}`, body, null);

  document.getElementById("td-agent").addEventListener("change", async (e) => {
    try { await API.updateTicket(t.id, { assigned_agent_id: e.target.value ? parseInt(e.target.value, 10) : null }); toast("Agent assigned", "success"); }
    catch (err) { toast(err.message, "error"); }
  });
  document.getElementById("td-reopen").addEventListener("click", async () => {
    try { await API.reopenTicket(t.id); toast("Ticket reopened", "success"); openTicketDrawer(t.id); router(); } catch (err) { toast(err.message, "error"); }
  });
  document.getElementById("td-close").addEventListener("click", async () => {
    try { await API.closeTicket(t.id); toast("Ticket closed", "success"); closeDrawer(); router(); } catch (err) { toast(err.message, "error"); }
  });
  document.getElementById("td-reprocess").addEventListener("click", async () => {
    try { await API.reprocessTicket(t.id, "auto"); toast("Workflow re-run complete", "success"); openTicketDrawer(t.id); router(); } catch (err) { toast(err.message, "error"); }
  });
  document.getElementById("td-note-add").addEventListener("click", async () => {
    const input = document.getElementById("td-note-input");
    if (!input.value.trim()) return;
    try {
      await API.addNote(t.id, { note: input.value.trim() });
      input.value = "";
      const notes = await API.getNotes(t.id);
      document.getElementById("td-notes").innerHTML = notes.notes.map(noteRow).join("");
      toast("Note added", "success");
    } catch (err) { toast(err.message, "error"); }
  });

  bindAgentActionHandlers(t);

  API.getTicketWorkflow(t.id).then(wf => {
    const el = document.getElementById("td-workflow");
    if (!el) return;
    el.innerHTML = wf.runs.length ? renderWorkflowTimeline(wf.runs[0].steps) : emptyState("🔀", "No workflow run recorded", "");
  }).catch(() => {});
}

function noteRow(n) {
  return `<div class="response-panel" style="background:#fffbe8;border-color:#f0e2a3;margin-bottom:8px">
    <div class="text-sm">${escapeHtml(n.note)}</div>
    <div class="text-muted text-sm mt-4">${formatDate(n.created_at)}</div>
  </div>`;
}

function renderExtractedInfo(info) {
  if (!info || !Object.keys(info).some(k => info[k])) return "";
  const rows = Object.entries(info).filter(([, v]) => v).map(([k, v]) => `<div class="text-sm"><strong>${escapeHtml(k.replace(/_/g, " "))}:</strong> ${escapeHtml(v)}</div>`).join("");
  return `<div class="card mb-16" style="padding:12px 14px"><div class="card-title" style="margin-bottom:8px">Extracted Customer Information</div>${rows}</div>`;
}

function renderKbMatches(matches) {
  if (!matches || !matches.length) return `<div class="card mb-16" style="padding:12px 14px"><div class="card-title" style="margin-bottom:4px">Knowledge Base Search</div><div class="text-sm text-muted">No relevant articles were found for this ticket.</div></div>`;
  return `<div class="card mb-16" style="padding:12px 14px">
    <div class="card-title" style="margin-bottom:8px">Knowledge Base Matches (RAG)</div>
    ${matches.map(m => `<div class="text-sm mb-8"><strong>${escapeHtml(m.title)}</strong> - relevance ${m.score}%<br><span class="text-muted">${escapeHtml(truncateText(m.text, 160))}</span></div>`).join("")}
  </div>`;
}

function renderAgentActionPanel(t) {
  if (t.status === "Resolved" || t.status === "Closed") return "";
  return `
    <div class="section-title">Agent Response</div>
    <div class="field"><label>Response to send to the customer</label><textarea id="td-response-text" style="min-height:110px">${escapeHtml(t.ai_response || "")}</textarea></div>
    <div class="flex-gap mb-16">
      ${t.ai_response ? '<button class="btn btn-success btn-sm" id="td-approve">Approve AI Response</button>' : ""}
      <button class="btn btn-primary btn-sm" id="td-send">Send Response</button>
      <button class="btn btn-danger btn-sm" id="td-reject">Reject & Write Custom</button>
    </div>
  `;
}

function bindAgentActionHandlers(t) {
  const approveBtn = document.getElementById("td-approve");
  const sendBtn = document.getElementById("td-send");
  const rejectBtn = document.getElementById("td-reject");
  const textarea = document.getElementById("td-response-text");
  const agentSelect = document.getElementById("td-agent");

  async function submitResponse(action) {
    try {
      await API.respondToTicket(t.id, {
        action, response_text: textarea ? textarea.value.trim() : null,
        agent_id: agentSelect && agentSelect.value ? parseInt(agentSelect.value, 10) : null,
      });
      toast("Response sent to customer", "success");
      closeDrawer();
      router();
    } catch (err) { toast(err.message, "error"); }
  }

  if (approveBtn) approveBtn.addEventListener("click", () => submitResponse("approve"));
  if (sendBtn) sendBtn.addEventListener("click", () => submitResponse("send"));
  if (rejectBtn) rejectBtn.addEventListener("click", () => submitResponse("reject_custom"));
}
