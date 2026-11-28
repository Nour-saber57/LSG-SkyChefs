// Employees only view activities and programs addressed to them.

import { el, emptyState, errorState, field, fill, formatDay, get, input, loading, pager, param, query } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

export async function render({ main }) {
  let when = "upcoming";
  const list = el("div", { class: "card-list" });
  const tabs = el("div", { class: "tabs", role: "tablist" });
  const search = input({ type: "search", name: "q", maxLength: 100, placeholder: t("common.search") });
  const searchForm = el("form", { class: "search-form", role: "search" }, field(t("common.search"), search),
    el("button", { type: "submit", class: "btn btn-secondary", text: t("common.search") }));
  searchForm.addEventListener("submit", (e) => { e.preventDefault(); load(1); });

  function drawTabs() {
    fill(tabs, ["upcoming", "past"].map((w) => el("button", { type: "button", role: "tab", class: `tab${w === when ? " active" : ""}`,
      "aria-selected": String(w === when), text: t(`activities.${w}`), onclick: () => { when = w; drawTabs(); load(1); } })));
  }

  async function load(page = 1) {
    fill(list, loading());
    try {
      const data = await get("/api/v1/activities" + query({ when, q: search.value.trim(), page, page_size: 12 }));
      fill(list, data.items.length ? data.items.map((a) => el("article", { class: `card activity-card${String(a.id) === param("id") ? " highlight" : ""}` },
        el("span", { class: `badge kind-${a.kind}`, text: t(`activities.${a.kind}`) }),
        el("h2", { class: "card-title", text: a.title }),
        el("p", { class: "meta", text: [formatDay(a.start_date), a.end_date !== a.start_date ? `${t("common.to")} ${formatDay(a.end_date)}` : null, a.location].filter(Boolean).join(" · ") }),
        el("p", { class: "message-body", text: a.description }))) : emptyState(t("activities.none")), pager(data, load));
    } catch (error) {
      fill(list, errorState(error, () => load(page)));
    }
  }

  fill(main, pageHeader(t("nav.activities")), el("div", { class: "toolbar" }, tabs, searchForm), list);
  drawTabs();
  await load(1);
}
