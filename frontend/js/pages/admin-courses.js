// HR course management: publish, edit, audiences, documents, responses.

import {
  alertBox, api, confirmDialog, del, documentList, drawer, el, emptyState, errorState, field, fill, formatDay, get, input, loading,
  modal, onSubmit, pager, param, post, query, searchBox, section, segments, setParam, table, textarea, toast, uploadFiles, filePicker,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";
import { audiencePicker, audienceSummary } from "../audience.js";

function progressSummary(stats) {
  const pct = (n) => (stats.assigned ? (n / stats.assigned) * 100 : 0);
  return el("div", { class: "response-summary" },
    el("div", { class: "progress" }, el("span", { class: "p-accepted", style: `width:${pct(stats.accepted)}%` }),
      el("span", { class: "p-declined", style: `width:${pct(stats.declined)}%` })),
    el("p", { class: "legend", text: t("courses.stats", { assigned: stats.assigned, accepted: stats.accepted, declined: stats.declined, none: stats.no_response }) }));
}

export async function render({ main }) {
  let status = "active";
  const search = searchBox(t("common.search"));
  const tabs = segments(["active", "archived", "removed"].map((s) => [s, t(`courses.${s}`)]), status, (s) => { status = s; load(1); });
  const list = el("div", { class: "card-list" });

  async function load(page = 1) {
    fill(list, loading());
    try {
      const data = await get("/api/v1/admin/courses" + query({ status, q: search.input.value.trim(), page, page_size: 10 }));
      fill(list, data.items.length ? data.items.map((c) => el("article", { class: "card course-row" },
        el("div", {}, el("h2", { class: "card-title" }, el("button", { type: "button", class: "btn btn-link strong", text: c.title, onclick: () => open(c.id) })),
          el("p", { class: "meta", text: `${formatDay(c.start_date)}${c.end_date ? ` ${t("common.to")} ${formatDay(c.end_date)}` : ""} · ${c.location}` }),
          el("p", { class: "muted small", text: `${t("audience.label")}: ${audienceSummary(c)}` })),
        el("div", { class: "course-progress" }, progressSummary(c.stats))))
        : emptyState(t("courses.none")), pager(data, load));
    } catch (error) {
      fill(list, errorState(error, () => load(page)));
    }
  }

  async function courseForm(course) {
    const picker = await audiencePicker(course ? {
      audience: course.audience, employee_ids: course.targets.employees.map((e) => e.id), department_ids: course.targets.departments.map((d) => d.id),
    } : undefined);
    const image = input({ type: "file", name: "image", accept: "image/jpeg,image/png,image/webp" });
    const form = el("form", { class: "form" },
      field(t("courses.name"), input({ name: "title", maxLength: 150, value: course?.title || "" }), { required: true }),
      field(t("common.description"), textarea({ name: "description", maxLength: 5000, rows: 5, value: course?.description || "" }), { required: true }),
      el("div", { class: "form-row" },
        field(t("courses.start"), input({ type: "date", name: "start_date", value: course?.start_date || "" }), { required: true }),
        field(t("courses.end"), input({ type: "date", name: "end_date", value: course?.end_date || "" }), { hint: t("common.optional") }),
        field(t("courses.deadline"), input({ type: "date", name: "response_deadline", value: course?.response_deadline || "" }), { hint: t("common.optional") })),
      el("div", { class: "form-row" },
        field(t("common.location"), input({ name: "location", maxLength: 150, value: course?.location || "" }), { required: true }),
        field(t("courses.duration"), input({ name: "duration", maxLength: 100, value: course?.duration || "" }), { hint: t("common.optional") })),
      field(t("courses.image"), image),
      course?.image_url ? el("label", { class: "check" }, el("input", { type: "checkbox", name: "remove_image", value: "true" }), el("span", { text: t("courses.removeImage") })) : null,
      picker.node,
      el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.save") })));
    return { form, picker };
  }

  function formData(data, picker) {
    const body = new FormData();
    for (const key of ["title", "description", "start_date", "end_date", "response_deadline", "location", "duration"]) body.append(key, (data.get(key) || "").trim());
    const image = data.get("image");
    if (image && image.size) body.append("image", image);
    if (data.get("remove_image")) body.append("remove_image", "true");
    const audience = picker.value();
    body.append("audience", audience.audience);
    if (audience.audience === "selected") {
      audience.employee_ids.forEach((id) => body.append("employee_ids", id));
      audience.department_ids.forEach((id) => body.append("department_ids", id));
    }
    return body;
  }

  async function openCreate() {
    const { form, picker } = await courseForm(null);
    const handle = modal({ title: t("courses.add"), body: form, wide: true });
    onSubmit(form, async (data) => {
      const created = await api("/api/v1/admin/courses", { method: "POST", body: formData(data, picker) });
      handle.close();
      toast(t("courses.created"));
      await load(1);
      await open(created.id);
    });
  }

  let panel = null;
  async function open(id) {
    if (!panel) panel = drawer(() => { panel = null; setParam("id", null); });
    fill(panel.body, loading());
    let c;
    try { c = await get(`/api/v1/admin/courses/${id}`); } catch (error) { fill(panel.body, alertBox(error.message, "error")); return; }
    setParam("id", id);
    const responses = el("div");
    let filter = "all";
    const filterTabs = el("div", { class: "tabs small" });
    const drawFilters = () => fill(filterTabs, [["all", t("common.all")], ["accepted", t("courses.filterAccepted")], ["declined", t("courses.filterDeclined")], ["no_response", t("courses.filterNone")]]
      .map(([f, label]) => el("button", { type: "button", class: `tab${f === filter ? " active" : ""}`, text: label, onclick: () => { filter = f; drawFilters(); loadResponses(1); } })));
    async function loadResponses(page = 1) {
      fill(responses, loading());
      const data = await get(`/api/v1/admin/courses/${id}/responses` + query({ filter, page, page_size: 50 }));
      fill(responses, data.items.length ? table([t("common.name"), t("employees.number"), t("employees.department"), t("common.status"), t("courses.reason")],
        data.items.map((r) => el("tr", {}, el("td", { text: r.name }), el("td", { text: r.employee_number.toUpperCase() }), el("td", { text: r.department || "—" }),
          el("td", {}, el("span", { class: `badge resp-${r.response}`, text: t(`dashboard.${{ accepted: "accepted", declined: "declined", no_response: "noResponse" }[r.response]}`) })),
          el("td", { text: r.reason || "" })))) : emptyState(), pager(data, loadResponses));
    }
    const docFiles = filePicker();
    const uploadDocs = el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("common.upload"), onclick: async () => {
      const failures = await uploadFiles(`/api/v1/admin/courses/${id}/documents`, [...docFiles.files]);
      if (failures.length) toast(failures.map((f) => `${f.name}: ${f.error}`).join(" "), "error"); else toast(t("requests.uploaded"));
      await open(id);
    } });
    const lifecycle = async (action) => {
      if (action === "remove") {
        if (!(await confirmDialog({ title: t("common.remove"), message: t("courses.removeConfirm", { title: c.title }), danger: true }))) return;
        await del(`/api/v1/admin/courses/${id}`);
        panel?.close();
      } else {
        await post(`/api/v1/admin/courses/${id}/${action}`);
        await open(id);
      }
      toast(t("common.saved"));
      await load();
    };
    const edit = async () => {
      const { form, picker } = await courseForm(c);
      const handle = modal({ title: t("courses.editTitle"), body: form, wide: true });
      onSubmit(form, async (data) => {
        await api(`/api/v1/admin/courses/${id}`, { method: "PUT", body: formData(data, picker) });
        handle.close();
        toast(t("courses.updated"));
        await Promise.all([load(), open(id)]);
      });
    };
    panel.setHead(c.title, `${formatDay(c.start_date)}${c.end_date ? ` ${t("common.to")} ${formatDay(c.end_date)}` : ""}`, c.location);
    fill(panel.body,
      el("div", { class: "form-actions" },
        c.removed_at ? el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("courses.restore"), onclick: () => lifecycle("restore") }) : [
          el("button", { type: "button", class: "btn btn-primary btn-sm", text: t("common.edit"), onclick: edit }),
          c.archived_at ? el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("courses.restore"), onclick: () => lifecycle("restore") })
            : el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("courses.archive"), onclick: () => lifecycle("archive") }),
          el("button", { type: "button", class: "btn btn-danger-outline btn-sm", text: t("common.remove"), onclick: () => lifecycle("remove") })]),
      section(t("courses.responses"), progressSummary(c.stats), filterTabs, responses),
      section(t("common.details"),
        el("p", { class: "message-body", text: c.description }),
        el("dl", { class: "details" },
          c.duration ? [el("dt", { text: t("courses.duration") }), el("dd", { text: c.duration })] : null,
          c.response_deadline ? [el("dt", { text: t("courses.deadline") }), el("dd", { text: formatDay(c.response_deadline) })] : null,
          el("dt", { text: t("audience.label") }), el("dd", { text: audienceSummary(c) }))),
      section(t("courses.documents"), documentList(c.documents, { onRemove: async (doc) => {
        if (await confirmDialog({ title: t("common.remove"), message: t("documents.removeConfirm", { name: doc.name }), danger: true })) {
          await del(`/api/v1/admin/documents/${doc.id}`); await open(id);
        }
      } }),
        el("details", { class: "more" }, el("summary", { text: t("common.upload") }),
          el("div", { class: "form" }, field(t("common.upload"), docFiles, { hint: t("common.fileHint") }), el("div", { class: "form-actions" }, uploadDocs)))));
    drawFilters();
    await loadResponses(1);
  }

  let typing;
  search.input.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => load(1), 350); });
  fill(main, pageHeader(t("courses.title"), null, el("button", { type: "button", class: "btn btn-primary", text: t("courses.add"), onclick: openCreate })),
    tabs, el("div", { class: "toolbar" }, search.node), list);
  await load(1);
  if (param("id")) await open(Number(param("id")));
}
