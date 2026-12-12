// Contract renewals (HR, "contracts" permission): select employees, send the
// notice, follow acknowledgement and record the outcome. Nothing renews or
// ends a contract automatically.

import {
  alertBox, card, confirmDialog, del, documentList, drawer, el, emptyState, errorState, field, filePicker, fill, get, input, kpi,
  loading, onSubmit, pager, param, patch, post, query, searchBox, section, segments, setParam, textarea, toast, uploadFiles,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";
import { caseBadge, caseTimeline, employeePicker, when } from "../cases.js";

const VIEWS = ["open", "pending", "notified", "acknowledged", "processing", "closed", "all"];
const FINAL = ["renewed", "not_renewed", "cancelled"];

export async function render({ main }) {
  let view = "open";
  let expiring = null;
  const search = searchBox(t("cases.searchPlaceholder"));
  const kpis = el("div", { class: "kpis" });
  const viewsHolder = el("div");
  const list = el("div");
  const createHolder = el("div", { hidden: true });

  const statusFor = (v) => (v === "all" ? "" : v);

  async function load(page = 1) {
    fill(list, loading());
    try {
      const data = await get("/api/v1/admin/contracts" + query({ status: statusFor(view), q: search.input.value.trim(),
        expiring: expiring ?? "", page, page_size: 20 }));
      const { items } = data;
      fill(kpis,
        kpi(t("contracts.expiring30"), data.expiring["30"], { attention: true, iconName: "calendar" }),
        kpi(t("contracts.expiring90"), data.expiring["90"], { iconName: "calendar" }),
        kpi(t("contracts.waitingAck"), data.by_status.notified || 0, { iconName: "bell" }),
        kpi(t("contracts.notSent"), data.by_status.pending || 0, { iconName: "inbox" }));
      fill(viewsHolder, segments(VIEWS.map((v) => [v, t(`contracts.views.${v}`)]), view, (v) => { view = v; load(1); }),
        el("div", { class: "toolbar" }, search.node,
          segments([["", t("contracts.anyEnd")], ["30", t("contracts.within", { days: 30 })], ["90", t("contracts.within", { days: 90 })]],
            expiring === null ? "" : String(expiring), (v) => { expiring = v === "" ? null : Number(v); load(1); }),
          el("a", { class: "btn btn-ghost", href: "/api/v1/admin/contracts.csv" + query({ status: statusFor(view), expiring: expiring ?? "" }), text: t("reports.export") })));
      fill(list, items.length ? el("div", { class: "table-wrap" }, el("table", { class: "table" },
        el("thead", {}, el("tr", {}, [t("admin.employee"), t("contracts.endDate"), t("common.status"), t("cases.updated")]
          .map((h) => el("th", { scope: "col", text: h })))),
        el("tbody", {}, items.map((c) => el("tr", { class: "clickable", onclick: () => open(c.id) },
          el("td", {}, el("button", { type: "button", class: "btn-link row-title", text: c.employee.name, onclick: () => open(c.id) }),
            el("div", { class: "row-sub" }, el("span", { class: "ltr", text: c.reference }), ` · ${c.employee.department || ""}`)),
          el("td", {}, c.contract_end_date || "—", c.days_left !== null && !FINAL.includes(c.status)
            ? el("div", { class: `row-sub${c.days_left <= 30 ? " danger" : ""}`, text: t("contracts.daysLeft", { days: c.days_left }) }) : null),
          el("td", {}, caseBadge("contract", c.status)),
          el("td", { class: "muted small", text: when(c.updated_at) }))))), pager(data, load))
        : emptyState(t("contracts.none")));
    } catch (error) {
      fill(list, errorState(error, () => load(page)));
    }
  }

  function openCreate() {
    const picker = employeePicker();
    const form = el("form", { class: "form" },
      field(t("contracts.employees"), picker.node, { required: true }),
      el("div", { class: "form-row" },
        field(`${t("contracts.endDate")} ${t("common.optional")}`, input({ type: "date", name: "contract_end_date" }))),
      field(`${t("contracts.message")} ${t("common.optional")}`, textarea({ name: "message", rows: 3, maxLength: 2000 }),
        { hint: t("contracts.messageHint") }),
      el("label", { class: "check" }, el("input", { type: "checkbox", name: "send_now" }), el("span", { text: t("contracts.sendNow") })),
      el("div", { class: "form-actions" },
        el("button", { type: "submit", class: "btn btn-primary", text: t("contracts.create") }),
        el("button", { type: "button", class: "btn btn-ghost", text: t("common.cancel"), onclick: () => { createHolder.hidden = true; } })));
    onSubmit(form, async (data) => {
      const ids = picker.selected();
      if (!ids.length) throw new Error(t("cases.pickSomeone"));
      const result = await post("/api/v1/admin/contracts", { employee_ids: ids, contract_end_date: data.get("contract_end_date") || null,
        message: data.get("message").trim(), send_now: data.get("send_now") === "on" });
      createHolder.hidden = true;
      toast(t("contracts.created", { count: result.created.length }));
      if (result.skipped.length) toast(t("contracts.skipped", { names: result.skipped.map((p) => p.name).join("، ") }), "error");
      await load(1);
    });
    fill(createHolder, card(t("contracts.new"), form));
    createHolder.hidden = false;
  }

  async function open(id) {
    const panel = drawer(() => setParam("id", null));
    setParam("id", id);
    fill(panel.body, loading());
    const draw = async (notice) => {
      const c = await get(`/api/v1/admin/contracts/${id}`);
      panel.setHead(c.employee.name, caseBadge("contract", c.status), el("span", { class: "ltr", text: c.reference }),
        `${c.employee.identity} · ${c.employee.department || ""}`);
      const run = async (fn, message) => {
        try { await fn(); await Promise.all([draw(message), load()]); } catch (error) { fill(feedback, alertBox(error.message, "error")); }
      };
      const feedback = el("div", { "aria-live": "polite" }, notice ? alertBox(notice, "success") : null);
      const note = textarea({ rows: 3, maxLength: 2000, placeholder: t("cases.notePlaceholder") });
      const actions = el("div", { class: "form-actions" },
        c.can_send ? el("button", { type: "button", class: "btn btn-primary", text: c.notified_at ? t("contracts.resend") : t("contracts.send"),
          onclick: () => run(() => post(`/api/v1/admin/contracts/${id}/notify`), t("contracts.sent")) }) : null,
        c.allowed_transitions.map((to) => el("button", { type: "button", class: `btn ${to === "cancelled" || to === "not_renewed" ? "btn-danger-outline" : "btn-secondary"}`,
          text: t(`contracts.actions.${to}`), onclick: async () => {
            if (FINAL.includes(to) && !(await confirmDialog({ title: t(`contracts.actions.${to}`), message: t("contracts.confirmOutcome"),
              confirmLabel: t(`contracts.actions.${to}`), danger: to !== "renewed" }))) return;
            run(() => post(`/api/v1/admin/contracts/${id}/status`, { to_status: to, note: note.value.trim() }), t("admin.done"));
          } })),
        el("button", { type: "button", class: "btn btn-ghost", text: t("admin.saveNote"), onclick: () => {
          if (!note.value.trim()) { note.focus(); return; }
          run(() => post(`/api/v1/admin/contracts/${id}/notes`, { body: note.value.trim() }), t("admin.noteSaved"));
        } }));
      const end = input({ type: "date", value: c.contract_end_date || "", disabled: !c.can_send });
      end.addEventListener("change", () => run(() => patch(`/api/v1/admin/contracts/${id}`, { contract_end_date: end.value || null }), t("common.saved")));
      const files = filePicker();
      const internalDoc = el("input", { type: "checkbox", checked: true });
      const upload = el("div", { class: "form" }, field(t("admin.attachHr"), files, { hint: t("common.fileHint") }),
        el("label", { class: "check" }, internalDoc, el("span", { text: t("admin.internalDoc") })),
        el("div", { class: "form-actions" }, el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("common.upload"), onclick: () => {
          if (!files.files.length) return;
          run(async () => {
            const failures = await uploadFiles(`/api/v1/admin/contracts/${id}/documents`, [...files.files], { internal: internalDoc.checked ? "true" : "false" });
            if (failures.length) throw new Error(failures.map((f) => `${f.name}: ${f.error}`).join(" "));
          }, t("requests.uploaded"));
        } })));
      fill(panel.body, feedback,
        section(t("admin.nextStep"), el("p", { class: "hint", text: t("contracts.outcomeHint") }), note, actions),
        section(t("contracts.details"), el("dl", { class: "details" },
          el("dt", { text: t("contracts.endDate") }), el("dd", {}, end),
          el("dt", { text: t("contracts.notifiedAt") }), el("dd", { text: when(c.notified_at) }),
          el("dt", { text: t("contracts.acknowledgedAt") }), el("dd", { text: when(c.acknowledged_at) }),
          c.message ? [el("dt", { text: t("contracts.message") }), el("dd", { class: "message-body", text: c.message })] : null)),
        section(t("requests.documents"), documentList(c.documents, { onRemove: async (doc) => {
          if (await confirmDialog({ title: t("common.remove"), message: t("documents.removeConfirm", { name: doc.name }), danger: true })) {
            run(() => del(`/api/v1/admin/documents/${doc.id}`), t("common.saved"));
          }
        } }), el("details", { class: "more" }, el("summary", { text: t("admin.attachFile") }), upload)),
        section(t("requests.timeline"), caseTimeline(c.timeline, "contract", { staffView: true })));
    };
    try { await draw(); } catch (error) { fill(panel.body, alertBox(error.message, "error")); }
  }

  let typing;
  search.input.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => load(1), 350); });
  fill(main,
    pageHeader(t("nav.contracts"), t("contracts.intro"), el("button", { type: "button", class: "btn btn-primary", text: t("contracts.new"), onclick: openCreate })),
    alertBox(t("contracts.noAutomation"), "info"),
    createHolder, kpis, viewsHolder, el("section", { class: "card flush" }, list));
  await load(1);
  if (param("id")) await open(Number(param("id")));
}
