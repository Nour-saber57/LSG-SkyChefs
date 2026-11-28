// Employee directory and account management (HR only).

import {
  alertBox, confirmDialog, drawer, el, emptyState, errorState, field, fill, formatDateTime, get, input, loading, modal,
  onSubmit, pager, param, patch, post, query, searchBox, section, select, setParam, toast,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

export async function render({ main, me }) {
  let departments = await get("/api/v1/admin/departments");
  const deptOptions = (includeNone = true) => [
    ...(includeNone ? [["", t("employees.noDepartment")]] : []),
    ...departments.filter((d) => d.active).map((d) => [d.id, d.name]),
  ];

  const search = searchBox(t("employees.searchPlaceholder"));
  const department = select([["", t("employees.allDepartments")], ["0", t("employees.noDepartment")], ...departments.map((d) => [d.id, d.name])], "",
    { "aria-label": t("employees.department") });
  const role = select([["", t("common.all")], ["user", t("roles.user")], ["admin", t("roles.admin")]], "", { "aria-label": t("employees.role") });
  const status = select([["", t("common.all")], ["active", t("employees.active")], ["inactive", t("employees.inactive")],
    ["pending_contact", t("employees.pendingContact")], ["must_change_password", t("employees.mustChange")]], "", { "aria-label": t("employees.status") });
  const more = el("div", { class: "more-filters", hidden: true }, el("div", { class: "form-row" },
    field(t("employees.role"), role), field(t("employees.status"), status)));
  const moreButton = el("button", { type: "button", class: "btn btn-ghost", "aria-expanded": "false", text: t("admin.moreFilters"),
    onclick: () => { more.hidden = !more.hidden; moreButton.setAttribute("aria-expanded", String(!more.hidden)); } });
  const results = el("div");
  let page = 1;

  async function load(p = page) {
    page = p;
    fill(results, loading());
    try {
      const data = await get("/api/v1/admin/employees" + query({ q: search.input.value.trim(), department_id: department.value,
        role: role.value, status: status.value, page, page_size: 25 }));
      fill(results, data.items.length ? el("ul", { class: "rows" }, data.items.map((e) => el("li", {},
        el("span", { class: "avatar", "aria-hidden": "true", text: e.name.charAt(0) }),
        el("div", { class: "row-main" },
          el("button", { type: "button", class: "btn-link row-title", text: e.name, onclick: () => open(e.id) }),
          el("span", { class: "row-sub" }, el("span", { class: "ltr", text: e.employee_number.toUpperCase() }),
            ` · ${[e.department?.name, e.job_title].filter(Boolean).join(" · ") || t("employees.noDepartment")}`)),
        el("div", { class: "row-end" },
          e.role === "admin" ? el("span", { class: "badge plain", text: t("roles.admin") }) : null,
          e.pending_email || e.pending_phone ? el("span", { class: "badge status-pending", text: t("employees.pendingContact") }) : null,
          e.active ? null : el("span", { class: "badge status-cancelled", text: t("employees.inactive") })))))
        : emptyState(), pager(data, load));
    } catch (error) {
      fill(results, errorState(error, () => load()));
    }
  }

  function showTemporary(password) {
    const copy = el("button", { type: "button", class: "btn btn-secondary", text: t("employees.copy"), onclick: async () => {
      try { await navigator.clipboard.writeText(password); toast(t("employees.copied")); } catch { /* select manually */ }
    } });
    modal({ title: t("employees.tempTitle"), body: [el("p", { text: t("employees.tempBody") }),
      el("p", { class: "temp-password", dir: "ltr", text: password })], actions: [copy] });
  }

  function employeeForm(employee) {
    const number = input({ name: "employee_number", maxLength: 50, value: employee?.employee_number?.toUpperCase() || "", dir: "ltr", autocomplete: "off" });
    const form = el("form", { class: "form" },
      el("div", { class: "form-row" },
        field(t("employees.number"), number, { required: true }),
        field(t("common.name"), input({ name: "name", maxLength: 150, value: employee?.name || "" }), { required: true })),
      el("div", { class: "form-row" },
        field(t("employees.email"), input({ type: "email", name: "email", maxLength: 254, value: employee?.email || "", dir: "ltr" })),
        field(t("employees.phone"), input({ type: "tel", name: "phone", maxLength: 30, value: employee?.phone || "", dir: "ltr" }))),
      el("div", { class: "form-row" },
        field(t("employees.department"), select(deptOptions(), employee?.department?.id ?? "", { name: "department_id" })),
        field(t("employees.jobTitle"), input({ name: "job_title", maxLength: 150, value: employee?.job_title || "" }))),
      field(t("employees.role"), select([["user", t("roles.user")], ["admin", t("roles.admin")]], employee?.role || "user",
        { name: "role", disabled: employee?.id === me.id })));
    if (!employee) {
      const manual = input({ type: "password", name: "password", minLength: 8, maxLength: 1024, autocomplete: "new-password" });
      const manualField = field(t("employees.manual"), manual, { hint: t("employees.manualHint") });
      manualField.hidden = true;
      form.append(el("fieldset", { class: "choice" }, el("legend", { text: t("employees.passwordMode") }),
        ["generate", "manual"].map((mode) => el("label", { class: "radio" },
          el("input", { type: "radio", name: "password_mode", value: mode, checked: mode === "generate",
            onchange: () => { manualField.hidden = mode !== "manual"; manual.required = mode === "manual"; } }),
          el("span", { text: t(`employees.${mode}`) })))), manualField);
    }
    form.append(el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.save") })));
    return form;
  }

  function payload(data, creating) {
    const body = {
      employee_number: data.get("employee_number").trim(), name: data.get("name").trim(),
      email: data.get("email").trim() || (creating ? null : ""), phone: data.get("phone").trim() || (creating ? null : ""),
      job_title: data.get("job_title").trim() || (creating ? null : ""),
    };
    if (data.get("role")) body.role = data.get("role");
    const dept = data.get("department_id");
    body.department_id = dept ? Number(dept) : creating ? null : 0;
    if (creating) {
      body.password_mode = data.get("password_mode");
      if (body.password_mode === "manual") body.password = data.get("password");
    }
    return body;
  }

  function openCreate() {
    const form = employeeForm(null);
    const handle = modal({ title: t("employees.add"), body: form, wide: true });
    onSubmit(form, async (data) => {
      const created = await post("/api/v1/admin/employees", payload(data, true));
      handle.close();
      toast(t("employees.created"));
      if (created.temporary_password) showTemporary(created.temporary_password);
      await load(1);
    });
  }

  async function open(id) {
    const panel = drawer(() => setParam("id", null));
    fill(panel.body, loading());
    setParam("id", id);
    const draw = async () => {
      const e = await get(`/api/v1/admin/employees/${id}`);
      panel.setHead(e.name, el("span", { class: "ltr", text: e.employee_number.toUpperCase() }), t(`roles.${e.role}`),
        el("span", { class: `badge ${e.active ? "status-approved" : "status-cancelled"}`, text: t(e.active ? "employees.active" : "employees.inactive") }));
      const form = employeeForm(e);
      onSubmit(form, async (data) => {
        await patch(`/api/v1/admin/employees/${id}`, payload(data, false));
        toast(t("common.saved"));
        await Promise.all([load(), draw()]);
      });
      const action = (labelKey, path, confirmKey, danger = false, after = null) => el("button", {
        type: "button", class: `btn btn-sm ${danger ? "btn-danger-outline" : "btn-secondary"}`, text: t(labelKey), onclick: async () => {
          if (confirmKey && !(await confirmDialog({ title: t(labelKey), message: t(confirmKey, { name: e.name }), confirmLabel: t(labelKey), danger }))) return;
          try {
            const result = await post(path, path.endsWith("reset-password") ? { mode: "generate" } : undefined);
            toast(t("common.saved"));
            if (after) after(result);
            await Promise.all([load(), draw()]);
          } catch (error) { toast(error.message, "error"); }
        } });
      fill(panel.body,
        e.pending_email || e.pending_phone ? section(t("employees.proposed"),
          el("dl", { class: "details" },
            e.pending_email ? [el("dt", { text: t("employees.email") }), el("dd", { class: "ltr", text: e.pending_email })] : null,
            e.pending_phone ? [el("dt", { text: t("employees.phone") }), el("dd", { class: "ltr", text: e.pending_phone })] : null),
          el("div", { class: "form-actions" },
            action("employees.approve", `/api/v1/admin/employees/${id}/contact/approve`),
            action("employees.reject", `/api/v1/admin/employees/${id}/contact/reject`, null, true))) : null,
        section(t("employees.profile"), form),
        section(t("employees.security"),
          el("p", { class: "muted small", text: [`${t("employees.lastLogin")}: ${e.last_login_at ? formatDateTime(e.last_login_at) : t("employees.never")}`,
            `${t("employees.sessions")}: ${e.active_sessions}`, e.must_change_password ? t("employees.mustChange") : null].filter(Boolean).join(" · ") }),
          el("div", { class: "form-actions" },
            action("employees.resetPassword", `/api/v1/admin/employees/${id}/reset-password`, "employees.confirmReset", false, (r) => showTemporary(r.temporary_password)),
            action("employees.revoke", `/api/v1/admin/employees/${id}/revoke-sessions`, "employees.confirmRevoke"),
            e.id === me.id ? null : e.active
              ? action("employees.deactivate", `/api/v1/admin/employees/${id}/deactivate`, "employees.confirmDeactivate", true)
              : action("employees.activate", `/api/v1/admin/employees/${id}/activate`))));
    };
    try { await draw(); } catch (error) { fill(panel.body, alertBox(error.message, "error")); }
  }

  let typing;
  search.input.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => load(1), 350); });
  [department, role, status].forEach((c) => c.addEventListener("change", () => load(1)));
  fill(main, pageHeader(t("employees.title"), null, el("button", { type: "button", class: "btn btn-primary", text: t("employees.add"), onclick: openCreate })),
    el("div", { class: "toolbar" }, search.node, department, moreButton, more),
    el("section", { class: "card" }, results));
  await load(1);
  if (param("id")) await open(Number(param("id")));
}
