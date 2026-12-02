// Application frame: grouped sidebar, quiet top bar, account menu and
// notification bell.

import { $, el, fill, formatDateTime, get, icon, logo, post } from "./core.js";
import { t } from "./i18n.js";

// Sub-items are only shown while the user is inside that section, so the
// sidebar stays short.
const REQUEST_PERMISSIONS = ["requests", "insurance", "medical"];
const NAV = {
  user: [
    { items: [
      { href: "/dashboard", label: "nav.home", icon: "home" },
      { href: "/hr-services", label: "nav.services", icon: "briefcase", children: [
        { href: "/hr-services/salary-certificate", label: "nav.salaryCertificate" },
        { href: "/hr-services/salary", label: "nav.salary" },
        { href: "/hr-services/hr-letter", label: "nav.letters" },
        { href: "/hr-services/embassy-letter", label: "nav.embassyLetter" },
        { href: "/hr-services/holidays", label: "nav.holidays" },
        { href: "/hr-services/insurance", label: "nav.insurance" },
        { href: "/hr-services/medical-certificate", label: "nav.medical" },
      ] },
      { href: "/requests", label: "nav.myRequests", icon: "inbox" },
    ] },
    { label: "nav.groups.affairs", items: [
      { href: "/notices", label: "nav.notices", icon: "file" },
      { href: "/complaints", label: "nav.complaints", icon: "shield" },
    ] },
    { label: "nav.groups.learning", items: [
      { href: "/courses", label: "nav.courses", icon: "book" },
      { href: "/activities", label: "nav.activities", icon: "star" },
    ] },
    { label: "nav.groups.account", items: [
      { href: "/notifications", label: "nav.notifications", icon: "bell", badge: true },
      { href: "/profile", label: "nav.profile", icon: "user" },
    ] },
  ],
  // `perm`: HR permission(s) needed to see the item. The server checks the
  // same permissions on every API call; hiding a link is only a convenience.
  admin: [
    { items: [
      { href: "/admin/dashboard", label: "nav.dashboard", icon: "home" },
      { href: "/admin/requests", label: "nav.requests", icon: "inbox", perm: REQUEST_PERMISSIONS, children: [
        { href: "/admin/requests?category=salary_certificate", label: "category.salary_certificate", perm: "requests" },
        { href: "/admin/requests?category=salary", label: "nav.salaryAdmin", perm: "requests" },
        { href: "/admin/requests?category=hr_letter", label: "nav.lettersAdmin", perm: "requests" },
        { href: "/admin/requests?category=embassy_letter", label: "category.embassy_letter", perm: "requests" },
        { href: "/admin/requests?category=holiday", label: "nav.holidaysAdmin", perm: "requests" },
        { href: "/admin/requests?category=insurance", label: "nav.insuranceAdmin", perm: "insurance" },
        { href: "/admin/requests?category=insurance_letter", label: "category.insurance_letter", perm: "insurance" },
        { href: "/admin/requests?category=job_title_letter", label: "category.job_title_letter", perm: "insurance" },
        { href: "/admin/requests?category=medical_certificate", label: "category.medical_certificate", perm: "medical" },
      ] },
    ] },
    { label: "nav.groups.affairs", items: [
      { href: "/admin/contracts", label: "nav.contracts", icon: "calendar", perm: "contracts" },
      { href: "/admin/disciplinary", label: "nav.disciplinary", icon: "file", perm: "disciplinary" },
      { href: "/admin/complaints", label: "nav.complaintsAdmin", icon: "shield", perm: "complaints" },
    ] },
    { label: "nav.groups.people", items: [
      { href: "/admin/employees", label: "nav.employees", icon: "users", perm: "employees" },
      { href: "/admin/departments", label: "nav.departments", icon: "grid", perm: "employees" },
      { href: "/admin/permissions", label: "nav.permissions", icon: "shield", perm: "access_admin" },
    ] },
    { label: "nav.groups.learning", items: [
      { href: "/admin/courses", label: "nav.courses", icon: "book", perm: "training" },
      { href: "/admin/evaluations", label: "nav.evaluations", icon: "chart", perm: "training" },
      { href: "/admin/activities", label: "nav.activities", icon: "star", perm: "activities" },
    ] },
    { label: "nav.groups.records", items: [
      { href: "/admin/documents", label: "nav.documents", icon: "file" },
      { href: "/admin/reports", label: "nav.reports", icon: "chart", perm: "reports" },
      { href: "/admin/audit-logs", label: "nav.audit", icon: "list", perm: "audit" },
    ] },
    { label: "nav.groups.system", items: [
      { href: "/admin/notifications", label: "nav.notifications", icon: "bell", badge: true },
      { href: "/admin/automation", label: "nav.automation", icon: "bolt", perm: "system" },
      { href: "/admin/settings", label: "nav.settings", icon: "cog", perm: "system" },
    ] },
  ],
};

function allowed(item, granted) {
  if (!item.perm) return true;
  return (Array.isArray(item.perm) ? item.perm : [item.perm]).some((p) => granted.has(p));
}

function matches(href) {
  const url = new URL(href, location.origin);
  if (url.pathname !== location.pathname) return false;
  const category = new URLSearchParams(location.search).get("category");
  return (url.searchParams.get("category") || null) === (category || null);
}

function link(item, { child = false, inSection = false } = {}) {
  const active = matches(item.href);
  const classes = ["nav-link", child ? "nav-child" : "", active ? "active" : "", !active && inSection ? "in-section" : ""].join(" ");
  return el("a", { href: item.href, class: classes, "aria-current": active ? "page" : null },
    item.icon ? icon(item.icon) : null,
    el("span", { text: t(item.label) }),
    item.badge ? el("span", { class: "nav-badge", "data-unread": "", hidden: true }) : null);
}

export async function logout() {
  try { await post("/api/v1/auth/logout"); } catch { /* the session may already be gone */ }
  location.replace("/");
}

function popover(button, panel, onOpen) {
  const close = () => { panel.hidden = true; button.setAttribute("aria-expanded", "false"); };
  button.addEventListener("click", async () => {
    const opening = panel.hidden;
    document.querySelectorAll(".popover").forEach((p) => { p.hidden = true; });
    panel.hidden = !opening;
    button.setAttribute("aria-expanded", String(opening));
    if (opening && onOpen) await onOpen();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) { close(); button.focus(); } });
  document.addEventListener("click", (e) => { if (!panel.contains(e.target) && !button.contains(e.target)) close(); });
}

export function buildLayout(me) {
  const passwordOnly = me.must_change_password;
  const granted = new Set(me.permissions || []);
  const groups = (passwordOnly ? [] : (NAV[me.role] || []))
    .map((group) => ({ ...group, items: group.items.filter((item) => allowed(item, granted))
      .map((item) => ({ ...item, children: item.children?.filter((c) => allowed(c, granted)) })) }))
    .filter((group) => group.items.length);
  const nav = el("nav", { class: "sidebar-nav", "aria-label": t("app.menu") },
    groups.map((group) => el("div", { class: "nav-group" },
      group.label ? el("div", { class: "nav-group-label", text: t(group.label) }) : null,
      group.items.map((item) => {
        const inSection = location.pathname === item.href || location.pathname.startsWith(`${item.href}/`);
        return [
          link(item, { inSection }),
          item.children && inSection ? el("div", { class: "nav-children" }, item.children.map((c) => link(c, { child: true }))) : null,
        ];
      }))));

  fill($("#sidebar"),
    el("a", { class: "brand", href: me.role === "admin" ? "/admin/dashboard" : "/dashboard", "aria-label": t("app.company") }, logo(),
      el("span", { class: "brand-text" }, el("strong", {}, "LSG ", el("span", { text: "Sky Chefs" })), el("small", { text: t("app.name") }))),
    nav,
    el("div", { class: "sidebar-foot" },
      el("button", { type: "button", class: "nav-link nav-logout", onclick: logout }, icon("logout"), el("span", { text: t("nav.logout") }))));

  const toggle = el("button", { type: "button", class: "btn-icon menu-toggle", "aria-label": t("app.menu"), "aria-expanded": "false", "aria-controls": "sidebar" }, icon("menu"));
  toggle.addEventListener("click", () => {
    const open = document.body.classList.toggle("nav-open");
    toggle.setAttribute("aria-expanded", String(open));
  });
  $("#scrim").addEventListener("click", () => { document.body.classList.remove("nav-open"); toggle.setAttribute("aria-expanded", "false"); });

  // Account menu: the only place for profile and sign-out in the top bar.
  const accountButton = el("button", { type: "button", class: "user-button", "aria-haspopup": "true", "aria-expanded": "false", "aria-controls": "account-menu" },
    el("span", { class: "user-text" }, el("strong", { text: me.name }), el("small", { text: t(`roles.${me.role}`) })),
    el("span", { class: "avatar", "aria-hidden": "true", text: (me.name || "?").trim().charAt(0) }));
  const accountMenu = el("div", { class: "popover", id: "account-menu", hidden: true },
    passwordOnly ? null : el("a", { href: "/profile" }, icon("user"), t("nav.profile")),
    el("button", { type: "button", onclick: logout }, icon("logout"), t("nav.logout")));
  popover(accountButton, accountMenu);

  fill($("#topbar"),
    toggle,
    el("div", { class: "topbar-spacer" }),
    passwordOnly ? null : bell(me),
    el("div", { class: "menu" }, accountButton, accountMenu));
}

function bell(me) {
  const badge = el("span", { class: "count-badge", hidden: true });
  const list = el("ol", { class: "bell-list" });
  const allHref = me.role === "admin" ? "/admin/notifications" : "/notifications";
  const panel = el("div", { class: "popover bell-panel", id: "bell-panel", hidden: true, role: "region", "aria-label": t("notifications.latest") },
    el("div", { class: "bell-head" }, el("strong", { text: t("notifications.latest") }),
      el("button", { type: "button", class: "btn btn-link small", text: t("notifications.markAll"), onclick: async () => {
        await post("/api/v1/notifications/read-all");
        await Promise.all([load(), refresh()]);
      } })),
    list,
    el("a", { href: allHref, class: "bell-all", text: t("notifications.all") }));
  const button = el("button", { type: "button", class: "btn-icon bell-button", "aria-haspopup": "true", "aria-expanded": "false",
    "aria-controls": "bell-panel", "aria-label": t("nav.notifications") }, icon("bell"), badge);

  async function load() {
    fill(list, el("li", { class: "muted", text: t("common.loading") }));
    try {
      const data = await get("/api/v1/notifications?page_size=6");
      fill(list, data.items.length ? data.items.map(notificationItem) : el("li", { class: "muted", text: t("notifications.caughtUp") }));
    } catch (error) {
      fill(list, el("li", { class: "muted", text: error.message }));
    }
  }
  popover(button, panel, load);
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 60000);
  return el("div", { class: "bell" }, button, panel);
}

export async function refresh() {
  try {
    const { unread } = await get("/api/v1/notifications/unread-count");
    document.querySelectorAll(".count-badge, [data-unread]").forEach((node) => {
      node.textContent = unread > 99 ? "99+" : String(unread);
      node.hidden = unread === 0;
    });
    document.querySelector(".bell-button")?.setAttribute("aria-label", `${t("nav.notifications")} (${unread})`);
  } catch { /* handled by api() */ }
}

export function notificationItem(note) {
  const open = async (event) => {
    if (note.read) return;
    event.preventDefault();
    try { await post(`/api/v1/notifications/${note.id}/read`); } catch { /* still navigate */ }
    location.assign(note.link || location.href);
  };
  return el("li", { class: note.read ? "" : "unread" },
    note.link ? el("a", { href: note.link, text: note.title, onclick: open }) : el("strong", { text: note.title }),
    note.body ? el("p", { class: "muted clamp", text: note.body }) : null,
    el("time", { class: "muted small", datetime: note.created_at, text: formatDateTime(note.created_at) }));
}

/** Standard page heading. */
export function pageHeader(title, subtitle, ...actions) {
  document.title = `${title} | ${t("app.company")}`;
  return el("header", { class: "page-head" },
    el("div", {}, el("h1", { text: title }), subtitle ? el("p", { class: "muted", text: subtitle }) : null),
    actions.length ? el("div", { class: "page-actions" }, actions) : null);
}
