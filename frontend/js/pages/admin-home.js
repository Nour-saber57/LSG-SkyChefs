// HR dashboard: what needs attention first; everything else one click away.
// Every figure comes from the database.

import { el, emptyState, fill, formatDateTime, formatDay, formatNumber, get, kpi, priorityBadge, section, statusBadge, table } from "../core.js";
import { label, t } from "../i18n.js";
import { pageHeader } from "../layout.js";

const CATEGORIES = ["salary", "hr_letter", "holiday", "insurance", "insurance_change"];

function progress(c) {
  const pct = (n) => (c.assigned ? (n / c.assigned) * 100 : 0);
  return el("div", {},
    el("div", { class: "progress", role: "img", "aria-label": t("courses.stats", { assigned: c.assigned, accepted: c.accepted, declined: c.declined, none: c.no_response }) },
      el("span", { class: "p-accepted", style: `width:${pct(c.accepted)}%` }),
      el("span", { class: "p-declined", style: `width:${pct(c.declined)}%` })),
    el("div", { class: "legend" },
      el("span", {}, el("i", { style: "background:#2f9461" }), `${t("dashboard.accepted")} ${c.accepted}`),
      el("span", {}, el("i", { style: "background:var(--accent)" }), `${t("dashboard.declined")} ${c.declined}`),
      el("span", {}, el("i", { style: "background:var(--border-strong)" }), `${t("dashboard.noResponse")} ${c.no_response}`)));
}

export async function render({ main }) {
  const [d, queue] = await Promise.all([
    get("/api/v1/admin/dashboard"),
    get("/api/v1/admin/requests?status=open&sort=due&page_size=6"),
  ]);
  const r = d.requests;
  const max = Math.max(1, ...r.trend.map((x) => x.count));

  fill(main,
    pageHeader(t("dashboard.title"), t("dashboard.subtitle")),
    el("div", { class: "kpis" },
      kpi(t("dashboard.open"), r.open, { href: "/admin/requests" }),
      kpi(t("dashboard.newRequests"), r.new_today, { href: "/admin/requests" }),
      kpi(t("dashboard.overdue"), r.overdue, { href: "/admin/requests?overdue=1", attention: true }),
      kpi(t("dashboard.unassigned"), r.unassigned_open, { href: "/admin/requests?assigned=unassigned" })),

    el("div", { class: "grid-main" },
      section(null,
        el("h3", { class: "card-title" }, t("dashboard.queue"), el("a", { href: "/admin/requests", text: t("dashboard.openInbox") })),
        queue.items.length ? el("ul", { class: "rows" }, queue.items.map((q) => el("li", {},
          el("div", { class: "row-main" },
            el("a", { class: "row-title", href: `/admin/requests?id=${q.id}`, text: `${q.employee.name} — ${q.subject}` }),
            el("span", { class: "row-sub" }, el("span", { class: "ltr", text: q.reference }), " · ",
              q.due_at ? formatDateTime(q.due_at) : t("dashboard.noDue"))),
          el("div", { class: "row-end" }, priorityBadge(q.priority),
            q.overdue ? el("span", { class: "badge badge-danger", text: t("admin.overdue") }) : statusBadge(q.status)))))
          : emptyState(t("dashboard.allClear"))),
      el("div", { class: "stack" },
        section(t("dashboard.byCategory"), el("ul", { class: "rows" }, CATEGORIES.map((c) => el("li", {},
          el("div", { class: "row-main" }, el("a", { class: "row-title", href: `/admin/requests?category=${c}`, text: t(`category.${c}`) })),
          el("div", { class: "row-end" }, el("strong", { text: formatNumber(r.open_by_category[c] || 0) }),
            el("span", { class: "muted small", text: t("dashboard.open") })))))),
        section(t("dashboard.coursesSoon"), d.courses.items.length
          ? el("ul", { class: "rows" }, d.courses.items.slice(0, 3).map((c) => el("li", {},
              el("div", { class: "row-main" },
                el("a", { class: "row-title", href: `/admin/courses?id=${c.id}`, text: c.title }),
                el("span", { class: "row-sub", text: formatDay(c.start_date) }),
                progress(c)))))
          : emptyState(t("dashboard.noCourses"))))),

    el("details", { class: "more" }, el("summary", { text: t("dashboard.moreStats") }),
      el("div", { class: "kpis" },
        kpi(t("dashboard.employees"), d.employees.total, { href: "/admin/employees" }),
        kpi(t("dashboard.activeEmployees"), d.employees.active),
        kpi(t("dashboard.underReview"), r.under_review),
        kpi(t("dashboard.completed"), r.completed),
        el("div", { class: "kpi" },
          el("span", { class: "kpi-value", text: r.average_processing_hours === null ? "—" : t("dashboard.hours", { value: formatNumber(r.average_processing_hours) }) }),
          el("span", { class: "kpi-label", text: t("dashboard.avgTime") }))),
      el("div", { class: "grid-2" },
        section(t("dashboard.trend"), el("div", { class: "trend", role: "img", "aria-label": t("dashboard.trend") },
          r.trend.map((x) => el("div", { class: "bar", title: `${formatDay(x.date)}: ${x.count}`, style: `--h:${Math.round((x.count / max) * 100)}%` })))),
        section(t("dashboard.workload"), r.workload.length
          ? table([t("admin.assignedTo"), t("dashboard.open")], r.workload.map((w) => el("tr", {}, el("td", { text: w.name }), el("td", { text: formatNumber(w.open) }))))
          : emptyState(t("dashboard.noWorkload")))),
      section(t("dashboard.recent"), d.recent_actions.length ? el("ul", { class: "rows" }, d.recent_actions.slice(0, 6).map((a) => el("li", {},
        el("div", { class: "row-main" },
          el("span", { class: "row-title" }, label("audit_actions", a.action), a.reference ? el("span", { class: "muted ltr", text: ` ${a.reference}` }) : null),
          el("span", { class: "row-sub", text: `${a.actor_name || t("common.system")} · ${formatDateTime(a.created_at)}` })))))
        : emptyState())));
}
