// Employee home: start a request, follow open ones, see what is coming up.

import { alertBox, dateChip, el, emptyState, fill, formatDateTime, formatDay, get, icon, section, statusBadge } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

const SERVICES = [
  ["/hr-services/salary", "salary", "briefcase"],
  ["/hr-services/hr-letter", "hr_letter", "file"],
  ["/hr-services/holidays", "holiday", "calendar"],
  ["/hr-services/insurance", "insurance", "shield"],
];

export async function render({ main }) {
  const [data, open, today] = await Promise.all([
    get("/api/v1/dashboard"),
    get("/api/v1/requests?status=open&page_size=4"),
    get("/api/v1/calendar/today"),
  ]);
  const firstName = data.name.split(" ")[0];
  const reply = data.recent_responses.find((r) => r.kind !== "document_added");

  const upcoming = [
    ...data.upcoming_courses.map((c) => ({ ...c, kind: "course", href: `/courses?id=${c.id}` })),
    ...data.upcoming_activities.map((a) => ({ ...a, kind: "activity", href: `/activities?id=${a.id}` })),
  ].sort((a, b) => a.start_date.localeCompare(b.start_date)).slice(0, 4);

  fill(main,
    pageHeader(t("home.welcome", { name: firstName }), data.requests.total
      ? t("home.summary", { open: data.requests.open, completed: data.requests.completed }) : t("home.noneYet")),
    today.requests_open ? null : alertBox(t("services.closed", { date: formatDay(today.next_working_day) }), "warning"),

    el("h2", { class: "section-title", text: t("home.question") }),
    el("div", { class: "tiles" }, SERVICES.map(([href, key, name]) => el("a", { class: "tile", href },
      el("span", { class: "tile-icon" }, icon(name)),
      el("strong", { text: t(`services.${key}.title`) }),
      el("span", { text: t(`services.${key}.desc`) })))),

    el("div", { class: "grid-main" },
      el("div", { class: "stack" },
        section(null,
          el("h3", { class: "card-title" }, t("home.openRequests"), el("a", { href: "/requests", text: t("home.seeAll") })),
          open.items.length
            ? el("ul", { class: "rows" }, open.items.map((r) => el("li", {},
                el("div", { class: "row-main" },
                  el("a", { class: "row-title", href: `/requests?id=${r.id}`, text: r.subject }),
                  el("span", { class: "row-sub" }, el("span", { class: "ltr", text: r.reference }), ` · ${formatDateTime(r.updated_at)}`)),
                el("div", { class: "row-end" }, statusBadge(r.status)))))
            : emptyState(t("home.noOpen"))),
        reply ? section(t("home.latestReply"),
          el("p", { class: "row-sub" }, el("a", { href: `/requests?id=${reply.request_id}`, class: "ltr", text: reply.reference }),
            ` · ${formatDateTime(reply.created_at)}`),
          reply.body ? el("p", { class: "quote message-body clamp", text: reply.body }) : el("p", { text: reply.status_label })) : null),
      section(t("home.comingUp"),
        upcoming.length
          ? el("ul", { class: "rows" }, upcoming.map((item) => el("li", {},
              dateChip(item.start_date),
              el("div", { class: "row-main" },
                el("a", { class: "row-title", href: item.href, text: item.title }),
                el("span", { class: "row-sub", text: `${t(`home.${item.kind}`)} · ${item.location}` })))))
          : emptyState(t("home.nothingSoon")))));
}
