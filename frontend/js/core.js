// Shared building blocks: API access, DOM helpers, formatting and UI pieces.
// All dynamic text is inserted with textContent (never innerHTML) to prevent XSS.

import { LOCALE, t } from "./i18n.js";

// ---------------------------------------------------------------- DOM

export const $ = (selector, root = document) => root.querySelector(selector);

export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    // A textarea has no value attribute: its initial value is its text.
    else if (key === "value" && tag === "textarea") node.textContent = value;
    else if (key.startsWith("on") && typeof value === "function") node.addEventListener(key.slice(2), value);
    else if (key in node && typeof value !== "string") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  append(node, children);
  return node;
}

function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

export function fill(node, ...children) {
  node.replaceChildren();
  append(node, children);
  return node;
}

export function icon(name) {
  // Small inline SVG icons (no external icon font).
  const paths = {
    home: "M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z",
    briefcase: "M9 4h6a1 1 0 0 1 1 1v2h4a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1h4V5a1 1 0 0 1 1-1zm1 3h4V6h-4z",
    inbox: "M4 4h16l1 9v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-6zm1.8 2-.7 6H9l1 2h4l1-2h3.9l-.7-6z",
    book: "M5 3h11a3 3 0 0 1 3 3v15H7a2 2 0 0 1-2-2zm2 14v2h10v-2z",
    star: "M12 2l3 7h7l-5.5 4.5L18.5 21 12 16.8 5.5 21l2-7.5L2 9h7z",
    bell: "M12 2a6 6 0 0 1 6 6v5l2 3v1H4v-1l2-3V8a6 6 0 0 1 6-6zm-2 18h4a2 2 0 0 1-4 0z",
    user: "M12 12a5 5 0 1 0 0-10 5 5 0 0 0 0 10zm0 2c-5 0-9 2.5-9 6v2h18v-2c0-3.5-4-6-9-6z",
    users: "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm8 0a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM1 20c0-3.3 3.6-6 8-6s8 2.7 8 6v1H1zm17.5-5.8c2.6.4 4.5 2.2 4.5 4.8v1h-4v-1c0-1.8-.2-3.3-.5-4.8z",
    grid: "M3 3h8v8H3zm10 0h8v8h-8zM3 13h8v8H3zm10 0h8v8h-8z",
    file: "M6 2h8l6 6v13a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1zm7 1.5V9h5.5z",
    cog: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8zm9 4-2.2.8a7 7 0 0 1-.6 1.5l1 2.1-2.1 2.1-2.1-1a7 7 0 0 1-1.5.6L12.8 21h-3l-.8-2.2a7 7 0 0 1-1.5-.6l-2.1 1-2.1-2.1 1-2.1a7 7 0 0 1-.6-1.5L1.5 13v-3l2.2-.8a7 7 0 0 1 .6-1.5l-1-2.1 2.1-2.1 2.1 1a7 7 0 0 1 1.5-.6L9.8 1.5h3l.8 2.2a7 7 0 0 1 1.5.6l2.1-1 2.1 2.1-1 2.1a7 7 0 0 1 .6 1.5L21 10z",
    chart: "M4 20V10h3v10zm6 0V4h3v16zm6 0v-7h3v7z",
    list: "M4 5h16v2H4zm0 6h16v2H4zm0 6h16v2H4z",
    bolt: "M13 2 4 14h6l-1 8 9-12h-6z",
    logout: "M10 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5v-2H5V5h5zm6 4-1.4 1.4 2.6 2.6H8v2h9.2l-2.6 2.6L16 17l5-5z",
    menu: "M3 6h18v2H3zm0 5h18v2H3zm0 5h18v2H3z",
    plane: "M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5z",
    calendar: "M7 2v2H4a1 1 0 0 0-1 1v15a1 1 0 0 0 1 1h16a1 1 0 0 0 1-1V5a1 1 0 0 0-1-1h-3V2h-2v2H9V2zm-2 8h14v9H5z",
    shield: "M12 2 4 5v6c0 5 3.4 9.4 8 11 4.6-1.6 8-6 8-11V5z",
    clock: "M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20zm1 5h-2v6l5 3 1-1.7-4-2.3z",
    alert: "M12 2 1 21h22zm-1 7h2v6h-2zm0 8h2v2h-2z",
    userPlus: "M9 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm-7 8c0-3.3 3.1-6 7-6s7 2.7 7 6v1H2zm17-12V5h-2v3h-3v2h3v3h2v-3h3V8z",
    spark: "M12 2l2.4 7.6L22 12l-7.6 2.4L12 22l-2.4-7.6L2 12l7.6-2.4z",
    search: "M10 3a7 7 0 0 1 5.6 11.2l5.1 5.1-1.4 1.4-5.1-5.1A7 7 0 1 1 10 3zm0 2a5 5 0 1 0 0 10 5 5 0 0 0 0-10z",
    check: "M9 16.2 4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4z",
    paperclip: "M16.5 6.5 8.4 14.6a1.5 1.5 0 1 0 2.1 2.1l8.1-8.1a3.5 3.5 0 1 0-5-5L5.4 11.8a5.5 5.5 0 0 0 7.8 7.8l6.1-6.1-1.4-1.4-6.1 6.1a3.5 3.5 0 0 1-5-5l8.2-8.2a1.5 1.5 0 0 1 2.1 2.1l-8.1 8.1-.7-.7 8.1-8.1z",
  };
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "icon");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", paths[name] || paths.file);
  svg.append(path);
  return svg;
}

// ---------------------------------------------------------------- API

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

let csrfToken = null;
let leavingPage = false;
window.addEventListener("pagehide", () => { leavingPage = true; });
window.addEventListener("beforeunload", () => { leavingPage = true; });
window.addEventListener("pageshow", () => { leavingPage = false; });

async function csrf(refresh = false) {
  if (!csrfToken || refresh) {
    const response = await fetch("/api/v1/auth/csrf", { credentials: "same-origin", cache: "no-store" });
    if (response.status === 401) return expired();
    csrfToken = (await response.json()).csrf_token;
  }
  return csrfToken;
}

function expired() {
  location.replace("/?expired=1");
  throw new ApiError(t("common.sessionExpired"), 401);
}

function errorMessage(body, status) {
  const detail = body?.detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg).filter(Boolean).join(" ") || t("common.error");
  if (typeof detail === "string" && status < 500) return detail;
  return status >= 500 ? (typeof detail === "string" ? detail : t("common.error")) : t("common.error");
}

export async function api(path, { method = "GET", body, raw = false } = {}) {
  const attempt = async (refreshToken) => {
    const options = { method, credentials: "same-origin", cache: "no-store", headers: {} };
    if (method !== "GET") options.headers["X-CSRF-Token"] = await csrf(refreshToken);
    if (body instanceof FormData) options.body = body;
    else if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetch(path, options);
    } catch {
      // Leaving the page aborts requests in flight: that is not an error the
      // user needs to see (audit F-17). Never settle; the page is going away.
      if (leavingPage) return new Promise(() => {});
      throw new ApiError(t("common.networkError"), 0);
    }
    if (response.status === 401) return expired();
    if (response.status === 403 && response.headers.get("X-Password-Change-Required")) {
      location.replace("/change-password");
      throw new ApiError(t("profile.mustChange"), 403);
    }
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      const error = new ApiError(errorMessage(data, response.status), response.status);
      error.csrf = response.headers.get("X-CSRF-Invalid") === "1" && !refreshToken;
      throw error;
    }
    if (raw) return response;
    return response.status === 204 ? null : response.json();
  };
  try {
    return await attempt(false);
  } catch (error) {
    if (error.csrf) return attempt(true); // token changed (e.g. server restart): retry once
    throw error;
  }
}

export const get = (path) => api(path);
export const post = (path, body) => api(path, { method: "POST", body });
export const put = (path, body) => api(path, { method: "PUT", body });
export const patch = (path, body) => api(path, { method: "PATCH", body });
export const del = (path) => api(path, { method: "DELETE" });

export function query(params) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "" || value === false) continue;
    if (Array.isArray(value)) value.forEach((v) => search.append(key, v));
    else search.set(key, value);
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export function param(name) {
  return new URLSearchParams(location.search).get(name);
}

export function setParam(name, value) {
  const url = new URL(location.href);
  if (value === null || value === undefined || value === "") url.searchParams.delete(name);
  else url.searchParams.set(name, value);
  history.replaceState(null, "", url);
}

// ---------------------------------------------------------------- Formatting

const dateTimeFormat = new Intl.DateTimeFormat(LOCALE, { dateStyle: "medium", timeStyle: "short", timeZone: "Africa/Cairo" });
const dateFormat = new Intl.DateTimeFormat(LOCALE, { dateStyle: "medium", timeZone: "Africa/Cairo" });
const dayFormat = new Intl.DateTimeFormat(LOCALE, { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

export const formatDateTime = (value) => (value ? dateTimeFormat.format(new Date(value)) : "—");
export const formatDate = (value) => (value ? dateFormat.format(new Date(value)) : "—");
// A calendar day such as "2026-12-20" (no time zone shift).
export const formatDay = (value) => (value ? dayFormat.format(new Date(`${value}T12:00:00Z`)) : "—");
export const formatNumber = (value) => new Intl.NumberFormat(LOCALE).format(value ?? 0);

export function formatSize(bytes) {
  if (bytes < 1024 * 1024) return t("documents.kb", { value: Math.max(1, Math.round(bytes / 1024)) });
  return t("documents.mb", { value: (bytes / 1024 / 1024).toFixed(1) });
}

export function todayInCairo() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Cairo" }).format(new Date());
}

// ---------------------------------------------------------------- UI pieces

export function statusBadge(status) {
  return el("span", { class: `badge status-${status}`, text: t(`status.${status}`) });
}

export function priorityBadge(priority) {
  return el("span", { class: `badge priority-${priority}`, text: t(`priority.${priority}`) });
}

export function toast(message, kind = "success") {
  const region = $("#toasts");
  const item = el("div", { class: `toast toast-${kind}`, role: kind === "error" ? "alert" : "status", text: message });
  region.append(item);
  setTimeout(() => item.classList.add("leaving"), 4500);
  setTimeout(() => item.remove(), 5000);
}

export function alertBox(message, kind = "info") {
  return el("div", { class: `alert alert-${kind}`, role: kind === "error" ? "alert" : "status", text: message });
}

export const loading = () => el("div", { class: "skeleton", role: "status", "aria-label": t("common.loading") },
  el("span"), el("span"), el("span"), el("span"));

export const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** Count numbers up from zero for elements created with countUp(). */
export function countUp(value, format = formatNumber) {
  const node = el("span", { text: format(0) });
  node.dataset.target = String(value ?? 0);
  if (reducedMotion() || !value) { node.textContent = format(value ?? 0); return node; }
  const start = performance.now();
  const duration = 900;
  const tick = (now) => {
    const p = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - p, 3);
    node.textContent = format(p < 1 ? Math.round(value * eased) : value);
    if (p < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
  return node;
}

/** Fade the direct children of `container` in, one after another. */
export function stagger(container) {
  [...container.children].forEach((child, i) => child.style.setProperty("--i", String(i)));
  container.classList.remove("page-enter");
  void container.offsetWidth; // restart the animation
  container.classList.add("page-enter");
  return container;
}

/** The provisional brand mark (same drawing as the sign-in page). */
export function logo(className = "brand-logo") {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("class", className);
  svg.setAttribute("aria-hidden", "true");
  const circle = document.createElementNS(ns, "circle");
  for (const [k, v] of Object.entries({ cx: 50, cy: 50, r: 48, fill: "#0a2559", stroke: "#ffffff", "stroke-opacity": ".25", "stroke-width": 3 })) circle.setAttribute(k, v);
  svg.append(circle);
  for (const [x1, y] of [[54, 22], [38, 34], [22, 47], [38, 60], [54, 73]]) {
    const line = document.createElementNS(ns, "line");
    for (const [k, v] of Object.entries({ x1, y1: y, x2: 98, y2: y, stroke: "#f5a623", "stroke-width": 5 })) line.setAttribute(k, v);
    svg.append(line);
  }
  return svg;
}
export const emptyState = (message = t("common.empty"), action = null) => el("div", { class: "empty" }, el("p", { text: message }), action);

export function errorState(error, retry) {
  return el("div", { class: "empty error" }, el("p", { text: error?.message || t("common.error") }),
    retry ? el("button", { type: "button", class: "btn btn-secondary", text: t("common.retry"), onclick: retry }) : null);
}

export function pager(data, onPage) {
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  if (data.total <= data.page_size && data.page === 1) return null;
  return el("nav", { class: "pager", "aria-label": t("common.page", { page: data.page, pages, total: data.total }) },
    el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("common.previous"), disabled: data.page <= 1, onclick: () => onPage(data.page - 1) }),
    el("span", { class: "muted", text: t("common.page", { page: data.page, pages, total: formatNumber(data.total) }) }),
    el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("common.next"), disabled: data.page >= pages, onclick: () => onPage(data.page + 1) }));
}

let fieldCounter = 0;

/** A labelled form control. `control` is an element; returns a wrapper. */
export function field(labelText, control, { hint, required, wide } = {}) {
  if (!control.id) control.id = `f${++fieldCounter}`;
  const hintNode = hint ? el("small", { class: "hint", id: `${control.id}-hint`, text: hint }) : null;
  if (hintNode) control.setAttribute("aria-describedby", hintNode.id);
  if (required) control.required = true;
  return el("div", { class: `field${wide ? " wide" : ""}` },
    el("label", { for: control.id }, labelText, required ? el("span", { class: "req", "aria-hidden": "true", text: " *" }) : null),
    control, hintNode);
}

export function input(props = {}) {
  return el("input", { type: "text", ...props });
}

export function textarea(props = {}) {
  return el("textarea", { rows: 4, ...props });
}

export function select(options, value, props = {}) {
  const node = el("select", props, options.map(([v, label]) => el("option", { value: String(v), text: label })));
  if (value !== undefined && value !== null) node.value = String(value);
  return node;
}

export function table(headers, rows, { caption } = {}) {
  return el("div", { class: "table-wrap" }, el("table", { class: "table" },
    caption ? el("caption", { class: "sr-only", text: caption }) : null,
    el("thead", {}, el("tr", {}, headers.map((h) => el("th", { scope: "col", text: h })))),
    el("tbody", {}, rows)));
}

/**
 * Wire a form: prevents double submission, shows errors next to the form,
 * and re-enables controls afterwards.
 */
export function onSubmit(form, handler) {
  const message = el("div", { class: "form-message", "aria-live": "polite" });
  form.append(message);
  let busy = false;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy) return;
    if (!form.reportValidity()) return;
    busy = true;
    fill(message);
    const buttons = [...form.querySelectorAll("button")];
    buttons.forEach((b) => { b.disabled = true; });
    form.setAttribute("aria-busy", "true");
    try {
      await handler(new FormData(form), message);
    } catch (error) {
      fill(message, alertBox(error.message, "error"));
    } finally {
      busy = false;
      buttons.forEach((b) => { b.disabled = false; });
      form.removeAttribute("aria-busy");
    }
  });
  return message;
}

export function modal({ title, body, actions = [], wide = false }) {
  const dialog = el("dialog", { class: `modal${wide ? " modal-wide" : ""}`, "aria-labelledby": "modal-title" });
  const close = () => { dialog.close(); dialog.remove(); };
  fill(dialog,
    el("div", { class: "modal-head" }, el("h2", { id: "modal-title", text: title }),
      el("button", { type: "button", class: "btn-icon", "aria-label": t("app.close"), onclick: close, text: "×" })),
    el("div", { class: "modal-body" }, body),
    actions.length ? el("div", { class: "modal-actions" }, actions) : null);
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  return { dialog, close };
}

export function confirmDialog({ title, message, confirmLabel = t("common.confirm"), danger = false }) {
  return new Promise((resolve) => {
    let answered = false;
    const finish = (value) => { if (!answered) { answered = true; resolve(value); } handle.close(); };
    const handle = modal({
      title,
      body: el("p", { text: message }),
      actions: [
        el("button", { type: "button", class: "btn btn-secondary", text: t("common.cancel"), onclick: () => finish(false) }),
        el("button", { type: "button", class: `btn ${danger ? "btn-danger" : "btn-primary"}`, text: confirmLabel, onclick: () => finish(true) }),
      ],
    });
    handle.dialog.addEventListener("close", () => { if (!answered) { answered = true; resolve(false); } });
  });
}

export function card(title, ...children) {
  return el("section", { class: "card" }, title ? el("h2", { class: "card-title", text: title }) : null, children);
}

export function stat(labelText, value, hint, tone = "") {
  return el("div", { class: `kpi${tone === "tone-danger" && value ? " attention" : ""}` },
    el("span", { class: "kpi-value", text: value === null || value === undefined ? "—" : formatNumber(value) }),
    el("span", { class: "kpi-label", text: labelText }),
    hint ? el("span", { class: "muted small", text: hint }) : null);
}

export function documentList(documents, { onRemove } = {}) {
  if (!documents?.length) return el("p", { class: "muted", text: t("requests.noDocuments") });
  return el("ul", { class: "doc-list" }, documents.map((doc) => el("li", {},
    icon("file"),
    el("div", { class: "doc-main" },
      el("a", { href: doc.download_url, text: doc.name, download: "" }),
      el("span", { class: "muted small", text: [formatSize(doc.size), doc.description, formatDateTime(doc.created_at)].filter(Boolean).join(" · ") }),
      doc.internal ? el("span", { class: "badge badge-internal", text: t("documents.internal") }) : null),
    onRemove ? el("button", { type: "button", class: "btn btn-link danger", text: t("common.remove"), onclick: () => onRemove(doc) }) : null)));
}

/** File picker that can hold several files before upload. */
export function filePicker(name = "files") {
  const control = el("input", { type: "file", name, multiple: true, accept: ".pdf,.doc,.docx,.jpg,.jpeg,.png,.webp" });
  return control;
}

export async function uploadFiles(path, files, extra = {}) {
  const failures = [];
  for (const file of files) {
    const body = new FormData();
    body.append("file", file);
    for (const [k, v] of Object.entries(extra)) body.append(k, v);
    try {
      await api(path, { method: "POST", body });
    } catch (error) {
      failures.push({ name: file.name, error: error.message });
    }
  }
  return failures;
}

// ---------------------------------------------------------------- Redesign components

/** A quiet number tile. `attention` turns it red only when something needs action. */
export function kpi(labelText, value, { href, attention = false, hint, iconName, tone, format } = {}) {
  const tag = href ? "a" : "div";
  const classes = ["kpi", attention && value ? "attention" : "", tone || ""].join(" ").trim();
  return el(tag, { class: classes, href },
    iconName ? el("span", { class: "kpi-icon", "aria-hidden": "true" }, icon(iconName)) : null,
    el("span", { class: "kpi-value" }, value === null || value === undefined ? "—" : countUp(value, format)),
    el("span", { class: "kpi-label", text: labelText }),
    hint ? el("span", { class: "kpi-hint", text: hint }) : null);
}

export function searchBox(placeholder, value = "") {
  const control = el("input", { type: "search", value, placeholder, "aria-label": placeholder, maxLength: 100 });
  return { node: el("div", { class: "search" }, icon("search"), control), input: control };
}

/** Pill-shaped quick views (e.g. Open / Overdue / Mine). */
export function segments(options, current, onChange) {
  const node = el("div", { class: "segments", role: "tablist" });
  const draw = (value) => fill(node, options.map(([key, labelText, count]) => el("button", {
    type: "button", role: "tab", class: `segment${key === value ? " active" : ""}`, "aria-selected": String(key === value),
    onclick: () => { draw(key); onChange(key); },
  }, labelText, count !== undefined && count !== null ? el("span", { class: "count", text: formatNumber(count) }) : null)));
  draw(current);
  return node;
}

let openDrawer = null;

/**
 * Side panel for details, so the list behind it keeps its place.
 * Returns { body, setHead(title, ...meta), close }.
 */
export function drawer(onClose) {
  if (openDrawer) openDrawer.close();
  const title = el("h2", { id: "drawer-title" });
  const meta = el("div", { class: "meta-row" });
  const body = el("div", { class: "drawer-body" });
  const dialog = el("dialog", { class: "drawer", "aria-labelledby": "drawer-title" });
  const close = () => { if (dialog.open) dialog.close(); };
  fill(dialog,
    el("div", { class: "drawer-head" }, el("div", {}, title, meta),
      el("button", { type: "button", class: "btn-icon", "aria-label": t("app.close"), text: "×", onclick: close })),
    body);
  dialog.addEventListener("close", () => { dialog.remove(); openDrawer = null; if (onClose) onClose(); });
  dialog.addEventListener("click", (event) => { if (event.target === dialog) close(); }); // click on the backdrop
  document.body.append(dialog);
  dialog.showModal();
  const handle = {
    body,
    close,
    setHead(text, ...metaNodes) { title.textContent = text; fill(meta, metaNodes); },
  };
  openDrawer = handle;
  return handle;
}

export function section(titleText, ...children) {
  return el("section", { class: "card" }, titleText ? el("h3", { class: "card-title", text: titleText }) : null, children);
}

export function dateChip(isoDay) {
  if (!isoDay) return null;
  const date = new Date(`${isoDay}T12:00:00Z`);
  return el("span", { class: "date-chip", "aria-hidden": "true" },
    el("strong", { text: new Intl.DateTimeFormat(LOCALE, { day: "numeric", timeZone: "UTC" }).format(date) }),
    el("small", { text: new Intl.DateTimeFormat(LOCALE, { month: "short", timeZone: "UTC" }).format(date) }));
}
