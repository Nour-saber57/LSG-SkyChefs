// HR permissions ("access_admin" permission). Sensitive permissions are
// never part of the standard set and nobody can change their own access;
// the server enforces both.

import { alertBox, card, el, errorState, fill, get, loading, put, toast } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

export async function render({ main, me }) {
  const body = el("div");
  fill(main, pageHeader(t("nav.permissions"), t("permissions.intro")), alertBox(t("permissions.howItWorks"), "info"), body);

  async function load() {
    fill(body, loading());
    let data;
    try {
      data = await get("/api/v1/admin/permissions");
    } catch (error) {
      fill(body, errorState(error, load));
      return;
    }
    fill(body, data.staff.map((person) => staffCard(person, data.catalog)));
  }

  function staffCard(person, catalog) {
    const self = person.id === me.id;
    const boxes = catalog.map((p) => {
      const box = el("input", { type: "checkbox", value: p.key, checked: person.permissions.includes(p.key), disabled: self || !person.active });
      return el("label", { class: `check permission${p.sensitive ? " sensitive" : ""}` }, box,
        el("span", {}, el("strong", { text: t(`permissions.keys.${p.key}`) }),
          p.sensitive ? el("span", { class: "badge badge-danger", text: t("permissions.sensitive") }) : null,
          el("small", { class: "muted", text: t(`permissions.hints.${p.key}`) })));
    });
    const save = async (permissions) => {
      try {
        await put(`/api/v1/admin/permissions/${person.id}`, { permissions });
        toast(t("common.saved"));
        await load();
      } catch (error) { toast(error.message, "error"); }
    };
    return card(null,
      el("div", { class: "notice-head" },
        el("div", {}, el("h3", { class: "card-title", text: person.name }), el("p", { class: "muted small ltr", text: person.identity })),
        el("span", { class: `badge ${person.standard ? "survey-draft" : "survey-open"}`, text: person.standard ? t("permissions.standard") : t("permissions.custom") })),
      self ? alertBox(t("permissions.selfNote"), "info") : null,
      !person.active ? alertBox(t("permissions.inactive"), "info") : null,
      el("div", { class: "permission-grid" }, boxes),
      self || !person.active ? null : el("div", { class: "form-actions" },
        el("button", { type: "button", class: "btn btn-primary btn-sm", text: t("common.save"),
          onclick: () => save(boxes.map((b) => b.querySelector("input")).filter((i) => i.checked).map((i) => i.value)) }),
        person.standard ? null : el("button", { type: "button", class: "btn btn-ghost btn-sm", text: t("permissions.reset"), onclick: () => save(null) })));
  }

  await load();
}
