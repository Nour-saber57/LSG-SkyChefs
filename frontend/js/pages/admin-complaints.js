// Complaints inbox (HR, sensitive "complaints" permission). People the
// complaint concerns are excluded from it entirely (server-side).

import {
  alertBox, confirmDialog, documentList, drawer, el, emptyState, errorState, field, filePicker, fill, get, loading,
  pager, param, post, query, searchBox, section, segments, select, setParam, textarea, uploadFiles,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";
import { caseBadge, caseTimeline, when } from "../cases.js";

const VIEWS = ["open", "submitted", "under_review", "awaiting_clarification", "under_investigation", "resolved", "closed", "all"];
const MESSAGE_REQUIRED = new Set(["awaiting_clarification", "resolved"]);

export async function render({ main, me }) {
  let view = "open";
  let assigned = "";
  const search = searchBox(t("cases.searchPlaceholder"));
  const viewsHolder = el("div");
  const list = el("div");

  async function load(page = 1) {
    fill(list, loading());
    try {
      const data = await get("/api/v1/admin/complaints" + query({ status: view === "all" ? "" : view, assigned, q: search.input.value.trim(), page, page_size: 20 }));
      fill(viewsHolder, segments(VIEWS.map((v) => [v, t(`complaints.views.${v}`), ["open", "all"].includes(v) ? null : data.by_status[v] || 0]),
        view, (v) => { view = v; load(1); }));
      fill(list, data.items.length ? el("div", { class: "table-wrap" }, el("table", { class: "table" },
        el("thead", {}, el("tr", {}, [t("complaints.subject"), t("admin.employee"), t("common.status"), t("admin.assignedTo")]
          .map((h) => el("th", { scope: "col", text: h })))),
        el("tbody", {}, data.items.map((c) => el("tr", { class: "clickable", onclick: () => open(c.id) },
          el("td", {}, el("button", { type: "button", class: "btn-link row-title", text: c.subject, onclick: () => open(c.id) }),
            el("div", { class: "row-sub" }, el("span", { class: "ltr", text: c.reference }), ` · ${when(c.created_at)}`)),
          el("td", { text: c.employee.name }),
          el("td", {}, caseBadge("complaint", c.status)),
          el("td", { text: c.assigned_to?.name || "—" }))))), pager(data, load))
        : emptyState(t("complaints.noneHr")));
    } catch (error) {
      fill(list, errorState(error, () => load(page)));
    }
  }

  async function open(id) {
    const panel = drawer(() => setParam("id", null));
    setParam("id", id);
    fill(panel.body, loading());
    const draw = async (notice) => {
      const c = await get(`/api/v1/admin/complaints/${id}`);
      panel.setHead(c.subject, caseBadge("complaint", c.status), el("span", { class: "ltr", text: c.reference }),
        `${c.employee.name} · ${c.employee.identity}`);
      const feedback = el("div", { "aria-live": "polite" }, notice ? alertBox(notice, "success") : null);
      const run = async (fn, message) => {
        try { await fn(); await Promise.all([draw(message), load()]); } catch (error) { fill(feedback, alertBox(error.message, "error")); }
      };
      const message = textarea({ rows: 4, maxLength: 5000, placeholder: t("complaints.messagePlaceholder") });
      const actions = el("div", { class: "form-actions" },
        c.allowed_transitions.map((to) => el("button", { type: "button",
          class: `btn ${to === "closed" ? "btn-secondary" : to === "awaiting_clarification" ? "btn-secondary" : "btn-primary"}`,
          // Going back to review from "resolved" reopens it; from "awaiting clarification" it resumes.
          text: to === "under_review" && c.status === "resolved" ? t("admin.actions.reopen")
            : to === "under_review" && c.status === "awaiting_clarification" ? t("admin.actions.resume") : t(`complaints.actions.${to}`),
          onclick: async () => {
            const body = message.value.trim();
            if (MESSAGE_REQUIRED.has(to) && !body) { fill(feedback, alertBox(t(`complaints.need.${to}`), "error")); message.focus(); return; }
            if (["resolved", "closed"].includes(to) && !(await confirmDialog({ title: t(`complaints.actions.${to}`),
              message: t("complaints.confirm"), confirmLabel: t(`complaints.actions.${to}`) }))) return;
            run(() => post(`/api/v1/admin/complaints/${id}/transition`, { to_status: to, message: body }), t("admin.done"));
          } })),
        c.status !== "closed" ? el("button", { type: "button", class: "btn btn-ghost", text: t("admin.sendReply"), onclick: () => {
          if (!message.value.trim()) { message.focus(); return; }
          run(() => post(`/api/v1/admin/complaints/${id}/messages`, { body: message.value.trim(), internal: false }), t("admin.replySent"));
        } }) : null,
        el("button", { type: "button", class: "btn btn-ghost", text: t("admin.saveNote"), onclick: () => {
          if (!message.value.trim()) { message.focus(); return; }
          run(() => post(`/api/v1/admin/complaints/${id}/messages`, { body: message.value.trim(), internal: true }), t("admin.noteSaved"));
        } }));
      const assignTo = select([["", t("admin.unassigned")], ...c.assignable.map((s) => [s.id, s.name])], c.assigned_to?.id ?? "");
      assignTo.addEventListener("change", () => run(() => post(`/api/v1/admin/complaints/${id}/assign`, { assignee_id: assignTo.value ? Number(assignTo.value) : null }), t("common.saved")));
      const others = c.assignable.filter((s) => s.id !== me.id);
      const excludeSelect = select([["", t("complaints.excludeChoose")], ...others.map((s) => [s.id, s.name])], "");
      const excludeButton = el("button", { type: "button", class: "btn btn-danger-outline btn-sm", text: t("complaints.exclude"), onclick: async () => {
        if (!excludeSelect.value) return;
        if (!(await confirmDialog({ title: t("complaints.exclude"), message: t("complaints.excludeConfirm"), confirmLabel: t("complaints.exclude"), danger: true }))) return;
        run(() => post(`/api/v1/admin/complaints/${id}/exclusions`, { user_ids: [Number(excludeSelect.value)] }), t("common.saved"));
      } });
      const files = filePicker();
      const internalDoc = el("input", { type: "checkbox", checked: true });
      const upload = el("div", { class: "form" }, field(t("admin.attachHr"), files, { hint: t("common.fileHint") }),
        el("label", { class: "check" }, internalDoc, el("span", { text: t("admin.internalDoc") })),
        el("div", { class: "form-actions" }, el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("common.upload"), onclick: () => {
          if (!files.files.length) return;
          run(async () => {
            const failures = await uploadFiles(`/api/v1/admin/complaints/${id}/documents`, [...files.files], { internal: internalDoc.checked ? "true" : "false" });
            if (failures.length) throw new Error(failures.map((f) => `${f.name}: ${f.error}`).join(" "));
          }, t("requests.uploaded"));
        } })));
      fill(panel.body, feedback,
        section(t("admin.nextStep"), el("p", { class: "hint", text: t("complaints.actionHint") }), message, actions),
        section(t("complaints.body"), el("p", { class: "message-body", text: c.body }),
          c.resolution ? [el("h4", { text: t("complaints.resolution") }), el("p", { class: "message-body", text: c.resolution })] : null),
        section(t("admin.followUp"), el("div", { class: "compact-fields" }, field(t("admin.assignedTo"), assignTo)),
          el("h4", { text: t("complaints.excludedTitle") }),
          el("p", { class: "muted small", text: c.excluded.length ? c.excluded.map((p) => p.name).join("، ") : t("complaints.noExclusions") }),
          el("p", { class: "hint", text: t("complaints.excludeHint") }),
          el("div", { class: "toolbar" }, excludeSelect, excludeButton)),
        section(t("requests.documents"), documentList(c.documents), el("details", { class: "more" }, el("summary", { text: t("admin.attachFile") }), upload)),
        section(t("requests.timeline"), caseTimeline(c.timeline, "complaint", { staffView: true })));
    };
    try { await draw(); } catch (error) { fill(panel.body, alertBox(error.message, "error")); }
  }

  let typing;
  search.input.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => load(1), 350); });
  const mine = segments([["", t("admin.anyone")], ["me", t("admin.me")], ["unassigned", t("admin.unassigned")]], "", (v) => { assigned = v; load(1); });
  fill(main, pageHeader(t("nav.complaintsAdmin"), t("complaints.hrIntro")), alertBox(t("complaints.confidential"), "info"),
    viewsHolder, el("div", { class: "toolbar" }, search.node, mine), el("section", { class: "card flush" }, list));
  await load(1);
  if (param("id")) await open(Number(param("id")));
}
