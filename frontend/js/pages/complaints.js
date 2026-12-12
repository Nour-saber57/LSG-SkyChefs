// Employee complaints: submit, follow, answer HR's questions, add files.
// Complaints are not anonymous; the form says so plainly.

import {
  alertBox, api, card, documentList, drawer, el, emptyState, errorState, field, filePicker, fill, get, input, loading,
  onSubmit, param, post, section, setParam, textarea, toast, uploadFiles,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";
import { caseBadge, caseTimeline, when } from "../cases.js";

export async function render({ main }) {
  const list = el("div");
  const formHolder = el("div", { hidden: true });

  async function load() {
    fill(list, loading());
    try {
      const items = await get("/api/v1/complaints");
      fill(list, items.length
        ? el("ul", { class: "rows" }, items.map((c) => el("li", {},
            el("div", { class: "row-main" },
              el("button", { type: "button", class: "btn-link row-title", text: c.subject, onclick: () => open(c.id) }),
              el("span", { class: "row-sub" }, el("span", { class: "ltr", text: c.reference }), ` · ${when(c.created_at)}`)),
            el("div", { class: "row-end" }, caseBadge("complaint", c.status)))))
        : emptyState(t("complaints.none")));
    } catch (error) {
      fill(list, errorState(error, load));
    }
  }

  async function newForm() {
    const handlers = await get("/api/v1/complaints/handlers").catch(() => []);
    const files = filePicker("files");
    const form = el("form", { class: "form" },
      alertBox(t("complaints.notAnonymous"), "info"),
      field(t("complaints.subject"), input({ name: "subject", minLength: 3, maxLength: 200, required: true }), { required: true }),
      field(t("complaints.body"), textarea({ name: "body", minLength: 10, maxLength: 5000, rows: 6, required: true }), { required: true }),
      handlers.length ? el("details", { class: "more" }, el("summary", { text: t("complaints.concernsTitle") }),
        el("p", { class: "muted small", text: t("complaints.concernsHint") }),
        el("fieldset", { class: "choice" }, el("legend", { class: "sr-only", text: t("complaints.concernsTitle") }),
          handlers.map((h) => el("label", { class: "check" }, el("input", { type: "checkbox", name: "concerns", value: String(h.id) }),
            el("span", { text: h.name }))))) : null,
      field(`${t("services.attachments")} ${t("common.optional")}`, files, { hint: t("common.fileHint") }),
      el("div", { class: "form-actions" },
        el("button", { type: "submit", class: "btn btn-primary", text: t("complaints.submit") }),
        el("button", { type: "button", class: "btn btn-ghost", text: t("common.cancel"), onclick: () => { formHolder.hidden = true; } })));
    onSubmit(form, async (data) => {
      // One request: the complaint and its files are saved together.
      const created = await api("/api/v1/complaints", { method: "POST", body: data });
      formHolder.hidden = true;
      toast(t("complaints.sent", { reference: created.reference }));
      await load();
      open(created.id);
    });
    fill(formHolder, card(t("complaints.new"), form));
    formHolder.hidden = false;
    form.querySelector("input")?.focus();
  }

  async function open(id) {
    const panel = drawer(() => setParam("id", null));
    setParam("id", id);
    fill(panel.body, loading());
    const draw = async () => {
      const c = await get(`/api/v1/complaints/${id}`);
      panel.setHead(c.subject, caseBadge("complaint", c.status), el("span", { class: "ltr", text: c.reference }), when(c.created_at));
      const reply = el("form", { class: "form" },
        field(t("requests.replyLabel"), textarea({ name: "body", rows: 4, maxLength: 5000, required: true })),
        el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary btn-sm", text: t("requests.sendReply") })));
      onSubmit(reply, async (data) => {
        await post(`/api/v1/complaints/${id}/reply`, { body: data.get("body").trim() });
        toast(t("requests.replySent"));
        await Promise.all([draw(), load()]);
      });
      const files = filePicker();
      const upload = el("form", { class: "form" }, field(t("requests.attach"), files, { hint: t("common.fileHint") }),
        el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-secondary btn-sm", text: t("common.upload") })));
      onSubmit(upload, async () => {
        if (!files.files.length) return;
        const failures = await uploadFiles(`/api/v1/complaints/${id}/documents`, [...files.files]);
        if (failures.length) throw new Error(failures.map((f) => `${f.name}: ${f.error}`).join(" "));
        toast(t("requests.uploaded"));
        await draw();
      });
      fill(panel.body,
        c.status === "awaiting_clarification" ? alertBox(t("requests.clarificationAsked"), "warning") : null,
        c.can_reply ? section(t("requests.replyTitle"), reply) : null,
        c.resolution ? section(t("complaints.resolution"), el("p", { class: "message-body", text: c.resolution })) : null,
        section(t("complaints.body"), el("p", { class: "message-body", text: c.body })),
        section(t("requests.timeline"), caseTimeline(c.timeline, "complaint")),
        section(t("requests.documents"), documentList(c.documents),
          c.can_attach ? el("details", { class: "more" }, el("summary", { text: t("requests.attach") }), upload) : null));
    };
    try { await draw(); } catch (error) { fill(panel.body, alertBox(error.message, "error")); }
  }

  fill(main,
    pageHeader(t("nav.complaints"), t("complaints.intro"),
      el("button", { type: "button", class: "btn btn-primary", text: t("complaints.new"), onclick: newForm })),
    formHolder,
    el("section", { class: "card" }, list));
  await load();
  if (param("new") === "1") await newForm();
  if (param("id")) await open(Number(param("id")));
}
