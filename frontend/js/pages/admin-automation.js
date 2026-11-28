import { alertBox, card, el, emptyState, fill, formatDateTime, get, loading, pager, post, query, stat, table, toast } from "../core.js";
import { label, t } from "../i18n.js";
import { pageHeader } from "../layout.js";

export async function render({ main }) {
  const body = el("div");
  async function load() {
    fill(body, loading());
    const o = await get("/api/v1/admin/automation/overview");
    const failed = await get("/api/v1/admin/automation/jobs?status=failed&page_size=10");
    const deliveries = el("div");
    const loadDeliveries = async (page = 1) => {
      const data = await get("/api/v1/admin/automation/deliveries" + query({ page, page_size: 15 }));
      fill(deliveries, data.items.length ? table([t("common.date"), t("automation.channels"), t("common.name"), t("common.status")],
        data.items.map((d) => el("tr", {}, el("td", { text: formatDateTime(d.created_at) }),
          el("td", { text: `${t(`automation.${d.channel}`)} · ${d.destination}` }), el("td", { text: d.title }),
          el("td", {}, el("span", { class: `badge delivery-${d.status}`, text: t(d.status === "pending" ? "automation.pendingDelivery" : `automation.${d.status}`) })))))
        : emptyState(), pager(data, loadDeliveries));
    };
    const modeText = (mode) => t(`automation.${mode}`);
    fill(body,
      alertBox(t("automation.rules"), "info"),
      el("div", { class: "stat-grid" },
        stat(t("automation.queued"), o.jobs.queued || 0), stat(t("automation.running"), o.jobs.running || 0),
        stat(t("automation.done"), o.jobs.done || 0, null, "tone-success"), stat(t("automation.failed"), o.jobs.failed || 0, null, o.jobs.failed ? "tone-danger" : ""),
        el("div", { class: "stat" }, el("span", { class: "stat-value small-value", text: o.last_run_at ? formatDateTime(o.last_run_at) : t("automation.never") }),
          el("span", { class: "stat-label", text: t("automation.lastRun") }))),
      el("div", { class: "grid-2" },
        card(t("automation.channels"), el("ul", { class: "feed" },
          el("li", { text: t("automation.inApp") }),
          el("li", { text: `${t("automation.email")}: ${modeText(o.channels.email)}` }),
          el("li", { text: `${t("automation.sms")}: ${modeText(o.channels.sms)}` }))),
        card(t("automation.periodic"), el("ul", { class: "feed" }, o.periodic.map((p) =>
          el("li", { text: `${label("automation.kinds", p.kind)} — ${t("automation.every", { minutes: Math.round(p.interval_seconds / 60) })}` }))))),
      failed.items.length ? card(t("automation.failed"), table([t("common.name"), t("common.date"), t("common.status"), t("common.actions")],
        failed.items.map((j) => el("tr", {}, el("td", { text: label("automation.kinds", j.kind) }), el("td", { text: formatDateTime(j.finished_at) }),
          el("td", { class: "small", text: j.last_error || "" }),
          el("td", {}, el("button", { type: "button", class: "btn btn-secondary btn-sm", text: t("automation.retry"), onclick: async () => {
            await post(`/api/v1/admin/automation/jobs/${j.id}/retry`); toast(t("common.saved")); load();
          } })))))) : null,
      card(t("automation.runs"), o.recent_runs.length ? table([t("common.date"), t("common.name"), t("common.status"), t("common.details")],
        o.recent_runs.map((r) => el("tr", {}, el("td", { text: formatDateTime(r.finished_at) }), el("td", { text: label("automation.kinds", r.kind) }),
          el("td", {}, el("span", { class: `badge ${r.status === "success" ? "status-approved" : "status-rejected"}`, text: r.status === "success" ? t("automation.done") : t("automation.failed") })),
          el("td", { class: "small", dir: "ltr", text: r.message }))))
        : emptyState()),
      card(t("automation.deliveries"), deliveries));
    await loadDeliveries(1);
  }
  const run = el("button", { type: "button", class: "btn btn-primary", text: t("automation.runNow"), onclick: async () => {
    run.disabled = true;
    try {
      const result = await post("/api/v1/admin/automation/run");
      toast(t("automation.ran", { summary: `${result.succeeded} / ${result.failed}` }));
      await load();
    } catch (error) { toast(error.message, "error"); } finally { run.disabled = false; }
  } });
  fill(main, pageHeader(t("automation.title"), null, run), body);
  await load();
}
