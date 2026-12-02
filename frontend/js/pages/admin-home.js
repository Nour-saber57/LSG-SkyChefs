// HR dashboard. Reads top to bottom as a story:
// 1. Banner: one headline number + a plain-language summary + the main action.
// 2. Four attention tiles (each opens the matching list).
// 3. The request journey: where open work sits right now.
// 4. What to do first (deadline queue) beside open work per service.
// 5. Trend, course participation and workload; recent activity tucked away.
// Every figure comes from the database (GET /api/v1/admin/dashboard).

import { countUp, el, emptyState, formatDateTime, formatDay, formatNumber, get, kpi, priorityBadge, statusBadge } from "../core.js";
import { barList, columnChart, segmentBar } from "../charts.js";
import { label, t } from "../i18n.js";

const DAY = 86400000;
// Permissions that give access to the request inbox (permissions.REQUEST_PERMISSIONS).
const REQUEST_PERMISSIONS = ["requests", "insurance", "medical"];

function greeting(name) {
  const hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hour12: false, timeZone: "Africa/Cairo" }).format(new Date()));
  return `${t(hour < 12 ? "dashboard.greetMorning" : "dashboard.greetEvening")}، ${name.split(" ")[0]}`;
}

const today = () => new Intl.DateTimeFormat("ar-EG-u-nu-latn", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "Africa/Cairo" }).format(new Date());

// Deadlines only apply while HR owes an answer or decision (workflow.AWAITING_HR).
const AWAITING_HR = new Set(["pending", "under_review"]);

function dueChip(request) {
  if (!AWAITING_HR.has(request.status)) return statusBadge(request.status);
  if (!request.due_at) return el("span", { class: "due", text: t("dashboard.noDue") });
  const days = Math.round((new Date(request.due_at) - Date.now()) / DAY);
  if (request.overdue) return el("span", { class: "due late", text: t("dashboard.late", { days: Math.max(1, -days) }) });
  if (days <= 0) return el("span", { class: "due soon", text: t("dashboard.dueToday") });
  return el("span", { class: `due${days <= 1 ? " soon" : ""}`, text: t("dashboard.dueIn", { days }) });
}

function card(title, hint, action, ...body) {
  return el("section", { class: "card lift" },
    el("div", { class: "card-head" }, el("div", {}, el("h2", { text: title }), hint ? el("p", { text: hint }) : null), action),
    body);
}

// Employee-affairs files (complaints, disciplinary notices, contract renewals)
// for the areas this account holds; absent areas are simply not shown.
function casesCard(cases) {
  const tiles = [];
  if (cases.complaints) tiles.push(kpi(t("dashboard.complaintsOpen"), cases.complaints.open, { href: "/admin/complaints", iconName: "shield",
    hint: t("dashboard.complaintsNew", { count: formatNumber(cases.complaints.new), unassigned: formatNumber(cases.complaints.unassigned) }) }));
  if (cases.disciplinary) tiles.push(kpi(t("dashboard.disciplinaryOpen"), cases.disciplinary.open, { href: "/admin/disciplinary", iconName: "file", tone: "calm",
    hint: t("dashboard.disciplinaryDraft", { count: formatNumber(cases.disciplinary.draft) }) }));
  if (cases.contracts) tiles.push(kpi(t("dashboard.contractsOpen"), cases.contracts.open, { href: "/admin/contracts", iconName: "calendar", tone: "calm",
    hint: t("dashboard.contractsExpiring", { count: formatNumber(cases.contracts.expiring_30) }) }));
  return tiles.length ? card(t("dashboard.cases"), t("dashboard.casesHint"), null, el("div", { class: "kpis" }, tiles)) : null;
}

// HR accounts without the request inbox (e.g. complaints or access
// administration only) get a short page with the areas they can open.
function limitedHome(main, me, d) {
  const areas = [...document.querySelectorAll("#sidebar a[href^='/admin/']")]
    .filter((a) => !a.getAttribute("href").startsWith("/admin/dashboard") && !a.getAttribute("href").startsWith("/admin/notifications"));
  main.replaceChildren(
    el("section", { class: "hero" }, el("div", { class: "hero-grid" }, el("div", {},
      el("p", { class: "hero-eyebrow", text: today() }),
      el("h1", { text: greeting(me.name) }),
      el("p", { text: t("dashboard.limitedHint") })))),
    casesCard(d.cases),
    areas.length ? card(t("dashboard.yourAreas"), null, null, el("ul", { class: "rows" }, areas.map((a) => el("li", {},
      el("div", { class: "row-main" }, el("a", { class: "row-title", href: a.getAttribute("href"), text: a.textContent.trim() })))))) : null);
}

export async function render({ main, me }) {
  const inbox = (me.permissions || []).some((p) => REQUEST_PERMISSIONS.includes(p));
  const [d, queue] = await Promise.all([
    get("/api/v1/admin/dashboard"),
    inbox ? get("/api/v1/admin/requests?status=open&sort=due&page_size=30") : Promise.resolve(null),
  ]);
  document.title = `${t("dashboard.title")} | ${t("app.company")}`;
  if (!inbox) { limitedHome(main, me, d); return; }
  // Work HR still owes comes first (already in deadline order), then the rest.
  const firstUp = [...queue.items.filter((q) => AWAITING_HR.has(q.status)), ...queue.items.filter((q) => !AWAITING_HR.has(q.status))].slice(0, 5);
  const r = d.requests;
  const s = r.by_status;
  const closing = (s.responded || 0) + (s.approved || 0) + (s.ready_for_collection || 0);
  const training = d.permissions.includes("training");

  const hero = el("section", { class: "hero" },
    el("div", { class: "hero-grid" },
      el("div", {},
        el("p", { class: "hero-eyebrow", text: today() }),
        el("h1", { text: greeting(me.name) }),
        el("p", { text: r.overdue || r.unassigned_open
          ? t("dashboard.heroAttention", { overdue: r.overdue, unassigned: r.unassigned_open })
          : t("dashboard.heroCalm") }),
        el("div", { class: "hero-actions" },
          el("a", { class: "btn btn-gold", href: "/admin/requests", text: t("dashboard.heroCta") }),
          d.permissions.includes("reports") ? el("a", { class: "btn btn-glass", href: "/admin/reports", text: t("dashboard.heroReports") }) : null)),
      el("div", { class: "hero-figure" }, el("strong", {}, countUp(r.open)), el("span", { text: t("dashboard.heroFigure") }))));

  const tiles = el("div", { class: "kpis" },
    kpi(t("dashboard.newRequests"), r.new_today, { href: "/admin/requests", iconName: "spark", hint: t("dashboard.newTodayHint"), tone: "calm" }),
    kpi(t("dashboard.overdue"), r.overdue, { href: "/admin/requests?overdue=1", iconName: "alert", attention: true, hint: t("dashboard.overdueHint2") }),
    kpi(t("dashboard.unassigned"), r.unassigned_open, { href: "/admin/requests?assigned=unassigned", iconName: "userPlus", hint: t("dashboard.unassignedHint") }),
    kpi(t("dashboard.withinTarget"), r.within_target_percent, { iconName: "check", tone: "calm",
      hint: r.closed_with_target ? t("dashboard.withinTargetHint", { on: formatNumber(r.closed_within_target), total: formatNumber(r.closed_with_target) })
        : t("dashboard.withinTargetNone"),
      format: (v) => (v === null || v === undefined ? "—" : `${formatNumber(v)}%`) }),
    kpi(t("dashboard.avgTime"), r.average_processing_hours, { iconName: "clock", hint: t("dashboard.avgHint2"),
      format: (v) => (v === null || v === undefined ? "—" : t("dashboard.hours", { value: formatNumber(v) })) }));

  const stages = [
    ["waiting", s.pending || 0, "/admin/requests"],
    ["reviewing", s.under_review || 0, "/admin/requests"],
    ["closing", closing, "/admin/requests"],
    ["closed", r.completed, "/admin/requests"],
  ];
  const journey = card(t("dashboard.journey"), t("dashboard.journeyHint"), null,
    el("div", { class: "journey" }, stages.map(([key, value, href], i) => el("a", { class: `journey-step stage-${i + 1}`, href },
      el("span", { class: "dot", "aria-hidden": "true" }),
      el("strong", {}, countUp(value)),
      el("span", { class: "label", text: t(`dashboard.stage.${key}`) }),
      el("small", { text: t(`dashboard.stage.${key}Hint`) })))));

  const queueCard = card(t("dashboard.queue"), t("dashboard.queueHint"), el("a", { href: "/admin/requests?sort=due", text: t("dashboard.openInbox") }),
    firstUp.length ? el("ul", { class: "rows" }, firstUp.map((q) => el("li", {},
      el("span", { class: "avatar", "aria-hidden": "true", text: q.employee.name.charAt(0) }),
      el("div", { class: "row-main" },
        el("a", { class: "row-title", href: `/admin/requests?id=${q.id}`, text: q.subject }),
        el("span", { class: "row-sub" }, `${q.employee.name} · `, el("span", { class: "ltr", text: q.reference })) ),
      el("div", { class: "row-end" }, priorityBadge(q.priority), dueChip(q)))))
      : emptyState(t("dashboard.allClear")));

  const serviceCard = card(t("dashboard.byCategory"), t("dashboard.byServiceHint"), null,
    barList(r.categories.map((c) => ({ label: t(`category.${c}`), value: r.open_by_category[c] || 0, href: `/admin/requests?category=${c}` })),
      { caption: t("dashboard.byCategory") }));

  const trendCard = card(t("dashboard.trend"), t("dashboard.trendHint"), null,
    columnChart(r.trend, { caption: t("dashboard.trend"), unit: t("dashboard.requestsUnit") }));

  const coursesCard = card(t("dashboard.coursesSoon"), t("dashboard.coursesHint"), el("a", { href: "/admin/courses", text: t("home.seeAll") }),
    d.courses.items.length ? [
      el("ul", { class: "rows" }, d.courses.items.slice(0, 4).map((c) => el("li", {},
        el("div", { class: "row-main" },
          el("a", { class: "row-title", href: `/admin/courses?id=${c.id}`, text: c.title }),
          el("span", { class: "row-sub", text: `${formatDay(c.start_date)} · ${t("courses.stats", { assigned: c.assigned, accepted: c.accepted, declined: c.declined, none: c.no_response })}` }),
          segmentBar([{ value: c.accepted, cls: "s1" }, { value: c.declined, cls: "s2" }], c.assigned,
            t("courses.stats", { assigned: c.assigned, accepted: c.accepted, declined: c.declined, none: c.no_response })))))),
      el("div", { class: "legend" },
        el("span", {}, el("i", { class: "k1" }), t("dashboard.accepted")),
        el("span", {}, el("i", { class: "k2" }), t("dashboard.declined")),
        el("span", {}, el("i", { class: "k0" }), t("dashboard.noResponse"))),
    ] : emptyState(t("dashboard.noCourses")));

  const workloadCard = card(t("dashboard.workload"), t("dashboard.workloadHint"), null,
    r.workload.length ? barList(r.workload.map((w) => ({ label: w.name, value: w.open })), { caption: t("dashboard.workload") })
      : emptyState(t("dashboard.noWorkload")));

  const activity = el("details", { class: "more" }, el("summary", { text: t("dashboard.moreStats") }),
    el("div", { class: "kpis" },
      kpi(t("dashboard.employees"), d.employees.total, { href: "/admin/employees", iconName: "users", tone: "calm" }),
      kpi(t("dashboard.activeEmployees"), d.employees.active, { iconName: "user", tone: "calm" }),
      kpi(t("dashboard.underReview"), r.under_review, { iconName: "inbox", tone: "calm" }),
      kpi(t("dashboard.completed"), r.completed, { iconName: "check", tone: "calm" })),
    el("section", { class: "card" }, el("div", { class: "card-head" }, el("h3", { text: t("dashboard.activity") })), d.recent_actions.length ? el("ul", { class: "rows" }, d.recent_actions.slice(0, 8).map((a) => el("li", {},
      el("div", { class: "row-main" },
        el("span", { class: "row-title" }, label("audit_actions", a.action), a.reference ? el("span", { class: "muted ltr", text: ` ${a.reference}` }) : null),
        el("span", { class: "row-sub", text: `${a.actor_name || t("common.system")} · ${formatDateTime(a.created_at)}` })))))
      : emptyState()));

  main.replaceChildren(
    hero,
    tiles,
    journey,
    el("div", { class: "grid-main" }, queueCard, serviceCard),
    casesCard(d.cases),
    trendCard,
    training ? el("div", { class: "grid-2" }, coursesCard, workloadCard) : workloadCard,
    activity);
}
