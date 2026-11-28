import {
  alertBox, card, confirmDialog, documentList, el, emptyState, errorState, field, filePicker, fill, formatDateTime,
  formatDay, get, input, loading, onSubmit, pager, param, post, query, select, setParam, statusBadge, table, toast, uploadFiles,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

const CATEGORIES = ["salary", "hr_letter", "holiday", "insurance", "insurance_change"];
const STATUSES = ["pending", "under_review", "responded", "approved", "rejected", "resolved", "completed", "cancelled"];

export function timelineText(item) {
  const name = item.body || "";
  if (item.kind === "status_changed") return t("requests.event.status_changed", { status: t(`status.${item.to_status}`) });
  if (["assigned", "document_added", "document_removed"].includes(item.kind)) return t(`requests.event.${item.kind}`, { name });
  return t(`requests.event.${item.kind}`);
}

export function actorName(name) {
  return { you: t("common.you"), hr: t("common.hrTeam"), system: t("common.system") }[name] || name;
}

export function timeline(items) {
  return el("ol", { class: "timeline" }, items.map((item) => el("li", { class: item.internal ? "internal" : "" },
    el("div", { class: "timeline-head" },
      el("strong", { text: timelineText(item) }),
      item.internal ? el("span", { class: "badge badge-internal", text: t("documents.internal") }) : null),
    el("p", { class: "muted small", text: `${actorName(item.actor_name)} · ${formatDateTime(item.created_at)}` }),
    item.body && ["reply", "note", "status_changed"].includes(item.kind) ? el("p", { class: "message-body", text: item.body }) : null)));
}

export function detailsList(details) {
  const labels = { start_date: "first", end_date: "last", calendar_days: "days", employee_code_provided: "code", account_identity: "account" };
  const entries = Object.entries(details || {}).filter(([k, v]) => v !== null && v !== "" && labels[k]);
  if (!entries.length) return null;
  return el("dl", { class: "details" }, entries.map(([k, v]) => [
    el("dt", { text: t(`requests.detail.${labels[k]}`) }),
    el("dd", { text: k.endsWith("_date") ? formatDay(v) : String(v) })]));
}

export async function render({ main }) {
  const view = param("view") === "history" ? "history" : "active";
  const filters = el("form", { class: "filters" },
    field(t("requests.service"), select([["", t("requests.allServices")], ...CATEGORIES.map((c) => [c, t(`category.${c}`)])], param("category") || "", { name: "category" })),
    field(t("common.status"), select([["", t("requests.anyStatus")], ["open", t("requests.openOnly")], ...STATUSES.map((s) => [s, t(`status.${s}`)])], "", { name: "status" })),
    field(t("requests.submittedFrom"), input({ type: "date", name: "submitted_from" })),
    field(t("requests.submittedTo"), input({ type: "date", name: "submitted_to" })),
    el("div", { class: "filter-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.apply") })));
  const results = el("div");
  const detail = el("section", { class: "detail-panel", hidden: true, "aria-live": "polite", tabindex: "-1" });
  const tabs = el("div", { class: "tabs", role: "tablist" },
    ["active", "history"].map((v) => el("a", { href: `/requests${query({ view: v === "history" ? "history" : null })}`, role: "tab",
      class: `tab${v === view ? " active" : ""}`, "aria-selected": String(v === view), text: t(v === "active" ? "requests.current" : "requests.history") })));

  let page = 1;
  async function load(p = page) {
    page = p;
    fill(results, loading());
    const data = Object.fromEntries(new FormData(filters));
    try {
      const listing = await get("/api/v1/requests" + query({ ...data, view, page, page_size: 15 }));
      fill(results, listing.items.length
        ? table([t("requests.reference"), t("requests.service"), t("requests.subject"), t("common.status"), t("requests.submitted")],
          listing.items.map((r) => el("tr", {},
            el("td", {}, el("button", { type: "button", class: "btn btn-link strong", text: r.reference, onclick: () => open(r.id) })),
            el("td", { text: r.category_label }), el("td", { text: r.subject }),
            el("td", {}, statusBadge(r.status)), el("td", { text: formatDateTime(r.created_at) }))))
        : emptyState(t("requests.none")),
        pager(listing, load));
    } catch (error) {
      fill(results, errorState(error, () => load()));
    }
  }

  async function open(id) {
    detail.hidden = false;
    fill(detail, loading());
    try {
      const r = await get(`/api/v1/requests/${id}`);
      setParam("id", id);
      const files = filePicker();
      const uploadForm = el("form", { class: "inline-form" },
        field(t("requests.attach"), files, { hint: t("common.fileHint") }),
        field(t("requests.attachDescription"), input({ name: "description", maxLength: 500 })),
        el("button", { type: "submit", class: "btn btn-secondary", text: t("common.upload") }));
      onSubmit(uploadForm, async (data) => {
        if (!files.files.length) return;
        const failures = await uploadFiles(`/api/v1/requests/${id}/documents`, [...files.files], { description: data.get("description") || "" });
        if (failures.length) throw new Error(failures.map((f) => `${f.name}: ${f.error}`).join(" "));
        toast(t("requests.uploaded"));
        await open(id);
      });
      fill(detail,
        el("div", { class: "detail-head" },
          el("div", {}, el("h2", { text: `${r.reference} · ${r.category_label}` }),
            el("p", {}, statusBadge(r.status), " ", el("span", { class: "muted", text: formatDateTime(r.created_at) }))),
          el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("app.close"), onclick: () => { detail.hidden = true; setParam("id", null); } })),
        el("h3", { text: r.subject }),
        r.message ? el("p", { class: "message-body", text: r.message }) : null,
        detailsList(r.details),
        el("h3", { text: t("requests.documents") }), documentList(r.documents),
        r.can_attach ? uploadForm : null,
        el("h3", { text: t("requests.timeline") }), timeline(r.timeline),
        r.can_cancel ? el("button", { type: "button", class: "btn btn-danger-outline", text: t("requests.cancel"), onclick: async () => {
          if (!(await confirmDialog({ title: t("requests.cancel"), message: t("requests.cancelConfirm"), confirmLabel: t("requests.cancel"), danger: true }))) return;
          try {
            await post(`/api/v1/requests/${id}/cancel`);
            toast(t("requests.cancelled"));
            await Promise.all([open(id), load()]);
          } catch (error) { toast(error.message, "error"); }
        } }) : null);
      detail.focus();
    } catch (error) {
      fill(detail, alertBox(error.message, "error"));
    }
  }

  filters.addEventListener("submit", (e) => { e.preventDefault(); load(1); });
  fill(main, pageHeader(t("nav.myRequests"), view === "history" ? null : null), tabs, card(null, filters, results), detail);
  await load(1);
  if (param("id")) await open(Number(param("id")));
}
