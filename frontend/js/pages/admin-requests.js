// HR request management.
// Layout: quick views (with counts) → search + service → list.
// A request opens in a side panel: next action first, then the request,
// follow-up settings, documents and history.

import {
  alertBox, confirmDialog, del, documentList, drawer, el, emptyState, errorState, field, filePicker, fill, formatDateTime, get,
  input, loading, pager, param, patch, post, priorityBadge, query, searchBox, section, segments, select, setParam, statusBadge,
  textarea, toast, uploadFiles,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";
import { detailsList, timeline } from "./my-requests.js";

const STATUSES = ["pending", "under_review", "awaiting_clarification", "responded", "approved", "ready_for_collection",
  "accepted", "rejected", "resolved", "completed", "collected", "cancelled"];
const MESSAGE_REQUIRED = new Set(["responded", "rejected", "awaiting_clarification"]);
// Decisions the employee is told about: confirm first.
const CONFIRM = new Set(["approved", "rejected", "completed", "resolved", "ready_for_collection", "collected", "accepted"]);
const VIEWS = {
  open: { status: "open" },
  pending: { status: "pending" },
  overdue: { status: "open", overdue: "true" },
  unassigned: { status: "open", assigned: "unassigned" },
  mine: { status: "open", assigned: "me" },
  all: {},
};

function quietLabel(wrapper) {
  // The reply/note switch already says what the box is for.
  wrapper.querySelector("label").classList.add("sr-only");
  return wrapper;
}

function toCairoInput(value) {
  if (!value) return "";
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Cairo", year: "numeric", month: "2-digit",
    day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date(value)).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

export async function render({ main }) {
  // Only the request types this HR account may handle (server-side permission).
  const [staff, meta] = await Promise.all([get("/api/v1/admin/staff"), get("/api/v1/admin/requests/meta")]);
  const CATEGORIES = meta.categories.map((c) => c.key);
  let view = param("overdue") === "1" ? "overdue" : param("assigned") === "unassigned" ? "unassigned" : "open";

  const search = searchBox(t("admin.searchPlaceholder"));
  const category = select([["", t("requests.allServices")], ...CATEGORIES.map((c) => [c, t(`category.${c}`)])], param("category") || "",
    { "aria-label": t("requests.service") });
  const status = select([["", t("requests.anyStatus")], ...STATUSES.map((s) => [s, t(`status.${s}`)])], "", { "aria-label": t("common.status") });
  const assignee = select([["", t("admin.anyone")], ...staff.map((s) => [s.id, s.name])], "", { "aria-label": t("admin.assignedTo") });
  const priority = select([["", t("admin.anyPriority")], ...["urgent", "high", "normal", "low"].map((p) => [p, t(`priority.${p}`)])], "", { "aria-label": t("admin.priority") });
  const sort = select([["newest", t("admin.newest")], ["oldest", t("admin.oldest")], ["due", t("admin.due")], ["updated", t("admin.recent")]], "newest", { "aria-label": t("admin.sort") });
  const from = input({ type: "date" });
  const to = input({ type: "date" });
  const more = el("div", { class: "more-filters", hidden: true }, el("div", { class: "form-row" },
    field(t("common.status"), status), field(t("admin.assignedTo"), assignee), field(t("admin.priority"), priority),
    field(t("admin.sort"), sort), field(t("requests.submittedFrom"), from), field(t("requests.submittedTo"), to)));
  const moreButton = el("button", { type: "button", class: "btn btn-ghost", "aria-expanded": "false", text: t("admin.moreFilters"),
    onclick: () => { more.hidden = !more.hidden; moreButton.setAttribute("aria-expanded", String(!more.hidden)); } });

  const viewsHolder = el("div");
  const list = el("div");

  function filters(extra = {}) {
    const base = { ...VIEWS[view] };
    if (status.value) base.status = status.value;
    if (assignee.value) base.assigned = assignee.value;
    return { ...base, q: search.input.value.trim(), category: category.value, priority: priority.value,
      submitted_from: from.value, submitted_to: to.value, ...extra };
  }

  async function drawViews() {
    const shared = { q: search.input.value.trim(), category: category.value };
    const counts = await Promise.all(Object.keys(VIEWS).map((key) =>
      get("/api/v1/admin/requests" + query({ ...VIEWS[key], ...shared, page_size: 1 })).then((d) => d.total).catch(() => null)));
    fill(viewsHolder, segments(Object.keys(VIEWS).map((key, i) => [key, t(`admin.views.${key}`), counts[i]]), view, (v) => { view = v; load(1); }));
  }

  async function load(page = 1) {
    fill(list, loading());
    try {
      const data = await get("/api/v1/admin/requests" + query({ ...filters(), sort: sort.value, page, page_size: 20 }));
      if (!data.items.length) { fill(list, emptyState(t("requests.none"))); return; }
      fill(list, el("div", { class: "table-wrap" }, el("table", { class: "table" },
        el("thead", {}, el("tr", {}, [t("requests.subject"), t("admin.employee"), t("common.status"), t("admin.assignedTo"), t("admin.deadline")]
          .map((h, i) => el("th", { scope: "col", class: i === 3 ? "hide-sm" : "", text: h })))),
        el("tbody", {}, data.items.map((r) => el("tr", { class: "clickable", onclick: (e) => { if (!e.target.closest("button")) open(r.id); } },
          el("td", {},
            el("button", { type: "button", class: "btn-link row-title", text: r.subject, onclick: () => open(r.id) }), " ", priorityBadge(r.priority),
            el("div", { class: "row-sub" }, el("span", { class: "ltr", text: r.reference }), ` · ${r.category_label}`)),
          el("td", {}, r.employee.name, el("div", { class: "row-sub ltr", text: r.employee.identity.toUpperCase() })),
          el("td", {}, statusBadge(r.status)),
          el("td", { class: "hide-sm", text: r.assigned_to?.name || "—" }),
          el("td", {}, r.overdue ? el("span", { class: "badge badge-danger", text: t("admin.overdue") })
            : el("span", { class: "muted small", text: r.due_at ? formatDateTime(r.due_at) : "—" }))))))),
        pager(data, load));
    } catch (error) {
      fill(list, errorState(error, () => load(page)));
    }
  }

  async function open(id) {
    const panel = drawer(() => setParam("id", null));
    fill(panel.body, loading());
    setParam("id", id);
    let notice = null;

    const draw = async () => {
      const r = await get(`/api/v1/admin/requests/${id}`);
      panel.setHead(r.subject, statusBadge(r.status), r.overdue ? el("span", { class: "badge badge-danger", text: t("admin.overdue") }) : null,
        el("span", { class: "ltr", text: r.reference }), `${r.employee.name} · ${formatDateTime(r.created_at)}`);

      const feedback = el("div", { "aria-live": "polite" }, notice ? alertBox(notice, "success") : null);
      notice = null;
      const run = async (fn, message) => {
        panel.body.querySelectorAll("button, input, select, textarea").forEach((n) => { n.disabled = true; });
        try {
          await fn();
          notice = message;
          await Promise.all([draw(), load(), drawViews()]);
        } catch (error) {
          panel.body.querySelectorAll("button, input, select, textarea").forEach((n) => { n.disabled = false; });
          fill(feedback, alertBox(error.message, "error"));
        }
      };

      // ---- Next action: reply to the employee or write an internal note
      const closed = r.allowed_transitions.length === 0;
      let mode = closed ? "note" : "reply";
      const message = textarea({ id: "hr-message", rows: 4, maxLength: 5000 });
      const actions = el("div", { class: "form-actions" });
      const hint = el("p", { class: "hint" });
      const drawComposer = () => {
        message.placeholder = t(mode === "reply" ? "admin.replyPlaceholder" : "admin.notePlaceholder");
        hint.textContent = mode === "reply" && !closed ? t("admin.decisionHint") : "";
        if (mode === "note") {
          fill(actions, el("button", { type: "button", class: "btn btn-secondary", dataset: { action: "note" }, text: t("admin.saveNote"), onclick: () => {
            if (!message.value.trim()) { message.focus(); return; }
            run(() => post(`/api/v1/admin/requests/${id}/messages`, { body: message.value.trim(), internal: true }), t("admin.noteSaved"));
          } }));
          return;
        }
        const primary = r.allowed_transitions.find((s) => !["rejected", "awaiting_clarification"].includes(s) && !(r.status === "responded" && s === "under_review"));
        fill(actions,
          r.allowed_transitions.map((to) => {
            const reopen = r.status === "responded" && to === "under_review";
            const resume = r.status === "awaiting_clarification" && to === "under_review";
            const name = reopen ? t("admin.actions.reopen") : resume ? t("admin.actions.resume") : t(`admin.actions.${to}`);
            const style = to === "rejected" ? "btn-danger-outline" : to === primary ? "btn-primary" : "btn-secondary";
            return el("button", { type: "button", class: `btn ${style}`, text: name, dataset: { action: to }, onclick: async () => {
              const body = message.value.trim();
              if (MESSAGE_REQUIRED.has(to) && !body) { fill(feedback, alertBox(t("admin.messageRequired"), "error")); message.focus(); return; }
              if (CONFIRM.has(to)
                && !(await confirmDialog({ title: name, message: t("admin.confirmDecision", { action: name, reference: r.reference }), confirmLabel: name, danger: to === "rejected" }))) return;
              run(() => post(`/api/v1/admin/requests/${id}/transition`, { to_status: to, message: body || null }), t("admin.done"));
            } });
          }),
          el("button", { type: "button", class: "btn btn-ghost", dataset: { action: "reply" }, text: t("admin.sendReply"), onclick: () => {
            if (!message.value.trim()) { message.focus(); return; }
            run(() => post(`/api/v1/admin/requests/${id}/messages`, { body: message.value.trim(), internal: false }), t("admin.replySent"));
          } }));
      };
      const modeSwitch = closed ? alertBox(t("admin.closedInfo"), "info")
        : segments([["reply", t("admin.replyMode")], ["note", t("admin.noteMode")]], mode, (m) => { mode = m; drawComposer(); });
      drawComposer();

      // ---- Follow-up settings
      // Only colleagues allowed to handle this type of request can be assigned.
      const eligible = await get("/api/v1/admin/staff" + query({ category: r.category })).catch(() => staff);
      const assignTo = select([["", t("admin.unassigned")], ...eligible.map((s) => [s.id, s.name])], r.assigned_to?.id ?? "", { id: "hr-assignee" });
      assignTo.addEventListener("change", () => run(() => post(`/api/v1/admin/requests/${id}/assign`, { assignee_id: assignTo.value ? Number(assignTo.value) : null }), t("common.saved")));
      const prio = select(["low", "normal", "high", "urgent"].map((p) => [p, t(`priority.${p}`)]), r.priority, { id: "hr-priority" });
      prio.addEventListener("change", () => run(() => patch(`/api/v1/admin/requests/${id}`, { priority: prio.value }), t("common.saved")));
      const due = input({ type: "datetime-local", id: "hr-due", value: toCairoInput(r.due_at) });
      due.addEventListener("change", () => run(() => patch(`/api/v1/admin/requests/${id}`, due.value ? { due_at: due.value } : { clear_due: true }), t("common.saved")));

      // ---- Documents
      const files = filePicker();
      const internalDoc = el("input", { type: "checkbox", id: "hr-doc-internal" });
      const upload = el("div", { class: "form" },
        field(t("admin.attachHr"), files, { hint: t("common.fileHint") }),
        el("label", { class: "check" }, internalDoc, el("span", { text: t("admin.internalDoc") })),
        el("div", { class: "form-actions" }, el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("common.upload"), onclick: () => {
          if (!files.files.length) return;
          run(async () => {
            const failures = await uploadFiles(`/api/v1/admin/requests/${id}/documents`, [...files.files], { internal: internalDoc.checked ? "true" : "false" });
            if (failures.length) throw new Error(failures.map((f) => `${f.name}: ${f.error}`).join(" "));
          }, t("requests.uploaded"));
        } })));

      const stateNote = r.status === "awaiting_clarification" ? alertBox(t("admin.waitingEmployee"), "info")
        : r.status === "ready_for_collection" ? alertBox(t("admin.waitingCollection"), "info") : null;
      fill(panel.body,
        feedback,
        stateNote,
        section(t("admin.nextStep"), modeSwitch, quietLabel(field(t("admin.messageLabel"), message)), hint, actions),
        section(t("admin.requestText"),
          r.legacy_source ? alertBox(t("admin.imported"), "info") : null,
          r.message ? el("p", { class: "message-body", text: r.message }) : el("p", { class: "muted", text: t("admin.noMessage") }),
          detailsList(r.details),
          r.decided_by ? el("p", { class: "muted small", text: `${t("admin.decidedBy")}: ${r.decided_by.name} · ${formatDateTime(r.decided_at)}` }) : null),
        section(t("admin.followUp"), el("div", { class: "compact-fields" },
          field(t("admin.assignedTo"), assignTo), field(t("admin.priority"), prio), field(t("admin.deadline"), due))),
        section(t("requests.documents"),
          documentList(r.documents, { onRemove: async (doc) => {
            if (await confirmDialog({ title: t("common.remove"), message: t("documents.removeConfirm", { name: doc.name }), danger: true })) {
              run(() => del(`/api/v1/admin/documents/${doc.id}`), t("common.saved"));
            }
          } }),
          el("details", { class: "more" }, el("summary", { text: t("admin.attachFile") }), upload)),
        section(t("requests.timeline"), timeline(r.timeline, { employeeName: r.employee.name })));
    };
    try { await draw(); } catch (error) { fill(panel.body, alertBox(error.message, "error")); }
  }

  let typing;
  search.input.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => { load(1); drawViews(); }, 350); });
  category.addEventListener("change", () => { load(1); drawViews(); });
  [status, assignee, priority, sort, from, to].forEach((c) => c.addEventListener("change", () => load(1)));

  const categoryTitle = param("category") ? ` — ${t(`category.${param("category")}`)}` : "";
  fill(main, pageHeader(t("nav.requests") + categoryTitle), viewsHolder,
    el("div", { class: "toolbar" }, search.node, category, moreButton, more),
    el("section", { class: "card flush" }, list));
  await Promise.all([drawViews(), load(1)]);
  if (param("id")) await open(Number(param("id")));
}
