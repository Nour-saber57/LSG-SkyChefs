import { card, el, emptyState, fill, formatDateTime, formatDay, get, icon, stat } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

const QUICK = [
  ["/hr-services/salary", "nav.salary", "briefcase"],
  ["/hr-services/hr-letter", "nav.letters", "file"],
  ["/hr-services/holidays", "nav.holidays", "calendar"],
  ["/hr-services/insurance", "nav.insurance", "shield"],
  ["/requests", "nav.myRequests", "inbox"],
  ["/courses", "nav.courses", "book"],
];

export async function render({ main }) {
  const data = await get("/api/v1/dashboard");
  fill(main,
    pageHeader(t("home.welcome", { name: data.name }), [t("home.subtitle"), data.department].filter(Boolean).join(" · ")),
    el("div", { class: "stat-grid" },
      stat(t("home.open"), data.requests.open, null, "tone-warning"),
      stat(t("home.completed"), data.requests.completed, null, "tone-success"),
      stat(t("home.total"), data.requests.total),
      stat(t("home.unread"), data.unread_notifications, null, "tone-info")),
    card(t("home.quick"), el("div", { class: "quick-grid" }, QUICK.map(([href, label, name]) =>
      el("a", { class: "quick-link", href }, icon(name), el("span", { text: t(label) }))))),
    el("div", { class: "grid-2" },
      card(t("home.responses"), data.recent_responses.length
        ? el("ul", { class: "feed" }, data.recent_responses.map((item) => el("li", {},
            el("a", { href: `/requests?id=${item.request_id}`, class: "strong", text: item.reference }),
            el("span", { class: "muted", text: " · " + (item.kind === "status_changed" ? item.status_label
              : item.kind === "document_added" ? t("home.documentAdded") : t("requests.event.reply")) }),
            item.body && item.kind !== "document_added" ? el("p", { class: "clamp", text: item.body }) : null,
            el("time", { class: "muted small", text: formatDateTime(item.created_at) }))))
        : emptyState(t("home.noResponses"))),
      el("div", { class: "stack" },
        card(t("home.upcomingCourses"), data.upcoming_courses.length
          ? el("ul", { class: "feed" }, data.upcoming_courses.map((c) => el("li", {},
              el("a", { href: `/courses?id=${c.id}`, class: "strong", text: c.title }),
              el("p", { class: "muted small", text: `${formatDay(c.start_date)} · ${c.location}` }))))
          : emptyState(t("home.noCourses"))),
        card(t("home.upcomingActivities"), data.upcoming_activities.length
          ? el("ul", { class: "feed" }, data.upcoming_activities.map((a) => el("li", {},
              el("a", { href: `/activities?id=${a.id}`, class: "strong", text: a.title }),
              el("p", { class: "muted small", text: `${formatDay(a.start_date)} · ${a.location}` }))))
          : emptyState(t("home.noActivities"))))));
}
