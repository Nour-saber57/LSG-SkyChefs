import {
  alertBox, confirmDialog, documentList, drawer, el, emptyState, errorState, field, filePicker, fill, formatDateTime,
  formatDay, get, input, loading, onSubmit, pager, param, post, query, section, segments, select, setParam, statusBadge, toast, uploadFiles,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

const CATEGORIES = ["salary", "salary_certificate", "hr_letter", "embassy_letter", "holiday", "insurance", "insurance_change",
  "insurance_letter", "job_title_letter", "medical_certificate"];
const STATUSES = ["pending", "under_review", "awaiting_clarification", "responded", "approved", "ready_for_collection",
  "accepted", "rejected", "resolved", "completed", "collected", "cancelled"];

export function timelineText(item) {
  const name = item.body || "";
  if (item.kind === "status_changed") return t("requests.event.status_changed", { status: t(`status.${item.to_status}`) });
  if (["assigned", "document_added", "document_removed"].includes(item.kind)) return t(`requests.event.${item.kind}`, { name });
  return t(`requests.event.${item.kind}`);
}

export function actorName(name) {
  return { you: t("common.you"), hr: t("common.hrTeam"), system: t("common.system") }[name] || name;
}

/** `employeeName` is given in the HR view, where actors are staff names. */
export function timeline(items, { employeeName } = {}) {
  return el("ol", { class: "timeline" }, items.map((item) => {
    const fromHr = employeeName ? item.actor_name !== employeeName : item.actor_name === "hr";
    const showBody = item.body && ["reply", "note", "status_changed", "employee_reply"].includes(item.kind);
    return el("li", { class: [item.internal ? "internal" : "", fromHr && item.kind !== "created" ? "from-hr" : ""].join(" ") },
      el("div", { class: "timeline-head" },
        el("span", { text: timelineText(item) }),
        item.internal ? el("span", { class: "badge badge-internal", text: t("documents.internal") }) : null),
      el("div", { class: "muted small", text: `${actorName(item.actor_name)} · ${formatDateTime(item.created_at)}` }),
      showBody ? el("div", { class: "timeline-body message-body", text: item.body }) : null);
  }));
}

export function detailsList(details) {
  const labels = { start_date: "first", end_date: "last", calendar_days: "days", employee_code_provided: "code", account_identity: "account",
    purpose: "purpose", embassy: "embassy", appointment_date: "appointmentDate", appointment_time: "appointmentTime",
    employee_number: "employeeNumber", job_title_on_record: "jobTitle", absence_start: "absenceStart", absence_end: "absenceEnd" };
  const entries = Object.entries(details || {}).filter(([k, v]) => v !== null && v !== "" && labels[k]);
  if (!entries.length) return null;
  return el("dl", { class: "details" }, entries.map(([k, v]) => [
    el("dt", { text: t(`requests.detail.${labels[k]}`) }),
    el("dd", { class: k.endsWith("_time") || k === "employee_number" ? "ltr" : null,
      text: k.endsWith("_date") || k.startsWith("absence_") ? formatDay(v) : String(v) })]));
}

export async function render({ main }) {
  let view = param("view") === "history" ? "history" : "active";
  const category = select([["", t("requests.allServices")], ...CATEGORIES.map((c) => [c, t(`category.${c}`)])], param("category") || "",
    { "aria-label": t("requests.service") });
  const status = select([["", t("requests.anyStatus")], ...STATUSES.map((s) => [s, t(`status.${s}`)])], "", { "aria-label": t("common.status") });
  const from = input({ type: "date" });
  const to = input({ type: "date" });
  const more = el("div", { class: "more-filters", hidden: true },
    el("div", { class: "form-row" }, field(t("common.status"), status), field(t("requests.submittedFrom"), from), field(t("requests.submittedTo"), to)));
  const moreButton = el("button", { type: "button", class: "btn btn-ghost", "aria-expanded": "false", text: t("admin.moreFilters"),
    onclick: () => { more.hidden = !more.hidden; moreButton.setAttribute("aria-expanded", String(!more.hidden)); } });
  [category, status, from, to].forEach((c) => c.addEventListener("change", () => load(1)));
  const list = el("div");

  async function load(page = 1) {
    fill(list, loading());
    try {
      const data = await get("/api/v1/requests" + query({ view, category: category.value, status: status.value,
        submitted_from: from.value, submitted_to: to.value, page, page_size: 15 }));
      fill(list, data.items.length
        ? el("ul", { class: "rows" }, data.items.map((r) => el("li", {},
            el("div", { class: "row-main" },
              el("button", { type: "button", class: "btn-link row-title", text: r.subject, onclick: () => open(r.id) }),
              el("span", { class: "row-sub" }, el("span", { class: "ltr", text: r.reference }), ` · ${r.category_label} · ${formatDateTime(r.created_at)}`)),
            el("div", { class: "row-end" }, statusBadge(r.status)))))
        : emptyState(t("requests.none")),
        pager(data, load));
    } catch (error) {
      fill(list, errorState(error, () => load(page)));
    }
  }

  async function open(id) {
    const panel = drawer(() => setParam("id", null));
    fill(panel.body, loading());
    setParam("id", id);
    const draw = async () => {
      const r = await get(`/api/v1/requests/${id}`);
      panel.setHead(r.subject, statusBadge(r.status), el("span", { class: "ltr", text: r.reference }), r.category_label, formatDateTime(r.created_at));
      const files = filePicker();
      const uploadForm = el("form", { class: "form" },
        field(t("requests.attach"), files, { hint: t("common.fileHint") }),
        field(t("requests.attachDescription"), input({ name: "description", maxLength: 500 })),
        el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-secondary btn-sm", text: t("common.upload") })));
      onSubmit(uploadForm, async (data) => {
        if (!files.files.length) return;
        const failures = await uploadFiles(`/api/v1/requests/${id}/documents`, [...files.files], { description: data.get("description") || "" });
        if (failures.length) throw new Error(failures.map((f) => `${f.name}: ${f.error}`).join(" "));
        toast(t("requests.uploaded"));
        await draw();
      });
      const replyForm = el("form", { class: "form" },
        field(t("requests.replyLabel"), el("textarea", { name: "body", maxLength: 3000, rows: 4, required: true })),
        el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary btn-sm", text: t("requests.sendReply") })));
      onSubmit(replyForm, async (data) => {
        await post(`/api/v1/requests/${id}/reply`, { body: data.get("body").trim() });
        toast(t("requests.replySent"));
        await Promise.all([draw(), load()]);
      });
      const waiting = r.status === "awaiting_clarification"
        ? alertBox(t("requests.clarificationAsked"), "warning")
        : r.status === "ready_for_collection" ? alertBox(t("requests.readyNotice"), "success") : null;
      fill(panel.body,
        waiting,
        r.can_reply ? section(t("requests.replyTitle"), replyForm) : null,
        section(t("requests.message"), r.message ? el("p", { class: "message-body", text: r.message }) : null, detailsList(r.details)),
        section(t("requests.timeline"), timeline(r.timeline)),
        section(t("requests.documents"), documentList(r.documents),
          r.can_attach ? el("details", { class: "more" }, el("summary", { text: t("requests.attach") }), uploadForm) : null),
        r.can_cancel ? el("div", { class: "form-actions" }, el("button", { type: "button", class: "btn btn-danger-outline btn-sm", text: t("requests.cancel"), onclick: async () => {
          if (!(await confirmDialog({ title: t("requests.cancel"), message: t("requests.cancelConfirm"), confirmLabel: t("requests.cancel"), danger: true }))) return;
          try {
            await post(`/api/v1/requests/${id}/cancel`);
            toast(t("requests.cancelled"));
            await Promise.all([draw(), load()]);
          } catch (error) { toast(error.message, "error"); }
        } })) : null);
    };
    try { await draw(); } catch (error) { fill(panel.body, alertBox(error.message, "error")); }
  }

  const views = segments([["active", t("requests.current")], ["history", t("requests.history")]], view, (v) => { view = v; setParam("view", v === "history" ? v : null); load(1); });
  fill(main,
    pageHeader(t("nav.myRequests"), null, el("a", { class: "btn btn-primary", href: "/hr-services", text: t("requests.new") })),
    views,
    el("div", { class: "toolbar" }, category, moreButton, more),
    el("section", { class: "card" }, list));
  await load(1);
  if (param("id")) await open(Number(param("id")));
}
