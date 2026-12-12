import { card, el, emptyState, field, fill, formatDay, formatNumber, get, input, loading, query, table } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

// Workflow order. Only statuses that occur in the report get a column, so the
// table stays readable as services with their own statuses are added.
const STATUSES = ["pending", "under_review", "awaiting_clarification", "responded", "approved", "ready_for_collection",
  "accepted", "rejected", "resolved", "completed", "collected", "cancelled"];

const withinTarget = (c) => (c.within_target_percent === null || c.within_target_percent === undefined ? "—"
  : `${formatNumber(c.within_target_percent)}% (${formatNumber(c.closed_within_target)}/${formatNumber(c.closed_with_target)})`);

export async function render({ main, me }) {
  const training = (me.permissions || []).includes("training");
  const from = input({ type: "date", name: "date_from" });
  const to = input({ type: "date", name: "date_to" });
  const exportLink = el("a", { class: "btn btn-secondary", href: "/api/v1/admin/reports/requests.csv", download: "", text: t("reports.export") });
  const body = el("div");
  const form = el("form", { class: "filters" }, field(t("reports.from"), from), field(t("reports.to"), to),
    el("div", { class: "filter-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.apply") }), exportLink));

  async function load() {
    fill(body, loading());
    const params = query({ date_from: from.value, date_to: to.value });
    exportLink.href = `/api/v1/admin/reports/requests.csv${params}`;
    const [report, courses] = await Promise.all([get(`/api/v1/admin/reports/requests${params}`),
      training ? get("/api/v1/admin/reports/courses") : Promise.resolve(null)]);
    const used = STATUSES.filter((s) => s === "pending" || report.categories.some((c) => c.by_status[s]));
    fill(body,
      card(t("reports.byCategory"), el("p", { class: "hint", text: t("reports.withinHint") }),
        table([t("requests.service"), ...used.map((s) => t(`status.${s}`)), t("dashboard.allTime"), t("reports.late"), t("reports.within"), t("reports.avg")],
        report.categories.map((c) => el("tr", {}, el("td", { class: "strong", text: c.label }),
          used.map((s) => el("td", { text: formatNumber(c.by_status[s] || 0) })),
          el("td", { class: "strong", text: formatNumber(c.total) }), el("td", { text: formatNumber(c.late) }),
          el("td", { text: withinTarget(c) }),
          el("td", { text: c.average_processing_hours === null ? "—" : t("dashboard.hours", { value: formatNumber(c.average_processing_hours) }) }))))),
      el("div", { class: "grid-2" },
        card(t("reports.decisions"), report.decisions_by_admin.length ? table([t("common.name"), t("dashboard.allTime")],
          report.decisions_by_admin.map((d) => el("tr", {}, el("td", { text: d.name }), el("td", { text: formatNumber(d.count) })))) : emptyState()),
        courses === null ? null : card(t("reports.courses"), courses.length ? table([t("courses.name"), t("courses.start"), t("dashboard.assigned"), t("dashboard.accepted"), t("dashboard.declined"), t("dashboard.noResponse")],
          courses.map((c) => el("tr", {}, el("td", {}, el("a", { href: `/admin/courses?id=${c.id}`, text: c.title })), el("td", { text: formatDay(c.start_date) }),
            el("td", { text: c.assigned }), el("td", { text: c.accepted }), el("td", { text: c.declined }), el("td", { text: c.no_response })))) : emptyState())));
  }
  form.addEventListener("submit", (e) => { e.preventDefault(); load(); });
  fill(main, pageHeader(t("reports.title")), card(null, form), body);
  await load();
}
