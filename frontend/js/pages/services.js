// HR services: one form per service. Requests are refused on non-working
// days (the server enforces this too); the form explains when it reopens.
// Medical certificates are accepted every day.

import { alertBox, api, card, el, field, filePicker, fill, formatDay, get, icon, input, onSubmit, post, textarea, todayInCairo, uploadFiles } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

const SERVICES = {
  "/hr-services/salary": { key: "salary", endpoint: "/api/v1/hr/services/salary/messages" },
  "/hr-services/hr-letter": { key: "hr_letter", endpoint: "/api/v1/hr/services/hr-letter/requests" },
  "/hr-services/holidays": { key: "holiday", endpoint: "/api/v1/hr/services/holidays/requests" },
  "/hr-services/salary-certificate": { key: "salary_certificate", endpoint: "/api/v1/hr/services/salary-certificate/requests" },
  "/hr-services/embassy-letter": { key: "embassy_letter", endpoint: "/api/v1/hr/services/embassy-letter/requests" },
  "/hr-services/medical-certificate": { key: "medical_certificate", endpoint: "/api/v1/hr/services/medical-certificate/requests", alwaysOpen: true },
};

const HUB = [
  ["/hr-services/salary-certificate", "salary_certificate", "file"],
  ["/hr-services/salary", "salary", "briefcase"],
  ["/hr-services/hr-letter", "hr_letter", "file"],
  ["/hr-services/embassy-letter", "embassy_letter", "file"],
  ["/hr-services/holidays", "holiday", "calendar"],
  ["/hr-services/insurance", "insurance", "shield"],
  ["/hr-services/medical-certificate", "medical_certificate", "shield"],
];

export async function render({ main, me }) {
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
        serviceForm("insurance_letter", "/api/v1/hr/services/insurance-letter/requests", today.requests_open, me),
        serviceForm("job_title_letter", "/api/v1/hr/services/job-title-letter/requests", today.requests_open, me),
        serviceForm("insurance", "/api/v1/hr/services/insurance/requests", today.requests_open, me),
        serviceForm("insurance_change", "/api/v1/hr/services/insurance/changes", today.requests_open, me)));
    return;
  }
  const service = SERVICES[path];
  fill(main, pageHeader(t(`services.${service.key}.title`), t(`services.${service.key}.desc`)),
    service.alwaysOpen ? alertBox(t("services.medical_certificate.privacy"), "info") : closedNotice,
    serviceForm(service.key, service.endpoint, service.alwaysOpen || today.requests_open, me));
}

// Fields per service; `payload(data)` builds what the API expects.
function documentServiceControls(key, me) {
  if (key === "salary_certificate") {
    return { controls: [field(t("services.salary_certificate.purpose"), input({ name: "purpose", maxLength: 200 }), { hint: t("services.salary_certificate.purposeHint") })],
      payload: (data) => ({ purpose: data.get("purpose").trim() }) };
  }
  if (key === "embassy_letter") {
    const date = input({ type: "date", name: "appointment_date", required: true, min: todayInCairo() });
    const time = input({ type: "time", name: "appointment_time", required: true, step: 60 });
    return {
      controls: [
        field(t("services.embassy_letter.embassy"), input({ name: "embassy", maxLength: 150, minLength: 2, required: true }), { required: true }),
        el("div", { class: "form-row" },
          field(t("services.embassy_letter.date"), date, { required: true }),
          field(t("services.embassy_letter.time"), time, { required: true })),
        field(t("services.embassy_letter.purpose"), input({ name: "purpose", maxLength: 200 })),
        field(t("services.embassy_letter.notes"), textarea({ name: "message", maxLength: 1000, rows: 3 })),
      ],
      payload: (data) => ({ embassy: data.get("embassy").trim(), appointment_date: data.get("appointment_date"),
        appointment_time: data.get("appointment_time").slice(0, 5), purpose: data.get("purpose").trim(), message: data.get("message").trim() }),
    };
  }
  if (key === "insurance_letter") {
    return {
      controls: [
        el("dl", { class: "details" }, el("dt", { text: t("services.insurance_letter.number") }), el("dd", { class: "ltr", text: (me.identity || "").toUpperCase() })),
        el("p", { class: "muted small", text: t("services.insurance_letter.numberHint") }),
        field(t("services.insurance_letter.notes"), textarea({ name: "message", maxLength: 1000, rows: 3 })),
      ],
      payload: (data) => ({ message: data.get("message").trim() }),
    };
  }
  if (key === "job_title_letter") {
    return { controls: [el("p", { class: "muted", text: t("services.job_title_letter.explain") })], payload: () => ({}), noFiles: true };
  }
  return null;
}

function medicalForm(endpoint, open) {
  const form = el("form", { class: "form" });
  const files = filePicker("files");
  files.required = true;
  const start = input({ type: "date", name: "absence_start" });
  const end = input({ type: "date", name: "absence_end" });
  start.addEventListener("change", () => { end.min = start.value || ""; });
  fill(form,
    field(t("services.medical_certificate.file"), files, { required: true, hint: t("common.fileHint") }),
    el("div", { class: "form-row" },
      field(`${t("services.medical_certificate.from")} ${t("common.optional")}`, start),
      field(`${t("services.medical_certificate.to")} ${t("common.optional")}`, end)),
    field(`${t("services.medical_certificate.notes")} ${t("common.optional")}`, textarea({ name: "notes", maxLength: 1000, rows: 3 }),
      { hint: t("services.medical_certificate.notesHint") }),
    el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary", disabled: !open, text: t("common.submit") })));
  const container = card(null, form);
  container.classList.add("form-card");
  onSubmit(form, async (data) => {
    // One request: the certificate and its files are saved together or not at all.
    const result = await api(endpoint, { method: "POST", body: data });
    fill(container, success(result, [], () => location.reload()));
  });
  return container;
}

function serviceForm(key, endpoint, open, me) {
  if (key === "medical_certificate") return medicalForm(endpoint, open);
  const form = el("form", { class: "form", novalidate: false });
  const controls = [];
  const special = documentServiceControls(key, me);
  if (special) {
    controls.push(...special.controls);
  } else if (key === "holiday") {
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
  if (!special?.noFiles && key !== "salary_certificate") {
    controls.push(el("details", { class: "more", open: key === "embassy_letter" }, el("summary", { text: `${t("services.attachments")} ${t("common.optional")}` }),
      field(t("services.attachments"), files, { hint: key === "embassy_letter" ? t("services.embassy_letter.filesHint") : t("common.fileHint") })));
  }
  const submit = el("button", { type: "submit", class: "btn btn-primary", disabled: !open,
    text: key === "job_title_letter" ? t("services.job_title_letter.button") : t("common.submit") });
  fill(form, controls, el("div", { class: "form-actions" }, submit));

  const grouped = key.startsWith("insurance") || key === "job_title_letter";
  const container = card(grouped ? t(`services.${key}.title`) : null, form);
  if (!grouped) container.classList.add("form-card");
  onSubmit(form, async (data, message) => {
    const payload = special ? special.payload(data) : key === "holiday"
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
