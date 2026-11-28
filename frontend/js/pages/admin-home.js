// HR monitoring dashboard. Every figure comes from /api/v1/admin/dashboard.

import { card, el, emptyState, fill, formatDateTime, formatDay, formatNumber, get, stat, table } from "../core.js";
import { label, t } from "../i18n.js";
import { pageHeader } from "../layout.js";

const CATEGORIES = ["salary", "hr_letter", "holiday", "insurance", "insurance_change"];

export async function render({ main }) {
  const d = await get("/api/v1/admin/dashboard");
  const r = d.requests;
  const max = Math.max(1, ...r.trend.map((x) => x.count));
  const total = r.trend.reduce((a, x) => a + x.count, 0);

  fill(main,
    pageHeader(t("dashboard.title")),
    el("div", { class: "stat-grid" },
      stat(t("dashboard.employees"), d.employees.total),
      stat(t("dashboard.activeEmployees"), d.employees.active, null, "tone-success"),
      stat(t("dashboard.newRequests"), r.new_today, null, "tone-info"),
      stat(t("dashboard.pending"), r.pending, null, "tone-warning"),
      stat(t("dashboard.underReview"), r.under_review),
      stat(t("dashboard.completed"), r.completed, null, "tone-success"),
      el("a", { href: "/admin/requests?overdue=1", class: "stat-link" }, stat(t("dashboard.overdue"), r.overdue, t("dashboard.overdueHint"), r.overdue ? "tone-danger" : "")),
      el("a", { href: "/admin/requests?assigned=unassigned", class: "stat-link" }, stat(t("dashboard.unassigned"), r.unassigned_open)),
      el("div", { class: "stat" },
        el("span", { class: "stat-value", text: r.average_processing_hours === null ? "—" : t("dashboard.hours", { value: formatNumber(r.average_processing_hours) }) }),
        el("span", { class: "stat-label", text: t("dashboard.avgTime") }), el("span", { class: "stat-hint", text: t("dashboard.avgHint") }))),
    el("div", { class: "grid-2" },
      card(t("dashboard.byCategory"), table([t("requests.service"), t("dashboard.open"), t("dashboard.allTime")],
        CATEGORIES.map((c) => el("tr", {},
          el("td", {}, el("a", { href: `/admin/requests?category=${c}`, text: t(`category.${c}`) })),
          el("td", { text: formatNumber(r.open_by_category[c] || 0) }),
          el("td", { text: formatNumber(r.by_category[c] || 0) }))))),
      card(t("dashboard.workload"), r.workload.length
        ? table([t("admin.assignedTo"), t("dashboard.open")], r.workload.map((w) => el("tr", {},
            el("td", { text: w.name }), el("td", { text: formatNumber(w.open) }))))
        : emptyState(t("dashboard.noWorkload")))),
    card(t("dashboard.trend"), el("div", { class: "trend", role: "img", "aria-label": `${t("dashboard.trend")}: ${formatNumber(total)}` },
      r.trend.map((x) => el("div", { class: "bar", title: `${formatDay(x.date)}: ${x.count}`, style: `--h:${Math.round((x.count / max) * 100)}%` })))),
    card(t("dashboard.courses"),
      el("div", { class: "stat-grid compact" },
        stat(t("dashboard.assigned"), d.courses.assigned), stat(t("dashboard.accepted"), d.courses.accepted, null, "tone-success"),
        stat(t("dashboard.declined"), d.courses.declined, null, "tone-warning"), stat(t("dashboard.noResponse"), d.courses.no_response, null, "tone-danger")),
      d.courses.items.length ? table([t("courses.name"), t("courses.start"), t("dashboard.assigned"), t("dashboard.accepted"), t("dashboard.declined"), t("dashboard.noResponse")],
        d.courses.items.map((c) => el("tr", {},
          el("td", {}, el("a", { href: `/admin/courses?id=${c.id}`, text: c.title })), el("td", { text: formatDay(c.start_date) }),
          el("td", { text: c.assigned }), el("td", { text: c.accepted }), el("td", { text: c.declined }), el("td", { text: c.no_response }))))
        : emptyState(t("dashboard.noCourses"))),
    card(t("dashboard.recent"), d.recent_actions.length ? el("ul", { class: "feed" }, d.recent_actions.map((a) => el("li", {},
      el("strong", { text: label("audit_actions", a.action) }), a.reference ? el("span", { class: "muted", text: ` · ${a.reference}` }) : null,
      el("p", { class: "muted small", text: `${a.actor_name || t("common.system")} · ${formatDateTime(a.created_at)}` })))) : emptyState()));
}
