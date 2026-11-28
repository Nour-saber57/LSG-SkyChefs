// HR request management: unified inbox, filters, assignment, decisions,
// replies, internal notes, deadlines and documents.

import {
  alertBox, card, confirmDialog, documentList, el, emptyState, errorState, field, filePicker, fill, formatDateTime, get,
  input, loading, pager, param, patch, post, priorityBadge, query, select, setParam, statusBadge, table, textarea, toast, uploadFiles, del,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";
import { detailsList, timeline } from "./my-requests.js";

const CATEGORIES = ["salary", "hr_letter", "holiday", "insurance", "insurance_change"];
const STATUSES = ["pending", "under_review", "responded", "approved", "rejected", "resolved", "completed", "cancelled"];
const MESSAGE_REQUIRED = new Set(["responded", "rejected"]);

function toCairoInput(value) {
  if (!value) return "";
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Cairo", year: "numeric", month: "2-digit",
    day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(new Date(value)).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

export async function render({ main }) {
  const staff = await get("/api/v1/admin/staff");
  const filters = el("form", { class: "filters" },
    field(t("common.search"), input({ type: "search", name: "q", maxLength: 100, placeholder: t("admin.searchPlaceholder") }), { wide: true }),
    field(t("requests.service"), select([["", t("requests.allServices")], ...CATEGORIES.map((c) => [c, t(`category.${c}`)])], param("category") || "", { name: "category" })),
    field(t("common.status"), select([["open", t("status.open")], ["", t("requests.anyStatus")], ...STATUSES.map((s) => [s, t(`status.${s}`)])], "open", { name: "status" })),
    field(t("admin.assignedTo"), select([["", t("admin.anyone")], ["me", t("admin.me")], ["unassigned", t("admin.unassigned")], ...staff.map((s) => [s.id, s.name])], param("assigned") || "", { name: "assigned" })),
    field(t("admin.priority"), select([["", t("admin.anyPriority")], ...["urgent", "high", "normal", "low"].map((p) => [p, t(`priority.${p}`)])], "", { name: "priority" })),
    field(t("admin.sort"), select([["newest", t("admin.newest")], ["oldest", t("admin.oldest")], ["due", t("admin.due")], ["updated", t("admin.recent")]], "newest", { name: "sort" })),
    field(t("requests.submittedFrom"), input({ type: "date", name: "submitted_from" })),
    field(t("requests.submittedTo"), input({ type: "date", name: "submitted_to" })),
    el("label", { class: "check" }, el("input", { type: "checkbox", name: "overdue", value: "true", checked: param("overdue") === "1" }), el("span", { text: t("admin.overdueOnly") })),
    el("div", { class: "filter-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.apply") })));
  const results = el("div");
  const detail = el("section", { class: "detail-panel", hidden: true, tabindex: "-1", "aria-live": "polite" });
  let page = 1;

  async function load(p = page) {
    page = p;
    fill(results, loading());
    try {
      const data = await get("/api/v1/admin/requests" + query({ ...Object.fromEntries(new FormData(filters)), page, page_size: 20 }));
      fill(results, data.items.length ? table(
        [t("requests.reference"), t("admin.employee"), t("requests.service"), t("common.status"), t("admin.priority"), t("admin.assignedTo"), t("requests.submitted"), t("admin.deadline")],
        data.items.map((r) => el("tr", { class: r.overdue ? "row-overdue" : "" },
          el("td", {}, el("button", { type: "button", class: "btn btn-link strong", text: r.reference, onclick: () => open(r.id) })),
          el("td", {}, r.employee.name, el("span", { class: "muted small block", text: r.employee.identity.toUpperCase() })),
          el("td", { text: r.category_label }), el("td", {}, statusBadge(r.status)), el("td", {}, priorityBadge(r.priority)),
          el("td", { text: r.assigned_to?.name || t("admin.unassigned") }), el("td", { text: formatDateTime(r.created_at) }),
          el("td", {}, r.due_at ? formatDateTime(r.due_at) : "—", r.overdue ? el("span", { class: "badge badge-danger", text: t("admin.overdue") }) : null))))
        : emptyState(t("requests.none")), pager(data, load));
    } catch (error) {
      fill(results, errorState(error, () => load()));
    }
  }

  async function open(id, notice) {
    detail.hidden = false;
    fill(detail, loading());
    let r;
    try {
      r = await get(`/api/v1/admin/requests/${id}`);
    } catch (error) {
      fill(detail, alertBox(error.message, "error"));
      return;
    }
    setParam("id", id);
    const feedback = el("div", { "aria-live": "polite" }, notice ? alertBox(notice, "success") : null);
    const busy = (on) => detail.querySelectorAll("button, input, select, textarea").forEach((n) => { n.disabled = on; });
    const act = async (fn, success) => {
      busy(true);
      fill(feedback);
      try {
        await fn();
        await Promise.all([open(id, success), load()]);
      } catch (error) {
        busy(false);
        fill(feedback, alertBox(error.message, "error"));
      }
    };

    const message = textarea({ id: "hr-message", rows: 4, maxLength: 5000 });
    const internal = el("input", { type: "checkbox", id: "hr-internal" });
    const actions = r.allowed_transitions.map((to) => {
      const reopen = r.status === "responded" && to === "under_review";
      const name = reopen ? t("admin.actions.reopen") : t(`admin.actions.${to}`);
      return el("button", { type: "button", class: `btn ${to === "rejected" ? "btn-danger" : "btn-primary"}`, text: name, dataset: { action: to }, onclick: async () => {
        const body = message.value.trim();
        if (MESSAGE_REQUIRED.has(to) && !body) { fill(feedback, alertBox(t("admin.messageRequired"), "error")); message.focus(); return; }
        if (internal.checked && body) { fill(feedback, alertBox(t("admin.internalWithDecision"), "error")); return; }
        if (["approved", "rejected", "completed", "resolved"].includes(to)
          && !(await confirmDialog({ title: name, message: t("admin.confirmDecision", { action: name, reference: r.reference }), confirmLabel: name, danger: to === "rejected" }))) return;
        act(() => post(`/api/v1/admin/requests/${id}/transition`, { to_status: to, message: body || null }), t("admin.done"));
      } });
    });
    const addMessage = el("button", { type: "button", class: "btn btn-secondary", text: t("admin.addMessage"), onclick: () => {
      const body = message.value.trim();
      if (!body) { message.focus(); return; }
      act(() => post(`/api/v1/admin/requests/${id}/messages`, { body, internal: internal.checked }), t("common.saved"));
    } });

    const assignee = select([["", t("admin.unassigned")], ...staff.map((s) => [s.id, s.name])], r.assigned_to?.id ?? "", { id: "hr-assignee" });
    assignee.addEventListener("change", () => act(() => post(`/api/v1/admin/requests/${id}/assign`, { assignee_id: assignee.value ? Number(assignee.value) : null }), t("common.saved")));
    const priority = select(["low", "normal", "high", "urgent"].map((p) => [p, t(`priority.${p}`)]), r.priority, { id: "hr-priority" });
    priority.addEventListener("change", () => act(() => patch(`/api/v1/admin/requests/${id}`, { priority: priority.value }), t("common.saved")));
    const due = input({ type: "datetime-local", id: "hr-due", value: toCairoInput(r.due_at) });
    const saveDue = el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("admin.saveDeadline"),
      onclick: () => act(() => patch(`/api/v1/admin/requests/${id}`, due.value ? { due_at: due.value } : { clear_due: true }), t("common.saved")) });

    const files = filePicker();
    const internalDoc = el("input", { type: "checkbox", id: "hr-doc-internal" });
    const upload = el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("common.upload"), onclick: () => {
      if (!files.files.length) return;
      act(async () => {
        const failures = await uploadFiles(`/api/v1/admin/requests/${id}/documents`, [...files.files], { internal: internalDoc.checked ? "true" : "false" });
        if (failures.length) throw new Error(failures.map((f) => `${f.name}: ${f.error}`).join(" "));
      }, t("requests.uploaded"));
    } });
    const closed = r.allowed_transitions.length === 0;
    if (closed) internal.checked = true;

    fill(detail,
      el("div", { class: "detail-head" },
        el("div", {}, el("h2", { text: `${r.reference} · ${r.category_label}` }),
          el("p", {}, statusBadge(r.status), " ", r.overdue ? el("span", { class: "badge badge-danger", text: t("admin.overdue") }) : null,
            el("span", { class: "muted", text: ` ${r.employee.name} (${r.employee.identity.toUpperCase()}) · ${formatDateTime(r.created_at)}` }))),
        el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("app.close"), onclick: () => { detail.hidden = true; setParam("id", null); } })),
      r.legacy_source ? alertBox(t("admin.imported"), "info") : null,
      el("div", { class: "grid-2 detail-grid" },
        el("div", {},
          el("h3", { text: r.subject }),
          r.message ? el("p", { class: "message-body", text: r.message }) : el("p", { class: "muted", text: t("admin.noMessage") }),
          detailsList(r.details),
          r.decided_by ? el("p", { class: "muted small", text: `${t("admin.decidedBy")}: ${r.decided_by.name} · ${formatDateTime(r.decided_at)}` }) : null,
          el("h3", { text: t("requests.documents") }),
          documentList(r.documents, { onRemove: async (doc) => {
            if (await confirmDialog({ title: t("common.remove"), message: t("documents.removeConfirm", { name: doc.name }), danger: true })) {
              act(() => del(`/api/v1/admin/documents/${doc.id}`), t("common.saved"));
            }
          } }),
          el("div", { class: "inline-form" }, field(t("admin.attachHr"), files, { hint: t("common.fileHint") }),
            el("label", { class: "check" }, internalDoc, el("span", { text: t("admin.internalDoc") })), upload)),
        el("div", {},
          el("div", { class: "tracking" },
            field(t("admin.assignedTo"), assignee), field(t("admin.priority"), priority),
            el("div", { class: "field" }, el("label", { for: "hr-due", text: t("admin.deadline") }), due, saveDue)),
          el("h3", { text: t("admin.respond") }),
          field(t("admin.messageLabel"), message),
          el("label", { class: "check" }, internal, el("span", { text: t("admin.internal") })),
          el("div", { class: "form-actions wrap" }, actions, addMessage),
          feedback)),
      el("h3", { text: t("requests.timeline") }), timeline(r.timeline));
    detail.focus();
  }

  filters.addEventListener("submit", (e) => { e.preventDefault(); load(1); });
  const categoryTitle = param("category") ? ` — ${t(`category.${param("category")}`)}` : "";
  fill(main, pageHeader(t("nav.requests") + categoryTitle, t("admin.inbox")), card(null, filters, results), detail);
  await load(1);
  if (param("id")) await open(Number(param("id")));
}
