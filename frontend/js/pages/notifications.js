import { card, el, emptyState, errorState, fill, get, loading, pager, post } from "../core.js";
import { t } from "../i18n.js";
import { notificationItem, pageHeader, refresh } from "../layout.js";

export async function render({ main }) {
  const list = el("div");
  async function load(page = 1) {
    fill(list, loading());
    try {
      const data = await get(`/api/v1/notifications?page=${page}&page_size=20`);
      fill(list, data.items.length ? el("ol", { class: "notification-list" }, data.items.map(notificationItem)) : emptyState(t("notifications.none")),
        pager(data, load));
    } catch (error) {
      fill(list, errorState(error, () => load(page)));
    }
  }
  const markAll = el("button", { type: "button", class: "btn btn-secondary", text: t("notifications.markAll"), onclick: async () => {
    await post("/api/v1/notifications/read-all");
    await Promise.all([load(), refresh()]);
  } });
  fill(main, pageHeader(t("notifications.title"), null, markAll), card(null, list));
  await load(1);
}
