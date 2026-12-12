// Disciplinary notices (HR, sensitive "disciplinary" permission). The portal
// only delivers a fixed private notice and records collection; it never
// decides or applies a penalty.

import {
  alertBox, card, confirmDialog, documentList, drawer, el, emptyState, errorState, field, filePicker, fill, get, input, loading,
  onSubmit, pager, param, patch, post, query, searchBox, section, segments, setParam, textarea, toast, uploadFiles,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";
import { caseBadge, caseTimeline, employeePicker, when } from "../cases.js";

const VIEWS = ["open", "draft", "notified", "acknowledged", "collected", "cancelled", "all"];

export async function render({ main }) {
  let view = "open";
  const search = searchBox(t("cases.searchPlaceholder"));
  const list = el("div");
  const createHolder = el("div", { hidden: true });
  const viewsHolder = el("div");

  async function load(page = 1) {
    fill(list, loading());
    try {
      const data = await get("/api/v1/admin/disciplinary" + query({ status: view === "all" ? "" : view, q: search.input.value.trim(), page, page_size: 20 }));
      fill(viewsHolder, segments(VIEWS.map((v) => [v, t(`disciplinary.views.${v}`), v === "open" || v === "all" ? null : data.by_status[v] || 0]),
        view, (v) => { view = v; load(1); }));
      fill(list, data.items.length ? el("div", { class: "table-wrap" }, el("table", { class: "table" },
        el("thead", {}, el("tr", {}, [t("admin.employee"), t("disciplinary.internalReference"), t("common.status"), t("cases.updated")]
          .map((h) => el("th", { scope: "col", text: h })))),
        el("tbody", {}, data.items.map((c) => el("tr", { class: "clickable", onclick: () => open(c.id) },
          el("td", {}, el("button", { type: "button", class: "btn-link row-title", text: c.employee.name, onclick: () => open(c.id) }),
            el("div", { class: "row-sub" }, el("span", { class: "ltr", text: c.reference }), ` · ${c.employee.identity}`)),
          el("td", { class: "ltr", text: c.internal_reference || "—" }),
          el("td", {}, caseBadge("disciplinary", c.status)),
          el("td", { class: "muted small", text: when(c.updated_at) }))))), pager(data, load))
        : emptyState(t("disciplinary.none")));
    } catch (error) {
      fill(list, errorState(error, () => load(page)));
    }
  }

  function openCreate() {
    const picker = employeePicker({ multiple: false, name: "employee" });
    const files = filePicker();
    const form = el("form", { class: "form" },
      field(t("admin.employee"), picker.node, { required: true }),
      field(`${t("disciplinary.internalReference")} ${t("common.optional")}`, input({ name: "internal_reference", maxLength: 100 }),
        { hint: t("disciplinary.internalHint") }),
      field(`${t("disciplinary.notes")} ${t("common.optional")}`, textarea({ name: "internal_notes", rows: 3, maxLength: 3000 }),
        { hint: t("disciplinary.internalHint") }),
      field(`${t("disciplinary.document")} ${t("common.optional")}`, files, { hint: t("disciplinary.documentHint") }),
      el("div", { class: "notice-preview" }, el("strong", { text: t("disciplinary.preview") }),
        el("p", { class: "message-body", text: t("disciplinary.fixedNotice") })),
      el("label", { class: "check" }, el("input", { type: "checkbox", name: "send_now" }), el("span", { text: t("disciplinary.sendNow") })),
      el("div", { class: "form-actions" },
        el("button", { type: "submit", class: "btn btn-primary", text: t("disciplinary.create") }),
        el("button", { type: "button", class: "btn btn-ghost", text: t("common.cancel"), onclick: () => { createHolder.hidden = true; } })));
    onSubmit(form, async (data) => {
      const [employeeId] = picker.selected();
      if (!employeeId) throw new Error(t("cases.pickSomeone"));
      const created = await post("/api/v1/admin/disciplinary", { employee_id: employeeId,
        internal_reference: data.get("internal_reference").trim(), internal_notes: data.get("internal_notes").trim(),
        send_now: data.get("send_now") === "on" });
      const failures = await uploadFiles(`/api/v1/admin/disciplinary/${created.id}/documents`, [...files.files]);
      createHolder.hidden = true;
      toast(t("disciplinary.created", { reference: created.reference }));
      failures.forEach((f) => toast(t("services.uploadFailed", { name: f.name, error: f.error }), "error"));
      await load(1);
      open(created.id);
    });
    fill(createHolder, card(t("disciplinary.new"), alertBox(t("disciplinary.noPenalty"), "info"), form));
    createHolder.hidden = false;
  }

  async function open(id) {
    const panel = drawer(() => setParam("id", null));
    setParam("id", id);
    fill(panel.body, loading());
    const draw = async (notice) => {
      const c = await get(`/api/v1/admin/disciplinary/${id}`);
      panel.setHead(c.employee.name, caseBadge("disciplinary", c.status), el("span", { class: "ltr", text: c.reference }),
        `${c.employee.identity} · ${c.employee.department || ""}`);
      const feedback = el("div", { "aria-live": "polite" }, notice ? alertBox(notice, "success") : null);
      const run = async (fn, message) => {
        try { await fn(); await Promise.all([draw(message), load()]); } catch (error) { fill(feedback, alertBox(error.message, "error")); }
      };
      const labels = { notify: c.notified_at ? "disciplinary.resend" : "disciplinary.send", collected: "disciplinary.recordCollected", cancel: "disciplinary.cancel" };
      const actions = el("div", { class: "form-actions" }, c.actions.map((action) => el("button", {
        type: "button", class: `btn ${action === "cancel" ? "btn-danger-outline" : action === "notify" && c.status !== "draft" ? "btn-secondary" : "btn-primary"}`,
        text: t(labels[action]), onclick: async () => {
          if (action !== "notify" && !(await confirmDialog({ title: t(labels[action]), message: t(`disciplinary.confirm.${action}`),
            confirmLabel: t(labels[action]), danger: action === "cancel" }))) return;
          run(() => post(`/api/v1/admin/disciplinary/${id}/actions`, { action }), t("admin.done"));
        } })));
      const ref = input({ value: c.internal_reference, maxLength: 100 });
      const notes = textarea({ rows: 4, maxLength: 3000, value: c.internal_notes });
      const save = el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("common.save"),
        onclick: () => run(() => patch(`/api/v1/admin/disciplinary/${id}`, { internal_reference: ref.value.trim(), internal_notes: notes.value.trim() }), t("common.saved")) });
      const files = filePicker();
      const upload = el("div", { class: "form" }, field(t("disciplinary.document"), files, { hint: t("disciplinary.documentHint") }),
        el("div", { class: "form-actions" }, el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("common.upload"), onclick: () => {
          if (!files.files.length) return;
          run(async () => {
            const failures = await uploadFiles(`/api/v1/admin/disciplinary/${id}/documents`, [...files.files]);
            if (failures.length) throw new Error(failures.map((f) => `${f.name}: ${f.error}`).join(" "));
          }, t("requests.uploaded"));
        } })));
      fill(panel.body, feedback,
        c.actions.length ? section(t("admin.nextStep"), actions) : null,
        section(t("disciplinary.sentText"), el("p", { class: "message-body", text: c.notice }),
          el("dl", { class: "details" },
            el("dt", { text: t("contracts.notifiedAt") }), el("dd", { text: when(c.notified_at) }),
            el("dt", { text: t("contracts.acknowledgedAt") }), el("dd", { text: when(c.acknowledged_at) }),
            el("dt", { text: t("disciplinary.collectedAt") }), el("dd", { text: c.collected_at ? `${when(c.collected_at)} · ${c.collected_recorded_by}` : "—" }))),
        section(t("disciplinary.internalTitle"), alertBox(t("disciplinary.internalHint"), "info"),
          field(t("disciplinary.internalReference"), ref), field(t("disciplinary.notes"), notes), el("div", { class: "form-actions" }, save)),
        section(t("requests.documents"), documentList(c.documents), el("details", { class: "more" }, el("summary", { text: t("admin.attachFile") }), upload)),
        section(t("requests.timeline"), caseTimeline(c.timeline, "disciplinary", { staffView: true })));
    };
    try { await draw(); } catch (error) { fill(panel.body, alertBox(error.message, "error")); }
  }

  let typing;
  search.input.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => load(1), 350); });
  fill(main,
    pageHeader(t("nav.disciplinary"), t("disciplinary.intro"), el("button", { type: "button", class: "btn btn-primary", text: t("disciplinary.new"), onclick: openCreate })),
    createHolder, viewsHolder, el("div", { class: "toolbar" }, search.node), el("section", { class: "card flush" }, list));
  await load(1);
  if (param("id")) await open(Number(param("id")));
}
