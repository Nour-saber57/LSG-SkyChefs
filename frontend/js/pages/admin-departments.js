import { alertBox, card, el, field, fill, get, input, onSubmit, patch, post, table, toast } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

export async function render({ main }) {
  const list = el("div");

  async function load() {
    const departments = await get("/api/v1/admin/departments");
    fill(list, table([t("departments.name"), t("departments.count"), t("common.status"), t("common.actions")],
      departments.map((d) => {
        const name = input({ value: d.name, maxLength: 150, "aria-label": t("departments.name") });
        const save = el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("departments.rename"), onclick: () => update(d.id, { name: name.value.trim() }) });
        return el("tr", {},
          el("td", {}, el("div", { class: "inline" }, name, save)),
          el("td", { text: d.employee_count }),
          el("td", {}, el("span", { class: `badge ${d.active ? "status-approved" : "status-cancelled"}`, text: t(d.active ? "employees.active" : "employees.inactive") })),
          el("td", {}, el("button", { type: "button", class: "btn btn-link", text: t(d.active ? "departments.deactivate" : "departments.activate"),
            onclick: () => update(d.id, { active: !d.active }) })));
      })));
  }

  async function update(id, body) {
    try {
      await patch(`/api/v1/admin/departments/${id}`, body);
      toast(t("common.saved"));
      await load();
    } catch (error) { toast(error.message, "error"); }
  }

  const form = el("form", { class: "inline-form" },
    field(t("departments.name"), input({ name: "name", maxLength: 150 }), { required: true }),
    el("button", { type: "submit", class: "btn btn-primary", text: t("departments.add") }));
  onSubmit(form, async (data) => {
    await post("/api/v1/admin/departments", { name: data.get("name").trim() });
    form.reset();
    toast(t("common.saved"));
    await load();
  });

  fill(main, pageHeader(t("departments.title")), alertBox(t("departments.provisional"), "info"), card(null, form, list));
  await load();
}
