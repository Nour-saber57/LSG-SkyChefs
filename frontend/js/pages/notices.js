// Notices from HR to the employee: contract renewal notices and private
// "please collect a document at HR" notices. Confirming only means "I saw it".

import { alertBox, documentList, el, emptyState, errorState, fill, get, loading, param, post, section, toast } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";
import { caseBadge, caseTimeline, when } from "../cases.js";

export async function render({ main }) {
  const contractsBox = el("div");
  const noticesBox = el("div");

  async function loadContracts() {
    fill(contractsBox, loading());
    try {
      const items = await get("/api/v1/contracts");
      fill(contractsBox, items.length ? items.map(contractCard) : emptyState(t("notices.noContracts")));
      const focus = param("id") && location.pathname === "/contracts" && contractsBox.querySelector(`[data-id="${param("id")}"]`);
      if (focus) focus.scrollIntoView({ block: "start" });
    } catch (error) { fill(contractsBox, errorState(error, loadContracts)); }
  }

  async function loadNotices() {
    fill(noticesBox, loading());
    try {
      const items = await get("/api/v1/notices");
      fill(noticesBox, items.length ? items.map(noticeCard) : emptyState(t("notices.noNotices")));
    } catch (error) { fill(noticesBox, errorState(error, loadNotices)); }
  }

  function ackButton(url, reload) {
    return el("button", { type: "button", class: "btn btn-primary btn-sm", text: t("notices.acknowledge"), onclick: async (e) => {
      e.target.disabled = true;
      try { await post(url); toast(t("notices.acknowledged")); await reload(); } catch (error) { e.target.disabled = false; toast(error.message, "error"); }
    } });
  }

  function contractCard(c) {
    return el("article", { class: "card notice-card", dataset: { id: c.id } },
      el("div", { class: "notice-head" }, el("h3", { class: "card-title", text: t("notices.contractTitle") }), caseBadge("contract", c.status)),
      el("p", { class: "muted small" }, el("span", { class: "ltr", text: c.reference }), ` · ${when(c.notified_at)}`),
      el("p", { class: "message-body", text: c.notice }),
      c.message ? el("p", { class: "message-body", text: c.message }) : null,
      c.contract_end_date ? el("p", { class: "muted", text: `${t("notices.contractEnd")}: ${c.contract_end_date}` }) : null,
      c.documents.length ? documentList(c.documents) : null,
      c.can_acknowledge ? [el("p", { class: "hint", text: t("notices.ackMeaning") }), ackButton(`/api/v1/contracts/${c.id}/acknowledge`, loadContracts)]
        : c.acknowledged_at ? el("p", { class: "muted small", text: t("notices.youAcknowledged", { date: when(c.acknowledged_at) }) }) : null,
      el("details", { class: "more" }, el("summary", { text: t("requests.timeline") }), caseTimeline(c.timeline, "contract")));
  }

  function noticeCard(n) {
    const state = n.collected_at ? t("notices.collectedOn", { date: when(n.collected_at) })
      : n.acknowledged_at ? t("notices.youAcknowledged", { date: when(n.acknowledged_at) }) : null;
    return el("article", { class: "card notice-card" },
      el("div", { class: "notice-head" }, el("h3", { class: "card-title", text: t("notices.documentTitle") }), caseBadge("disciplinary", n.status)),
      el("p", { class: "muted small" }, el("span", { class: "ltr", text: n.reference }), ` · ${when(n.notified_at)}`),
      el("p", { class: "message-body", text: n.notice }),
      n.can_acknowledge ? [el("p", { class: "hint", text: t("notices.ackMeaning") }), ackButton(`/api/v1/notices/${n.id}/acknowledge`, loadNotices)] : null,
      state ? el("p", { class: "muted small", text: state }) : null);
  }

  fill(main,
    pageHeader(t("nav.notices"), t("notices.intro")),
    alertBox(t("notices.privacy"), "info"),
    section(t("notices.contracts"), contractsBox),
    section(t("notices.documents"), noticesBox));
  await Promise.all([loadContracts(), loadNotices()]);
}
