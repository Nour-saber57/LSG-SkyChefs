// Employee home. Reads top to bottom:
// 1. Banner: greeting, whether requests can be submitted today, three counts.
// 2. "What do you need today?" service tiles (the main task).
// 3. A parcel-style tracker for the most recent open request, other open
//    requests and the latest HR reply.
// 4. Courses and activities coming up.

import { countUp, dateChip, el, emptyState, formatDateTime, formatDay, get, icon, statusBadge } from "../core.js";
import { t } from "../i18n.js";

const SERVICES = [
  ["/hr-services/salary", "salary", "briefcase"],
  ["/hr-services/hr-letter", "hr_letter", "file"],
  ["/hr-services/holidays", "holiday", "calendar"],
  ["/hr-services/insurance", "insurance", "shield"],
];

// Steps a request goes through, per workflow (see backend/hr_requests/workflow.py).
const STEPS = {
  inquiry: ["submitted", "review", "answered", "resolved"],
  approval: ["submitted", "review", "decided", "completed"],
};
// Index of the step the request is currently waiting on.
const CURRENT = { pending: 1, under_review: 1, responded: 3, approved: 3 };

function tracker(request) {
  const steps = STEPS[request.category === "salary" ? "inquiry" : "approval"];
  const current = CURRENT[request.status] ?? steps.length;
  return el("ol", { class: "tracker", "aria-label": t("home.trackTitle") }, steps.map((step, i) => {
    const state = i < current ? "done" : i === current ? "current" : "";
    return el("li", { class: state, "aria-current": state === "current" ? "step" : null },
      el("span", { class: "node", "aria-hidden": "true" }, state === "done" ? icon("check") : String(i + 1)),
      el("span", { text: t(`home.step.${step}`) }));
  }));
}

function card(title, hint, action, ...body) {
  return el("section", { class: "card lift" },
    el("div", { class: "card-head" }, el("div", {}, el("h2", { text: title }), hint ? el("p", { text: hint }) : null), action),
    body);
}

export async function render({ main }) {
  const [data, open, today] = await Promise.all([
    get("/api/v1/dashboard"),
    get("/api/v1/requests?status=open&page_size=4"),
    get("/api/v1/calendar/today"),
  ]);
  const firstName = data.name.split(" ")[0];
  const reply = data.recent_responses.find((r) => r.kind !== "document_added");
  const [latest, ...others] = open.items;
  document.title = `${t("home.welcome", { name: firstName })} | ${t("app.company")}`;

  const upcoming = [
    ...data.upcoming_courses.map((c) => ({ ...c, kind: "course", href: `/courses?id=${c.id}` })),
    ...data.upcoming_activities.map((a) => ({ ...a, kind: "activity", href: `/activities?id=${a.id}` })),
  ].sort((a, b) => a.start_date.localeCompare(b.start_date)).slice(0, 4);

  const stat = (value, text, href) => el(href ? "a" : "div", { class: "hero-stat", href },
    el("strong", {}, countUp(value)), el("span", { text }));

  const hero = el("section", { class: "hero" },
    el("div", { class: "hero-grid" },
      el("div", {},
        el("span", { class: `hero-chip${today.requests_open ? "" : " closed"}` },
          today.requests_open ? t("home.todayOpen") : t("home.todayClosed", { date: formatDay(today.next_working_day) })),
        el("h1", { text: t("home.welcome", { name: firstName }) }),
        el("p", { text: data.requests.total ? t("home.heroLine") : t("home.noneYet") }),
        el("div", { class: "hero-actions" },
          el("a", { class: "btn btn-gold", href: "/hr-services", text: t("home.newRequest") }))),
      el("div", { class: "hero-stats" },
        stat(data.requests.open, t("home.inProgress"), "/requests"),
        stat(data.requests.completed, t("home.completedShort"), "/requests"),
        stat(data.unread_notifications || 0, t("home.unreadShort"), "/notifications"))));

  const services = [
    el("h2", { class: "section-title", text: t("home.question") }),
    el("div", { class: "tiles" }, SERVICES.map(([href, key, name]) => el("a", { class: "tile", href },
      el("span", { class: "tile-icon" }, icon(name)),
      el("strong", { text: t(`services.${key}.title`) }),
      el("span", { text: t(`services.${key}.desc`) })))),
  ];

  const track = card(t("home.trackTitle"), latest ? t("home.trackHint") : null, el("a", { href: "/requests", text: t("home.seeAll") }),
    latest ? [
      el("div", { class: "row-main" },
        el("a", { class: "row-title", href: `/requests?id=${latest.id}`, text: latest.subject }),
        el("span", { class: "row-sub" }, el("span", { class: "ltr", text: latest.reference }), ` · ${t(`category.${latest.category}`)} · `,
          statusBadge(latest.status))),
      tracker(latest),
      others.length ? [
        el("h3", { class: "sub-title", text: t("home.otherOpen") }),
        el("ul", { class: "rows" }, others.map((r) => el("li", {},
          el("div", { class: "row-main" },
            el("a", { class: "row-title", href: `/requests?id=${r.id}`, text: r.subject }),
            el("span", { class: "row-sub" }, el("span", { class: "ltr", text: r.reference }), ` · ${formatDateTime(r.updated_at)}`)),
          el("div", { class: "row-end" }, statusBadge(r.status))))),
      ] : null,
    ] : emptyState(t("home.noTrack")));

  const replyCard = reply ? card(t("home.latestReply"), null, null,
    el("p", { class: "row-sub" }, el("a", { href: `/requests?id=${reply.request_id}`, class: "ltr", text: reply.reference }),
      ` · ${formatDateTime(reply.created_at)}`),
    reply.body ? el("p", { class: "quote message-body clamp", text: reply.body }) : el("p", { text: reply.status_label })) : null;

  const comingUp = card(t("home.comingUp"), null, null,
    upcoming.length
      ? el("ul", { class: "rows" }, upcoming.map((item) => el("li", {},
          dateChip(item.start_date),
          el("div", { class: "row-main" },
            el("a", { class: "row-title", href: item.href, text: item.title }),
            el("span", { class: "row-sub", text: [t(`home.${item.kind}`), item.location].filter(Boolean).join(" · ") })))))
      : emptyState(t("home.nothingSoon")));

  main.replaceChildren(
    hero,
    ...services,
    el("div", { class: "grid-main" }, el("div", { class: "stack" }, track, replyCard), comingUp));
}
