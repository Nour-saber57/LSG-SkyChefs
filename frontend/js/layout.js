// Application frame: role-based sidebar, top bar, notification bell.

import { $, el, fill, formatDateTime, get, icon, post } from "./core.js";
import { t } from "./i18n.js";

const NAV = {
  user: [
    { href: "/dashboard", label: "nav.home", icon: "home" },
    {
      href: "/hr-services", label: "nav.services", icon: "briefcase",
      children: [
        { href: "/hr-services/salary", label: "nav.salary" },
        { href: "/hr-services/hr-letter", label: "nav.letters" },
        { href: "/hr-services/holidays", label: "nav.holidays" },
        { href: "/hr-services/insurance", label: "nav.insurance" },
      ],
    },
    { href: "/requests", label: "nav.myRequests", icon: "inbox" },
    { href: "/courses", label: "nav.courses", icon: "book" },
    { href: "/activities", label: "nav.activities", icon: "star" },
    { href: "/notifications", label: "nav.notifications", icon: "bell", badge: true },
    { href: "/profile", label: "nav.profile", icon: "user" },
  ],
  admin: [
    { href: "/admin/dashboard", label: "nav.dashboard", icon: "chart" },
    {
      href: "/admin/requests", label: "nav.requests", icon: "inbox",
      children: [
        { href: "/admin/requests?category=salary", label: "nav.salaryAdmin" },
        { href: "/admin/requests?category=hr_letter", label: "nav.lettersAdmin" },
        { href: "/admin/requests?category=holiday", label: "nav.holidaysAdmin" },
        { href: "/admin/requests?category=insurance", label: "nav.insuranceAdmin" },
      ],
    },
    { href: "/admin/employees", label: "nav.employees", icon: "users" },
    { href: "/admin/departments", label: "nav.departments", icon: "grid" },
    { href: "/admin/courses", label: "nav.courses", icon: "book" },
    { href: "/admin/activities", label: "nav.activities", icon: "star" },
    { href: "/admin/documents", label: "nav.documents", icon: "file" },
    { href: "/admin/notifications", label: "nav.notifications", icon: "bell", badge: true },
    { href: "/admin/automation", label: "nav.automation", icon: "bolt" },
    { href: "/admin/reports", label: "nav.reports", icon: "chart" },
    { href: "/admin/audit-logs", label: "nav.audit", icon: "list" },
    { href: "/admin/settings", label: "nav.settings", icon: "cog" },
  ],
};

function isActive(href) {
  const url = new URL(href, location.origin);
  if (url.pathname !== location.pathname) return false;
  const category = new URLSearchParams(location.search).get("category");
  return url.searchParams.get("category") === category || (!url.searchParams.get("category") && !category);
}

function link(item, child = false) {
  const active = isActive(item.href);
  return el("a", { href: item.href, class: `nav-link${child ? " nav-child" : ""}${active ? " active" : ""}`, "aria-current": active ? "page" : null },
    item.icon ? icon(item.icon) : null,
    el("span", { text: t(item.label) }),
    item.badge ? el("span", { class: "nav-badge", "data-unread": "", hidden: true }) : null);
}

export async function logout() {
  try { await post("/api/v1/auth/logout"); } catch { /* the session may already be gone */ }
  location.replace("/");
}

export function buildLayout(me) {
  const passwordOnly = me.must_change_password;
  const items = passwordOnly ? [] : (NAV[me.role] || []);
  const nav = el("nav", { class: "sidebar-nav", "aria-label": t("app.menu") },
    items.map((item) => [
      link(item),
      item.children ? el("div", { class: "nav-children" }, item.children.map((c) => link(c, true))) : null,
    ]),
    el("button", { type: "button", class: "nav-link nav-logout", onclick: logout }, icon("logout"), el("span", { text: t("nav.logout") })));

  fill($("#sidebar"),
    el("div", { class: "brand" }, el("span", { class: "brand-mark" }, icon("plane")),
      el("span", { class: "brand-text" }, el("strong", { text: t("app.company") }), el("small", { text: t("app.name") }))),
    nav);

  const toggle = el("button", { type: "button", class: "btn-icon menu-toggle", "aria-label": t("app.menu"), "aria-expanded": "false", "aria-controls": "sidebar" }, icon("menu"));
  toggle.addEventListener("click", () => {
    const open = document.body.classList.toggle("nav-open");
    toggle.setAttribute("aria-expanded", String(open));
  });
  $("#scrim").addEventListener("click", () => { document.body.classList.remove("nav-open"); toggle.setAttribute("aria-expanded", "false"); });

  fill($("#topbar"),
    toggle,
    el("div", { class: "topbar-spacer" }),
    passwordOnly ? null : bell(me),
    el("div", { class: "user-chip" },
      el("span", { class: "avatar", "aria-hidden": "true", text: (me.name || "?").trim().charAt(0) }),
      el("span", { class: "user-text" }, el("strong", { text: me.name }), el("small", { text: t(`roles.${me.role}`) }))),
    el("button", { type: "button", class: "btn btn-secondary btn-sm", onclick: logout }, t("nav.logout")));
}

function bell(me) {
  const badge = el("span", { class: "bell-count", hidden: true });
  const list = el("ol", { class: "bell-list" });
  const allHref = me.role === "admin" ? "/admin/notifications" : "/notifications";
  const panel = el("div", { class: "bell-panel", id: "bell-panel", hidden: true, role: "region", "aria-label": t("notifications.latest") },
    el("div", { class: "bell-head" }, el("strong", { text: t("notifications.latest") }),
      el("button", { type: "button", class: "btn btn-link", text: t("notifications.markAll"), onclick: async () => {
        await post("/api/v1/notifications/read-all");
        await Promise.all([load(), refresh()]);
      } })),
    list,
    el("a", { href: allHref, class: "bell-all", text: t("notifications.all") }));
  const button = el("button", { type: "button", class: "btn-icon bell-button", "aria-haspopup": "true", "aria-expanded": "false", "aria-controls": "bell-panel", "aria-label": t("nav.notifications") }, icon("bell"), badge);

  async function load() {
    fill(list, el("li", { class: "muted", text: t("common.loading") }));
    try {
      const data = await get("/api/v1/notifications?page_size=6");
      fill(list, data.items.length ? data.items.map(notificationItem) : el("li", { class: "muted", text: t("notifications.caughtUp") }));
    } catch (error) {
      fill(list, el("li", { class: "muted", text: error.message }));
    }
  }

  const close = () => { panel.hidden = true; button.setAttribute("aria-expanded", "false"); };
  button.addEventListener("click", async () => {
    const opening = panel.hidden;
    panel.hidden = !opening;
    button.setAttribute("aria-expanded", String(opening));
    if (opening) await load();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
  document.addEventListener("click", (e) => { if (!e.target.closest(".bell")) close(); });
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 60000);
  return el("div", { class: "bell" }, button, panel);
}

export async function refresh() {
  try {
    const { unread } = await get("/api/v1/notifications/unread-count");
    document.querySelectorAll(".bell-count, [data-unread]").forEach((node) => {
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
    note.body ? el("p", { class: "muted", text: note.body }) : null,
    el("time", { class: "muted small", datetime: note.created_at, text: formatDateTime(note.created_at) }));
}

/** Standard page heading. */
export function pageHeader(title, subtitle, ...actions) {
  document.title = `${title} | ${t("app.company")}`;
  return el("header", { class: "page-head" },
    el("div", {}, el("h1", { text: title }), subtitle ? el("p", { class: "muted", text: subtitle }) : null),
    actions.length ? el("div", { class: "page-actions" }, actions) : null);
}
