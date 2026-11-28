// HR-editable business policies. Provisional values are flagged until the
// company confirms them.

import { card, el, field, fill, get, input, onSubmit, put, textarea, toast } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

const CATEGORIES = ["salary", "hr_letter", "holiday", "insurance", "insurance_change"];
const TYPES = ["pdf", "doc", "docx", "jpg", "jpeg", "png", "webp"];
// Python weekday numbers, displayed from Sunday.
const WEEK = [6, 0, 1, 2, 3, 4, 5];

const numbers = (text) => text.split(/[,،\s]+/).filter(Boolean).map(Number).filter((n) => Number.isInteger(n));

export async function render({ main }) {
  const s = await get("/api/v1/admin/settings");
  const flag = (key) => (s[key].provisional ? el("small", { class: "badge badge-provisional", text: t("settings.provisional") }) : null);
  const weekdays = t("weekdays");

  const form = el("form", { class: "form settings-form" },
    el("h2", { class: "card-title", text: t("settings.groups.calendar") }),
    el("fieldset", { class: "choice" }, el("legend", {}, t("settings.workingDays"), " ", flag("working_days")),
      WEEK.map((d) => el("label", { class: "check" }, el("input", { type: "checkbox", name: "working_days", value: String(d), checked: s.working_days.value.includes(d) }),
        el("span", { text: weekdays[d] })))),
    el("label", { class: "check" }, el("input", { type: "checkbox", name: "block", checked: s.block_requests_on_non_working_days.value }),
      el("span", { text: t("settings.block") }), flag("block_requests_on_non_working_days")),
    field(t("settings.holidays"), textarea({ name: "holidays", rows: 3, dir: "ltr", value: s.public_holidays.value.join("\n") })),
    el("fieldset", { class: "sla" }, el("legend", {}, t("settings.sla"), " ", flag("request_sla_working_days")),
      el("div", { class: "form-row" }, CATEGORIES.map((c) => field(t(`category.${c}`),
        input({ type: "number", name: `sla_${c}`, min: 0, max: 60, value: s.request_sla_working_days.value[c] ?? 0 }))))),
    el("h2", { class: "card-title", text: t("settings.groups.reminders") }),
    el("div", { class: "form-row" },
      field(t("settings.overdueRepeat"), input({ type: "number", name: "overdue", min: 1, max: 336, value: s.overdue_reminder_repeat_hours.value })),
      field(t("settings.courseReminders"), input({ name: "course_days", dir: "ltr", value: s.course_reminder_days.value.join(", ") })),
      field(t("settings.activityReminders"), input({ name: "activity_days", dir: "ltr", value: s.activity_reminder_days.value.join(", ") }))),
    el("label", { class: "check" }, el("input", { type: "checkbox", name: "notify", checked: s.notify_on_publish.value }), el("span", { text: t("settings.notifyPublish") })),
    el("h2", { class: "card-title", text: t("settings.groups.documents") }),
    el("fieldset", { class: "choice" }, el("legend", { text: t("settings.docTypes") }),
      TYPES.map((type) => el("label", { class: "check" }, el("input", { type: "checkbox", name: "types", value: type, checked: s.document_allowed_types.value.includes(type) }),
        el("span", { dir: "ltr", text: type.toUpperCase() })))),
    field(t("settings.docSize"), input({ type: "number", name: "max_mb", min: 1, max: 50, value: s.document_max_mb.value })),
    el("h2", { class: "card-title", text: t("settings.groups.retention") }),
    el("div", { class: "form-row" },
      field(t("settings.activeDays"), input({ type: "number", name: "active_days", min: 1, max: 3650, value: s.active_request_days.value })),
      field(t("settings.passwordMin"), input({ type: "number", name: "password_min", min: 8, max: 128, value: s.password_min_length.value }))),
    el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.save") })));

  onSubmit(form, async (data) => {
    await put("/api/v1/admin/settings", {
      working_days: data.getAll("working_days").map(Number),
      block_requests_on_non_working_days: data.get("block") === "on",
      public_holidays: data.get("holidays").split(/\s+/).filter(Boolean),
      request_sla_working_days: Object.fromEntries(CATEGORIES.map((c) => [c, Number(data.get(`sla_${c}`) || 0)])),
      overdue_reminder_repeat_hours: Number(data.get("overdue")),
      course_reminder_days: numbers(data.get("course_days")),
      activity_reminder_days: numbers(data.get("activity_days")),
      notify_on_publish: data.get("notify") === "on",
      document_allowed_types: data.getAll("types"),
      document_max_mb: Number(data.get("max_mb")),
      active_request_days: Number(data.get("active_days")),
      password_min_length: Number(data.get("password_min")),
    });
    toast(t("common.saved"));
  });
  fill(main, pageHeader(t("settings.title")), card(null, form));
}
