// HR request tracking (employees), request management (HR), notifications,
// dashboards and the audit log. Uses request/post/patch/byId/feedback and
// pageLoaders from workspace.js. All text is inserted with textContent.

const STATUS_LABELS = {
  pending: "Pending",
  under_review: "Under review",
  responded: "Responded",
  resolved: "Resolved",
  approved: "Approved",
  rejected: "Rejected",
  completed: "Completed",
  cancelled: "Cancelled",
};

// Wording for HR action buttons, per target status.
const ACTION_LABELS = {
  under_review: "Start review",
  responded: "Send response",
  resolved: "Mark resolved",
  approved: "Approve",
  rejected: "Reject",
  completed: "Mark completed",
};

const MESSAGE_REQUIRED = new Set(["responded", "rejected"]);

const cairoDateTime = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Cairo",
});
const cairoDate = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "Africa/Cairo" });

function when(value) {
  return value ? cairoDateTime.format(new Date(value)) : "—";
}

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && typeof value !== "string") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child !== null && child !== undefined && child !== false) {
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
  }
  return node;
}

// Like node.replaceChildren but skips null/false (which the DOM would print as "null").
function fill(node, ...children) {
  node.replaceChildren(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
}

function statusBadge(status) {
  return el("span", { class: `status status-${status}`, text: STATUS_LABELS[status] || status });
}

function renderPager(containerId, data, onPage) {
  const container = byId(containerId);
  container.replaceChildren();
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  if (data.total === 0) return;
  container.append(
    el("button", {
      type: "button", class: "secondary", text: "Previous", disabled: data.page <= 1,
      onclick: () => onPage(data.page - 1),
    }),
    el("span", { class: "muted", text: `Page ${data.page} of ${pages} · ${data.total} total` }),
    el("button", {
      type: "button", class: "secondary", text: "Next", disabled: data.page >= pages,
      onclick: () => onPage(data.page + 1),
    }),
  );
}

function formQuery(form, extra = {}) {
  const query = new URLSearchParams();
  for (const [key, value] of new FormData(form)) if (value) query.set(key, value);
  for (const [key, value] of Object.entries(extra)) if (value !== undefined) query.set(key, value);
  return query;
}

function detailsList(details) {
  const labels = {
    start_date: "First day",
    end_date: "Last day",
    calendar_days: "Calendar days",
    employee_code_provided: "Employee code (provided by employee)",
    account_identity: "Signed-in account",
  };
  const entries = Object.entries(details || {}).filter(([, v]) => v !== null && v !== "");
  if (!entries.length) return null;
  return el("dl", { class: "details" },
    entries.map(([key, value]) => [el("dt", { text: labels[key] || key }), el("dd", { text: String(value) })]));
}

function timelineText(item) {
  if (item.kind === "created") return "Request submitted";
  if (item.kind === "status_changed") return `Status changed to ${STATUS_LABELS[item.to_status] || item.to_status}`;
  if (item.kind === "reply") return "Message to employee";
  if (item.kind === "note") return "Internal note";
  if (item.kind === "assigned") return `Assigned to ${item.body}`;
  if (item.kind === "unassigned") return "Unassigned";
  if (item.kind === "tracking_updated") return "Tracking updated";
  return item.kind;
}

function renderTimeline(items) {
  return el("ol", { class: "timeline" }, items.map((item) => el("li", { class: item.internal ? "internal" : "" },
    el("p", {},
      el("strong", { text: timelineText(item) }),
      item.internal ? el("span", { class: "tag", text: "HR only" }) : null),
    el("p", { class: "muted", text: `${item.actor_name || "System"} · ${when(item.created_at)}` }),
    item.body && !["assigned"].includes(item.kind) ? el("p", { class: "message-body", text: item.body }) : null,
  )));
}

function setUrlId(id) {
  const url = new URL(location.href);
  if (id) url.searchParams.set("id", id); else url.searchParams.delete("id");
  history.replaceState(null, "", url);
}

// ======================================================================
// Employee: My Requests
// ======================================================================

let myRequestsPage = 1;

async function loadMyRequests(pageNumber = myRequestsPage) {
  myRequestsPage = pageNumber;
  const rows = byId("my-requests-rows");
  feedback("my-requests-feedback", "Loading your requests…");
  try {
    const data = await request("/api/v1/requests?" + formQuery(byId("my-requests-filters"), { page: pageNumber }));
    rows.replaceChildren(...data.items.map((item) => el("tr", {},
      el("td", {}, el("button", { type: "button", class: "link-button", text: item.reference, onclick: () => openMyRequest(item.id) })),
      el("td", { text: item.category_label }),
      el("td", { text: item.subject }),
      el("td", {}, statusBadge(item.status)),
      el("td", { text: when(item.created_at) }),
    )));
    renderPager("my-requests-pager", data, loadMyRequests);
    feedback("my-requests-feedback", data.total ? "" : "No requests match these filters yet.");
  } catch (error) {
    feedback("my-requests-feedback", error.message, "error");
  }
}

async function openMyRequest(id) {
  const panel = byId("my-request-detail");
  panel.hidden = false;
  panel.replaceChildren(el("p", { class: "muted", text: "Loading…" }));
  try {
    const item = await request(`/api/v1/requests/${id}`);
    setUrlId(id);
    const result = el("p", { class: "feedback", role: "status", hidden: true });
    const cancel = item.can_cancel ? el("button", {
      type: "button", class: "secondary", text: "Cancel this request",
      onclick: async () => {
        if (!confirm("Cancel this request? HR will no longer process it.")) return;
        cancel.disabled = true;
        try {
          await post(`/api/v1/requests/${id}/cancel`);
          await Promise.all([openMyRequest(id), loadMyRequests()]);
        } catch (error) {
          result.textContent = error.message; result.dataset.kind = "error"; result.hidden = false;
          cancel.disabled = false;
        }
      },
    }) : null;
    fill(panel,
      el("div", { class: "inbox-heading" },
        el("h2", { text: `${item.reference} · ${item.category_label}` }),
        el("button", { type: "button", class: "secondary", text: "Close", onclick: () => { panel.hidden = true; setUrlId(null); } })),
      el("p", {}, statusBadge(item.status), " ", el("span", { class: "muted", text: `Submitted ${when(item.created_at)}` })),
      el("h3", { text: item.subject }),
      item.message ? el("p", { class: "message-body", text: item.message }) : null,
      detailsList(item.details),
      el("h3", { text: "Timeline" }),
      renderTimeline(item.timeline),
      cancel, result,
    );
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    panel.replaceChildren(el("p", { class: "feedback", "data-kind": "error", text: error.message }));
  }
}

pageLoaders["my-requests-panel"] = async () => {
  byId("my-requests-filters").addEventListener("submit", (event) => {
    event.preventDefault();
    loadMyRequests(1);
  });
  await loadMyRequests(1);
  const id = new URLSearchParams(location.search).get("id");
  if (id) await openMyRequest(Number(id));
};

// ======================================================================
// HR: Request Management
// ======================================================================

let adminRequestsPage = 1;
let hrStaff = [];

async function loadAdminRequests(pageNumber = adminRequestsPage) {
  adminRequestsPage = pageNumber;
  const rows = byId("admin-requests-rows");
  feedback("admin-requests-feedback", "Loading requests…");
  try {
    const data = await request("/api/v1/admin/requests?" + formQuery(byId("admin-requests-filters"), { page: pageNumber }));
    rows.replaceChildren(...data.items.map((item) => el("tr", { class: item.overdue ? "overdue" : "" },
      el("td", {}, el("button", { type: "button", class: "link-button", text: item.reference, onclick: () => openAdminRequest(item.id) })),
      el("td", { text: item.employee.name }),
      el("td", { text: item.category_label }),
      el("td", {}, statusBadge(item.status)),
      el("td", {}, el("span", { class: `priority priority-${item.priority}`, text: item.priority })),
      el("td", { text: item.assigned_to ? item.assigned_to.name : "Unassigned" }),
      el("td", { text: when(item.created_at) }),
      el("td", {}, item.due_at ? when(item.due_at) : "—", item.overdue ? el("span", { class: "tag tag-danger", text: "Overdue" }) : null),
    )));
    renderPager("admin-requests-pager", data, loadAdminRequests);
    feedback("admin-requests-feedback", data.total ? "" : "No requests match these filters.");
  } catch (error) {
    feedback("admin-requests-feedback", error.message, "error");
  }
}

function toLocalInput(value) {
  if (!value) return "";
  // datetime-local value in Cairo time.
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Africa/Cairo", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).formatToParts(new Date(value)).reduce((acc, p) => ({ ...acc, [p.type]: p.value }), {});
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
}

async function openAdminRequest(id) {
  const panel = byId("admin-request-detail");
  panel.hidden = false;
  panel.replaceChildren(el("p", { class: "muted", text: "Loading…" }));
  let item;
  try {
    item = await request(`/api/v1/admin/requests/${id}`);
  } catch (error) {
    panel.replaceChildren(el("p", { class: "feedback", "data-kind": "error", text: error.message }));
    return;
  }
  setUrlId(id);
  const result = el("p", { class: "feedback", role: "status", "aria-live": "polite", hidden: true });
  const show = (message, kind) => { result.textContent = message; result.dataset.kind = kind; result.hidden = !message; };

  // Every action disables the form while it runs to prevent double submits.
  const busy = (flag) => panel.querySelectorAll("button, select, input, textarea").forEach((n) => { n.disabled = flag; });
  async function act(fn, success) {
    busy(true);
    show("", "info");
    try {
      await fn();
      await Promise.all([openAdminRequest(id), loadAdminRequests()]);
      byId("admin-request-detail").querySelector(".feedback")?.replaceWith(
        el("p", { class: "feedback", role: "status", "data-kind": "success", text: success }));
    } catch (error) {
      busy(false);
      show(error.message, "error");
    }
  }

  const messageBox = el("textarea", { id: "ar-message", rows: 4, maxLength: 5000, placeholder: "Message to the employee or internal note" });
  const internal = el("input", { id: "ar-internal", type: "checkbox" });

  const actions = item.allowed_transitions.map((status) => el("button", {
    type: "button",
    class: status === "rejected" ? "danger" : "",
    text: item.status === "responded" && status === "under_review"
      ? "Reopen for review" : ACTION_LABELS[status] || STATUS_LABELS[status],
    onclick: () => {
      const message = messageBox.value.trim();
      if (MESSAGE_REQUIRED.has(status) && !message) {
        show("Write a message to the employee explaining this decision.", "error");
        messageBox.focus();
        return;
      }
      if (internal.checked && message) {
        show("Untick “Internal note” to send this message with the decision.", "error");
        return;
      }
      if (["approved", "rejected"].includes(status)
          && !confirm(`${ACTION_LABELS[status]} ${item.reference}? The employee will be notified.`)) return;
      act(() => post(`/api/v1/admin/requests/${id}/transition`, { to_status: status, message: message || null }),
        `Request ${STATUS_LABELS[status].toLowerCase()}.`);
    },
  }));

  const sendMessage = el("button", {
    type: "button", class: "secondary", text: "Add message",
    onclick: () => {
      const body = messageBox.value.trim();
      if (!body) { show("Write a message first.", "error"); messageBox.focus(); return; }
      act(() => post(`/api/v1/admin/requests/${id}/messages`, { body, internal: internal.checked }),
        internal.checked ? "Internal note saved." : "Message sent to the employee.");
    },
  });

  const assignee = el("select", { id: "ar-assignee" },
    el("option", { value: "", text: "Unassigned" }),
    hrStaff.map((person) => el("option", { value: String(person.id), text: person.name })));
  assignee.value = item.assigned_to ? String(item.assigned_to.id) : "";
  assignee.addEventListener("change", () => act(
    () => post(`/api/v1/admin/requests/${id}/assign`, { assignee_id: assignee.value ? Number(assignee.value) : null }),
    "Assignment updated."));

  const priority = el("select", { id: "ar-priority-edit" },
    ["low", "normal", "high", "urgent"].map((p) => el("option", { value: p, text: p[0].toUpperCase() + p.slice(1) })));
  priority.value = item.priority;
  priority.addEventListener("change", () => act(
    () => patch(`/api/v1/admin/requests/${id}`, { priority: priority.value }), "Priority updated."));

  const due = el("input", { id: "ar-due", type: "datetime-local", value: toLocalInput(item.due_at) });
  const saveDue = el("button", {
    type: "button", class: "secondary", text: "Save deadline",
    onclick: () => act(() => patch(`/api/v1/admin/requests/${id}`,
      due.value ? { due_at: due.value } : { clear_due: true }), "Deadline updated."),
  });

  const closed = item.allowed_transitions.length === 0;
  fill(panel,
    el("div", { class: "inbox-heading" },
      el("h2", { text: `${item.reference} · ${item.category_label}` }),
      el("button", { type: "button", class: "secondary", text: "Close", onclick: () => { panel.hidden = true; setUrlId(null); } })),
    el("p", {}, statusBadge(item.status), " ",
      item.overdue ? el("span", { class: "tag tag-danger", text: "Overdue" }) : null,
      el("span", { class: "muted", text: ` Submitted ${when(item.created_at)} by ${item.employee.name} (${item.employee.identity})` })),
    item.legacy_source ? el("p", { class: "muted", text: "Imported from the previous version of the platform." }) : null,
    el("h3", { text: item.subject }),
    item.message ? el("p", { class: "message-body", text: item.message }) : el("p", { class: "muted", text: "No details were provided." }),
    detailsList(item.details),
    el("div", { class: "tracking" },
      el("div", {}, el("label", { for: "ar-assignee", text: "Assigned to" }), assignee),
      el("div", {}, el("label", { for: "ar-priority-edit", text: "Priority" }), priority),
      el("div", {}, el("label", { for: "ar-due", text: "Deadline (Cairo time)" }), due, saveDue)),
    el("h3", { text: closed ? "Add an internal note" : "Respond" }),
    el("label", { for: "ar-message", text: "Message" }), messageBox,
    el("div", { class: "checkbox" }, internal, el("label", { for: "ar-internal", text: "Internal note (never shown to the employee)" })),
    el("div", { class: "actions" }, actions, sendMessage),
    result,
    el("h3", { text: "Timeline" }),
    renderTimeline(item.timeline),
  );
  if (closed) internal.checked = true;
}

pageLoaders["admin-requests-panel"] = async () => {
  const params = new URLSearchParams(location.search);
  const form = byId("admin-requests-filters");
  if (params.get("category")) {
    form.elements.category.value = params.get("category");
  }
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    loadAdminRequests(1);
  });
  try {
    hrStaff = await request("/api/v1/admin/staff");
  } catch (_) {
    hrStaff = [];
  }
  await loadAdminRequests(1);
  if (params.get("id")) await openAdminRequest(Number(params.get("id")));
};

// ======================================================================
// Dashboards (real data only)
// ======================================================================

function statCard(label, value, hint) {
  return el("div", { class: "stat" },
    el("span", { class: "stat-value", text: value === null || value === undefined ? "—" : String(value) }),
    el("span", { class: "stat-label", text: label }),
    hint ? el("span", { class: "muted", text: hint }) : null);
}

pageLoaders["employee-dashboard-panel"] = async () => {
  try {
    const [summary, notes] = await Promise.all([
      request("/api/v1/requests/summary"),
      request("/api/v1/notifications?page_size=5"),
    ]);
    byId("employee-stats").replaceChildren(
      statCard("Submitted", summary.total),
      statCard("In progress", summary.open),
      statCard("Closed", summary.completed),
    );
    const list = byId("employee-recent");
    list.replaceChildren(...notes.items.map(notificationItem));
    if (!notes.items.length) list.append(el("li", { class: "muted", text: "No updates yet." }));
  } catch (error) {
    byId("employee-stats").replaceChildren(el("p", { class: "feedback", "data-kind": "error", text: error.message }));
  }
};

const CATEGORY_LABELS = {
  salary: "Salary inquiry", hr_letter: "HR letter", holiday: "Holiday request",
  insurance: "Insurance request", insurance_change: "Insurance change",
};

async function loadAdminStats() {
  feedback("stats-feedback", "Loading…");
  try {
    const stats = await request("/api/v1/admin/requests/stats");
    byId("admin-stats").replaceChildren(
      statCard("Open requests", stats.open),
      statCard("Pending", stats.pending),
      statCard("Under review", stats.under_review),
      statCard("Closed", stats.completed),
      statCard("Overdue", stats.overdue, "Only requests with a deadline"),
      statCard("Unassigned (open)", stats.unassigned_open),
      statCard("Avg. processing time", stats.average_processing_hours === null ? null : `${stats.average_processing_hours} h`,
        "Closed requests submitted on this platform"),
    );
    byId("stats-categories").replaceChildren(...Object.keys(CATEGORY_LABELS).map((key) => el("tr", {},
      el("td", {}, el("a", { href: `/admin/requests?category=${key}`, text: CATEGORY_LABELS[key] })),
      el("td", { text: String(stats.open_by_category[key] || 0) }),
      el("td", { text: String(stats.by_category[key] || 0) }))));
    const workload = byId("stats-workload");
    workload.replaceChildren(...stats.workload.map((row) => el("tr", {},
      el("td", { text: row.name }), el("td", { text: String(row.open) }))));
    if (!stats.workload.length) workload.append(el("tr", {}, el("td", { colspan: 2, class: "muted", text: "No open requests are assigned yet." })));
    const max = Math.max(1, ...stats.trend.map((d) => d.count));
    const trend = byId("stats-trend");
    trend.setAttribute("aria-label", `Requests per day over the last ${stats.trend.length} days, total ${stats.trend.reduce((a, d) => a + d.count, 0)}`);
    trend.replaceChildren(...stats.trend.map((day) => el("div", {
      class: "bar", title: `${cairoDate.format(new Date(day.date + "T12:00:00Z"))}: ${day.count}`,
      style: `--h:${Math.round((day.count / max) * 100)}%`,
    })));
    feedback("stats-feedback", stats.total ? "" : "No requests have been submitted yet.");
  } catch (error) {
    feedback("stats-feedback", error.message, "error");
  }
}

pageLoaders["admin-dashboard-panel"] = async () => {
  byId("refresh-stats").addEventListener("click", loadAdminStats);
  await loadAdminStats();
};

// ======================================================================
// Notifications
// ======================================================================

function notificationItem(note) {
  const open = async (event) => {
    if (!note.read) {
      event.preventDefault();
      try { await post(`/api/v1/notifications/${note.id}/read`); } catch (_) { /* still navigate */ }
      if (note.link) location.assign(note.link);
    }
  };
  return el("li", { class: note.read ? "" : "unread" },
    note.link ? el("a", { href: note.link, text: note.title, onclick: open }) : el("strong", { text: note.title }),
    note.body ? el("p", { class: "muted", text: note.body }) : null,
    el("p", { class: "muted small", text: when(note.created_at) }));
}

async function refreshBell() {
  try {
    const { unread } = await request("/api/v1/notifications/unread-count");
    const badge = byId("bell-count");
    badge.textContent = String(unread);
    badge.hidden = unread === 0;
    byId("bell").setAttribute("aria-label", `Notifications, ${unread} unread`);
  } catch (_) { /* session handling is done by request() */ }
}

async function openBell() {
  const list = byId("bell-list");
  list.replaceChildren(el("li", { class: "muted", text: "Loading…" }));
  try {
    const data = await request("/api/v1/notifications?page_size=8");
    list.replaceChildren(...data.items.map(notificationItem));
    if (!data.items.length) list.append(el("li", { class: "muted", text: "You're all caught up." }));
  } catch (error) {
    list.replaceChildren(el("li", { class: "feedback", "data-kind": "error", text: error.message }));
  }
}

function startNotifications() {
  const bell = byId("bell");
  const menu = byId("bell-menu");
  byId("bell-all").href = currentAccount.role === "admin" ? "/admin/notifications" : "/notifications";
  const close = () => { menu.hidden = true; bell.setAttribute("aria-expanded", "false"); };
  bell.addEventListener("click", async () => {
    const opening = menu.hidden;
    menu.hidden = !opening;
    bell.setAttribute("aria-expanded", String(opening));
    if (opening) await openBell();
  });
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") close(); });
  document.addEventListener("click", (event) => { if (!event.target.closest(".bell")) close(); });
  byId("bell-read-all").addEventListener("click", async () => {
    await post("/api/v1/notifications/read-all");
    await Promise.all([openBell(), refreshBell()]);
  });
  refreshBell();
  // Polling keeps the badge current without extra infrastructure.
  setInterval(() => { if (!document.hidden) refreshBell(); }, 60000);
}

let notificationsPage = 1;
async function loadNotificationsPage(pageNumber = notificationsPage) {
  notificationsPage = pageNumber;
  try {
    const data = await request(`/api/v1/notifications?page=${pageNumber}&page_size=20`);
    byId("notifications-list").replaceChildren(...data.items.map(notificationItem));
    renderPager("notifications-pager", data, loadNotificationsPage);
    feedback("notifications-feedback", data.total ? "" : "No notifications yet.");
  } catch (error) {
    feedback("notifications-feedback", error.message, "error");
  }
}

pageLoaders["notifications-panel"] = async () => {
  byId("notifications-read-all").addEventListener("click", async () => {
    await post("/api/v1/notifications/read-all");
    await Promise.all([loadNotificationsPage(), refreshBell()]);
  });
  await loadNotificationsPage(1);
};

// ======================================================================
// Audit log
// ======================================================================

async function loadAudit(pageNumber = 1) {
  try {
    const data = await request(`/api/v1/admin/audit-logs?page=${pageNumber}&page_size=50`);
    byId("audit-rows").replaceChildren(...data.items.map((row) => el("tr", {},
      el("td", { text: when(row.created_at) }),
      el("td", { text: row.actor_name || (row.details.identity ? `Unknown (${row.details.identity})` : "System") }),
      el("td", { text: row.action }),
      el("td", { text: row.details.reference || (row.entity_type ? `${row.entity_type} ${row.entity_id}` : "—") }),
      el("td", { text: row.ip_address || "—" }))));
    renderPager("audit-pager", data, loadAudit);
    feedback("audit-feedback", data.total ? "" : "No activity recorded yet.");
  } catch (error) {
    feedback("audit-feedback", error.message, "error");
  }
}

pageLoaders["audit-panel"] = () => loadAudit(1);
