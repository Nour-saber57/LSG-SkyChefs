import { card, confirmDialog, del, el, emptyState, errorState, field, fill, formatDateTime, formatSize, get, input, loading, pager, query, select, table, toast } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

export async function render({ main }) {
  const filters = el("form", { class: "filters" },
    field(t("common.search"), input({ type: "search", name: "q", maxLength: 100 }), { wide: true }),
    field(t("documents.type"), select([["", t("common.all")], ["request", t("documents.requestType")], ["course", t("documents.courseType")]], "", { name: "kind" })),
    el("label", { class: "check" }, el("input", { type: "checkbox", name: "include_removed", value: "true" }), el("span", { text: t("documents.showRemoved") })),
    el("div", { class: "filter-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.apply") })));
  const results = el("div");
  let page = 1;
  async function load(p = page) {
    page = p;
    fill(results, loading());
    try {
      const data = await get("/api/v1/admin/documents" + query({ ...Object.fromEntries(new FormData(filters)), page, page_size: 25 }));
      fill(results, data.items.length ? table(
        [t("documents.name"), t("documents.reference"), t("admin.employee"), t("documents.uploadedBy"), t("documents.size"), t("common.date"), t("common.actions")],
        data.items.map((d) => el("tr", { class: d.removed ? "row-muted" : "" },
          el("td", {}, d.removed ? el("span", { text: d.name }) : el("a", { href: d.download_url, download: "", text: d.name }),
            d.description ? el("span", { class: "muted small block", text: d.description }) : null,
            d.internal ? el("span", { class: "badge badge-internal", text: t("documents.internal") }) : null,
            d.removed ? el("span", { class: "badge status-cancelled", text: t("documents.removed") }) : null),
          el("td", {}, d.request_id ? el("a", { href: `/admin/requests?id=${d.request_id}`, text: d.reference }) : d.course_id ? el("a", { href: `/admin/courses?id=${d.course_id}`, text: t("documents.courseType") }) : "—"),
          el("td", { text: d.employee_name || "—" }), el("td", { text: d.uploaded_by_name || "—" }),
          el("td", { text: formatSize(d.size) }), el("td", { text: formatDateTime(d.created_at) }),
          el("td", {}, d.removed ? null : el("button", { type: "button", class: "btn btn-link danger", text: t("common.remove"), onclick: async () => {
            if (!(await confirmDialog({ title: t("common.remove"), message: t("documents.removeConfirm", { name: d.name }), danger: true }))) return;
            await del(`/api/v1/admin/documents/${d.id}`); toast(t("common.saved")); load();
          } })))))
        : emptyState(), pager(data, load));
    } catch (error) { fill(results, errorState(error, () => load())); }
  }
  filters.addEventListener("submit", (e) => { e.preventDefault(); load(1); });
  fill(main, pageHeader(t("nav.documents")), card(null, filters, results));
  await load(1);
}
