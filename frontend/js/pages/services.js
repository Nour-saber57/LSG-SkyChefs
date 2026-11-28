// HR services: one form per service. Requests are refused on non-working
// days (the server enforces this too); the form explains when it reopens.

import { alertBox, card, el, field, filePicker, fill, formatDay, get, icon, input, onSubmit, post, textarea, uploadFiles } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

const SERVICES = {
  "/hr-services/salary": { key: "salary", endpoint: "/api/v1/hr/services/salary/messages" },
  "/hr-services/hr-letter": { key: "hr_letter", endpoint: "/api/v1/hr/services/hr-letter/requests" },
  "/hr-services/holidays": { key: "holiday", endpoint: "/api/v1/hr/services/holidays/requests" },
};

const HUB = [
  ["/hr-services/salary", "salary", "briefcase"],
  ["/hr-services/hr-letter", "hr_letter", "file"],
  ["/hr-services/holidays", "holiday", "calendar"],
  ["/hr-services/insurance", "insurance", "shield"],
];

export async function render({ main }) {
  const path = location.pathname;
  const today = await get("/api/v1/calendar/today");
  const closedNotice = today.requests_open ? null
    : alertBox(t("services.closed", { day: today.next_working_day_name, date: formatDay(today.next_working_day) }), "warning");

  if (path === "/hr-services") {
    fill(main, pageHeader(t("nav.services"), t("services.intro")), closedNotice,
      el("div", { class: "tiles" }, HUB.map(([href, key, name]) => el("a", { class: "tile", href },
        el("span", { class: "tile-icon" }, icon(name)),
        el("strong", { text: t(`services.${key}.title`) }),
        el("span", { class: "muted", text: t(`services.${key}.desc`) })))));
    return;
  }
  if (path === "/hr-services/insurance") {
    fill(main, pageHeader(t("nav.insurance"), t("services.insuranceHub")), closedNotice,
        el("div", { class: "grid-2" },
        serviceForm("insurance", "/api/v1/hr/services/insurance/requests", today.requests_open),
        serviceForm("insurance_change", "/api/v1/hr/services/insurance/changes", today.requests_open)));
    return;
  }
  const service = SERVICES[path];
  fill(main, pageHeader(t(`services.${service.key}.title`), t(`services.${service.key}.desc`)), closedNotice,
    serviceForm(service.key, service.endpoint, today.requests_open));
}

function serviceForm(key, endpoint, open) {
  const form = el("form", { class: "form", novalidate: false });
  const controls = [];
  if (key === "holiday") {
    // No minimum date: whether past dates are allowed is not yet company policy.
    const start = input({ type: "date", name: "start_date" });
    const end = input({ type: "date", name: "end_date" });
    const duration = el("p", { class: "muted", "aria-live": "polite" });
    const update = () => {
      end.min = start.value || "";
      if (start.value && end.value && end.value >= start.value) {
        const days = Math.round((new Date(end.value) - new Date(start.value)) / 86400000) + 1;
        duration.textContent = t("services.holiday.days", { days });
      } else duration.textContent = "";
    };
    start.addEventListener("change", update);
    end.addEventListener("change", update);
    controls.push(el("div", { class: "form-row" },
      field(t("services.holiday.start"), start, { required: true }),
      field(t("services.holiday.end"), end, { required: true })), duration,
      field(t("services.holiday.reason"), textarea({ name: "reason", maxLength: 3000, rows: 4 }), { required: true }));
  } else {
    if (key === "insurance") {
      controls.push(field(t("services.insurance.code"), input({ name: "employee_code", maxLength: 50, inputMode: "numeric" }),
        { hint: t("services.insurance.codeHint") }));
    }
    controls.push(field(t(`services.${key}.label`),
      textarea({ name: "message", maxLength: 3000, rows: 6, placeholder: t(`services.${key}.placeholder`) === `services.${key}.placeholder` ? "" : t(`services.${key}.placeholder`) }),
      { required: true }));
  }
  const files = filePicker();
  controls.push(el("details", { class: "more" }, el("summary", { text: `${t("services.attachments")} ${t("common.optional")}` }),
    field(t("services.attachments"), files, { hint: t("common.fileHint") })));
  const submit = el("button", { type: "submit", class: "btn btn-primary", disabled: !open, text: t("common.submit") });
  fill(form, controls, el("div", { class: "form-actions" }, submit));

  const container = card(key.startsWith("insurance") ? t(`services.${key}.title`) : null, form);
  if (!key.startsWith("insurance")) container.classList.add("form-card");
  onSubmit(form, async (data, message) => {
    const payload = key === "holiday"
      ? { start_date: data.get("start_date"), end_date: data.get("end_date"), reason: data.get("reason").trim() }
      : { message: data.get("message").trim(), ...(key === "insurance" ? { employee_code: data.get("employee_code").trim() || null } : {}) };
    const result = await post(endpoint, payload);
    const failures = await uploadFiles(`/api/v1/requests/${result.id}/documents`, [...files.files]);
    fill(container, success(result, failures, () => location.reload()));
  });
  return container;
}

function success(result, failures, again) {
  return el("div", { class: "success-panel", role: "status" },
    el("div", { class: "success-icon", "aria-hidden": "true", text: "✓" }),
    el("h2", { text: t("services.submitted") }),
    el("p", {}, t("services.reference"), " ", el("strong", { class: "reference", text: result.reference })),
    el("p", { class: "muted", text: result.confirmation }),
    failures.map((f) => alertBox(t("services.uploadFailed", { name: f.name, error: f.error }), "warning")),
    el("div", { class: "form-actions" },
      el("a", { class: "btn btn-primary", href: result.track_url, text: t("services.track") }),
      el("button", { type: "button", class: "btn btn-secondary", text: t("services.another"), onclick: again })));
}
