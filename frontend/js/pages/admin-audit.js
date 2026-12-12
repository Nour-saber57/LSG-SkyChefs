import { card, el, emptyState, errorState, field, fill, formatDateTime, get, loading, pager, query, select, table } from "../core.js";
import { label, t } from "../i18n.js";
import { pageHeader } from "../layout.js";

const ACTIONS = ["auth.login", "auth.login_failed", "request.created", "request.approved", "request.rejected", "request.responded",
  "request.assigned", "account.created", "account.deactivated", "account.password_reset", "document.uploaded", "document.downloaded",
  "course.created", "activity.created", "settings.updated", "permissions.updated", "survey.published", "contract.created",
  "contract.status_changed", "disciplinary.created", "disciplinary.viewed", "disciplinary.collected", "complaint.created",
  "complaint.viewed", "complaint.status_changed"];

export async function render({ main }) {
  const action = select([["", t("common.all")], ...ACTIONS.map((a) => [a, label("audit_actions", a)])], "", { name: "action" });
  const form = el("form", { class: "filters" }, field(t("audit.filter"), action),
    el("div", { class: "filter-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.apply") })));
  const results = el("div");
  async function load(page = 1) {
    fill(results, loading());
    try {
      const data = await get("/api/v1/admin/audit-logs" + query({ action: action.value, page, page_size: 50 }));
      fill(results, data.items.length ? table([t("audit.when"), t("audit.who"), t("audit.action"), t("audit.record"), t("audit.ip")],
        data.items.map((row) => el("tr", {},
          el("td", { text: formatDateTime(row.created_at) }),
          el("td", { text: row.actor_name || row.details.identity || t("common.system") }),
          el("td", { text: label("audit_actions", row.action) }),
          el("td", { text: row.details.reference || row.details.name || row.details.title || (row.entity_type ? `${row.entity_type} #${row.entity_id}` : "—") }),
          el("td", { dir: "ltr", text: row.ip_address || "—" }))))
        : emptyState(), pager(data, load));
    } catch (error) { fill(results, errorState(error, () => load(page))); }
  }
  form.addEventListener("submit", (e) => { e.preventDefault(); load(1); });
  fill(main, pageHeader(t("audit.title")), card(null, form, results));
  await load(1);
}
