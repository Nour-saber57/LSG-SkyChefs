// Shared pieces for HR cases that are not requests: contract renewals,
// disciplinary notices and complaints (badges and timelines).

import { el, formatDateTime } from "./core.js";
import { t } from "./i18n.js";
import { actorName } from "./pages/my-requests.js";

/** Status badge with the case type's own wording; colour follows the status. */
export function caseBadge(group, status) {
  return el("span", { class: `badge status-${status}`, text: t(`cases.${group}.status.${status}`) });
}

function eventText(item, group) {
  if (item.kind === "status_changed") return t("cases.event.status_changed", { status: t(`cases.${group}.status.${item.to_status}`) });
  if (["assigned", "document_added"].includes(item.kind)) return t(`cases.event.${item.kind}`, { name: item.body || "" });
  return t(`cases.event.${item.kind}`);
}

/** `staffView` shows staff names and internal entries (HR side). */
export function caseTimeline(items, group, { staffView = false } = {}) {
  const withBody = ["reply", "note", "status_changed", "employee_reply"];
  return el("ol", { class: "timeline" }, items.map((item) => el("li", { class: item.internal ? "internal" : "" },
    el("div", { class: "timeline-head" },
      el("span", { text: eventText(item, group) }),
      item.internal ? el("span", { class: "badge badge-internal", text: t("documents.internal") }) : null),
    el("div", { class: "muted small", text: `${staffView ? item.actor_name : actorName(item.actor_name)} · ${formatDateTime(item.created_at * 1000)}` }),
    item.body && withBody.includes(item.kind) ? el("div", { class: "timeline-body message-body", text: item.body }) : null)));
}

/** Case timestamps are epoch seconds. */
export const when = (seconds) => (seconds ? formatDateTime(seconds * 1000) : "—");

/**
 * Employee picker for HR forms: search by name or employee number, tick one
 * or several people. Returns { node, selected() }.
 */
export function employeePicker({ multiple = true, name = "employee_ids" } = {}) {
  const chosen = new Map();
  const box = el("input", { type: "search", placeholder: t("cases.pickerSearch"), "aria-label": t("cases.pickerSearch"), maxLength: 100 });
  const results = el("ul", { class: "picker-results" });
  const summary = el("p", { class: "muted small", "aria-live": "polite" });
  const describe = () => { summary.textContent = t("cases.pickerSelected", { count: chosen.size }); };
  async function search() {
    const { get, query } = await import("./core.js");
    try {
      const people = await get("/api/v1/admin/people" + query({ q: box.value.trim(), limit: 30 }));
      results.replaceChildren(...people.map((p) => {
        const control = el("input", { type: multiple ? "checkbox" : "radio", name, value: String(p.id), checked: chosen.has(p.id),
          onchange: (e) => {
            if (!multiple) chosen.clear();
            if (e.target.checked) chosen.set(p.id, p); else chosen.delete(p.id);
            describe();
          } });
        return el("li", {}, el("label", { class: "check" }, control,
          el("span", {}, p.name, " ", el("small", { class: "muted ltr", text: p.identity }), p.department ? el("small", { class: "muted", text: ` · ${p.department}` }) : null)));
      }));
      if (!people.length) results.replaceChildren(el("li", { class: "muted", text: t("common.empty") }));
    } catch (error) {
      results.replaceChildren(el("li", { class: "muted", text: error.message }));
    }
  }
  let typing;
  box.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(search, 300); });
  describe();
  search();
  return { node: el("div", { class: "picker" }, box, results, summary), selected: () => [...chosen.keys()] };
}
