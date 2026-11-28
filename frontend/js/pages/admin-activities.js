import {
  confirmDialog, del, el, emptyState, errorState, field, fill, formatDay, get, input, loading, modal, onSubmit, pager, post, put,
  query, select, textarea, toast,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";
import { audiencePicker, audienceSummary } from "../audience.js";

export async function render({ main }) {
  let archived = false;
  let when = "all";
  const search = input({ type: "search", maxLength: 100, placeholder: t("common.search"), "aria-label": t("common.search") });
  const whenSelect = select([["all", t("activities.all")], ["upcoming", t("activities.upcoming")], ["past", t("activities.past")]], when, { "aria-label": t("activities.upcoming") });
  whenSelect.addEventListener("change", () => { when = whenSelect.value; load(1); });
  const tabs = el("div", { class: "tabs", role: "tablist" });
  const list = el("div", { class: "card-list" });

  function drawTabs() {
    fill(tabs, [[false, "activities.active"], [true, "activities.archived"]].map(([value, key]) => el("button", { type: "button", role: "tab",
      class: `tab${value === archived ? " active" : ""}`, "aria-selected": String(value === archived), text: t(key), onclick: () => { archived = value; drawTabs(); load(1); } })));
  }

  async function load(page = 1) {
    fill(list, loading());
    try {
      const data = await get("/api/v1/admin/activities" + query({ archived, when, q: search.value.trim(), page, page_size: 12 }));
      fill(list, data.items.length ? data.items.map(row) : emptyState(t("activities.none")), pager(data, load));
    } catch (error) {
      fill(list, errorState(error, () => load(page)));
    }
  }

  function row(a) {
    return el("article", { class: "card activity-card" },
      el("span", { class: `badge kind-${a.kind}`, text: t(`activities.${a.kind}`) }),
      el("h2", { class: "card-title", text: a.title }),
      el("p", { class: "meta", text: `${formatDay(a.start_date)}${a.end_date !== a.start_date ? ` ${t("common.to")} ${formatDay(a.end_date)}` : ""} · ${a.location}` }),
      el("p", { class: "muted small", text: `${t("audience.label")}: ${audienceSummary(a)} · ${t("activities.recipients", { count: a.recipient_count })}` }),
      el("p", { class: "message-body clamp", text: a.description }),
      el("div", { class: "form-actions" },
        archived ? el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("activities.restore"), onclick: async () => {
          await post(`/api/v1/admin/activities/${a.id}/restore`); toast(t("common.saved")); load();
        } }) : [
          el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("common.edit"), onclick: () => openForm(a) }),
          el("button", { type: "button", class: "btn btn-danger-outline btn-sm", text: t("activities.archive"), onclick: async () => {
            if (!(await confirmDialog({ title: t("activities.archive"), message: t("activities.archiveConfirm", { title: a.title }), danger: true }))) return;
            await del(`/api/v1/admin/activities/${a.id}`); toast(t("common.saved")); load();
          } })]));
  }

  async function openForm(activity) {
    const picker = await audiencePicker(activity ? {
      audience: activity.audience, employee_ids: activity.targets.employees.map((e) => e.id), department_ids: activity.targets.departments.map((d) => d.id),
    } : undefined);
    const form = el("form", { class: "form" },
      el("div", { class: "form-row" },
        field(t("courses.name"), input({ name: "title", maxLength: 150, value: activity?.title || "" }), { required: true }),
        field(t("activities.kind"), select([["activity", t("activities.activity")], ["program", t("activities.program")]], activity?.kind || "activity", { name: "kind" }))),
      field(t("common.description"), textarea({ name: "description", maxLength: 5000, rows: 5, value: activity?.description || "" }), { required: true }),
      el("div", { class: "form-row" },
        field(t("activities.start"), input({ type: "date", name: "start_date", value: activity?.start_date || "" }), { required: true }),
        field(t("activities.end"), input({ type: "date", name: "end_date", value: activity?.end_date || "" }), { required: true }),
        field(t("common.location"), input({ name: "location", maxLength: 150, value: activity?.location || "" }), { required: true })),
      picker.node,
      el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.save") })));
    const handle = modal({ title: t(activity ? "activities.editTitle" : "activities.add"), body: form, wide: true });
    onSubmit(form, async (data) => {
      const audience = picker.value();
      const body = {
        title: data.get("title").trim(), kind: data.get("kind"), description: data.get("description").trim(),
        start_date: data.get("start_date"), end_date: data.get("end_date"), location: data.get("location").trim(),
        audience: audience.audience,
        employee_ids: audience.audience === "selected" ? audience.employee_ids : [],
        department_ids: audience.audience === "selected" ? audience.department_ids : [],
      };
      if (activity) await put(`/api/v1/admin/activities/${activity.id}`, body);
      else await post("/api/v1/admin/activities", body);
      handle.close();
      toast(t(activity ? "activities.updated" : "activities.created"));
      await load(1);
    });
  }

  const searchForm = el("form", { class: "search-form", role: "search" }, search, whenSelect, el("button", { type: "submit", class: "btn btn-secondary", text: t("common.search") }));
  searchForm.addEventListener("submit", (e) => { e.preventDefault(); load(1); });
  fill(main, pageHeader(t("activities.title"), null, el("button", { type: "button", class: "btn btn-primary", text: t("activities.add"), onclick: () => openForm(null) })),
    el("div", { class: "toolbar" }, tabs, searchForm), list);
  drawTabs();
  await load(1);
}
