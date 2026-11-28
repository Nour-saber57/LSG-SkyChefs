// Audience picker: everyone, or selected departments and/or employees.

import { el, fill, get, input } from "./core.js";
import { t } from "./i18n.js";

let cache = null;

async function sources() {
  if (!cache) {
    cache = Promise.all([get("/api/v1/admin/departments?include_inactive=false"), get("/api/v1/admin/activities/recipients")]);
  }
  return cache;
}

export async function audiencePicker(initial = { audience: "all", employee_ids: [], department_ids: [] }) {
  const [departments, employees] = await sources();
  const chosenEmployees = new Set(initial.employee_ids || []);
  const chosenDepartments = new Set(initial.department_ids || []);
  const name = `audience-${Math.random().toString(36).slice(2, 8)}`;
  const radios = ["all", "selected"].map((value) => el("label", { class: "radio" },
    el("input", { type: "radio", name, value, checked: (initial.audience || "all") === value, onchange: toggle }),
    el("span", { text: t(`audience.${value}`) })));
  const count = el("p", { class: "muted small", "aria-live": "polite" });
  const updateCount = () => { count.textContent = t("audience.selectedCount", { count: chosenEmployees.size + chosenDepartments.size }); };

  const departmentBoxes = el("div", { class: "check-grid" }, departments.map((d) => el("label", { class: "check" },
    el("input", { type: "checkbox", checked: chosenDepartments.has(d.id), onchange: (e) => {
      if (e.target.checked) chosenDepartments.add(d.id); else chosenDepartments.delete(d.id);
      updateCount();
    } }), el("span", { text: `${d.name} (${d.employee_count})` }))));

  const filter = input({ type: "search", placeholder: t("audience.filter"), "aria-label": t("audience.filter") });
  const employeeList = el("div", { class: "check-list" });
  const drawEmployees = () => {
    const term = filter.value.trim().toLowerCase();
    fill(employeeList, employees
      .filter((e) => !term || e.name.toLowerCase().includes(term) || e.identity.includes(term) || (e.department || "").includes(term))
      .slice(0, 200)
      .map((e) => el("label", { class: "check" },
        el("input", { type: "checkbox", checked: chosenEmployees.has(e.id), onchange: (ev) => {
          if (ev.target.checked) chosenEmployees.add(e.id); else chosenEmployees.delete(e.id);
          updateCount();
        } }),
        el("span", { text: `${e.name} · ${e.identity.toUpperCase()}${e.department ? ` · ${e.department}` : ""}` }))));
  };
  filter.addEventListener("input", drawEmployees);
  drawEmployees();
  updateCount();

  const selectedArea = el("div", { class: "audience-selected" },
    el("h4", { text: t("audience.departments") }), departmentBoxes,
    el("h4", { text: t("audience.employees") }), filter, employeeList, count);

  function toggle() {
    selectedArea.hidden = value().audience !== "selected";
  }

  function value() {
    const audience = radios.find((r) => r.querySelector("input").checked)?.querySelector("input").value || "all";
    return { audience, employee_ids: [...chosenEmployees], department_ids: [...chosenDepartments] };
  }

  const node = el("fieldset", { class: "audience" }, el("legend", { text: t("audience.label") }),
    el("div", { class: "choice" }, radios), selectedArea);
  toggle();
  return { node, value };
}

export function audienceSummary(item) {
  if (item.audience === "all") return t("audience.summaryAll");
  return [...item.targets.departments.map((d) => d.name), ...item.targets.employees.map((e) => e.name)].join("، ");
}
