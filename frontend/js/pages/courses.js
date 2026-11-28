import { alertBox, card, documentList, el, emptyState, errorState, field, fill, formatDay, get, loading, onSubmit, pager, param, put, query, textarea, toast } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

export async function render({ main }) {
  let when = "upcoming";
  const list = el("div", { class: "card-list" });
  const tabs = el("div", { class: "tabs", role: "tablist" });

  function drawTabs() {
    fill(tabs, ["upcoming", "past"].map((w) => el("button", { type: "button", role: "tab", class: `tab${w === when ? " active" : ""}`,
      "aria-selected": String(w === when), text: t(`courses.${w}`), onclick: () => { when = w; drawTabs(); load(1); } })));
  }

  async function load(page = 1) {
    fill(list, loading());
    try {
      const data = await get("/api/v1/courses" + query({ when, page, page_size: 10 }));
      fill(list, data.items.length ? data.items.map(courseCard) : emptyState(t("courses.none")), pager(data, load));
      const focus = param("id") && list.querySelector(`[data-course="${param("id")}"]`);
      if (focus) focus.scrollIntoView({ block: "start" });
    } catch (error) {
      fill(list, errorState(error, () => load(page)));
    }
  }

  function courseCard(course) {
    const article = el("article", { class: "card course-card", dataset: { course: course.id } });
    const status = el("p", { class: "muted" });
    const describe = (c) => {
      status.textContent = c.decision
        ? t("courses.yourResponse", { response: t(c.decision === "enrolled" ? "courses.accepted" : "courses.declined") }) + (c.reason ? ` — ${c.reason}` : "")
        : t("courses.noResponse");
    };
    describe(course);
    let form = null;
    if (course.responses_closed) {
      form = alertBox(t("courses.closed"), "info");
    } else {
      const reason = textarea({ name: "reason", rows: 3, maxLength: 2000, value: course.decision === "excused" ? course.reason || "" : "" });
      const reasonField = field(t("courses.reason"), reason, { required: false });
      reasonField.hidden = course.decision !== "excused";
      const decision = el("fieldset", { class: "choice" },
        el("legend", { class: "sr-only", text: t("courses.yourResponse", { response: "" }) }),
        ["enrolled", "excused"].map((value) => el("label", { class: "radio" },
          el("input", { type: "radio", name: "decision", value, checked: course.decision === value, required: true,
            onchange: () => { reasonField.hidden = value !== "excused"; reason.required = value === "excused"; } }),
          el("span", { text: t(value === "enrolled" ? "courses.accept" : "courses.decline") }))));
      reason.required = course.decision === "excused";
      form = el("form", { class: "form" }, decision, reasonField,
        el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.save") })));
      onSubmit(form, async (data) => {
        const value = data.get("decision");
        const updated = await put(`/api/v1/courses/${course.id}/decision`, { decision: value, reason: value === "excused" ? data.get("reason").trim() : null });
        describe(updated);
        toast(t("courses.saved"));
      });
    }
    return fill(article,
      course.image_url ? el("img", { class: "course-image", src: course.image_url, alt: "", loading: "lazy" }) : null,
      el("div", { class: "course-body" },
        el("h2", { class: "card-title", text: course.title }),
        el("p", { class: "meta" }, [formatDay(course.start_date), course.end_date && course.end_date !== course.start_date ? `${t("common.to")} ${formatDay(course.end_date)}` : null,
          course.duration, course.location].filter(Boolean).join(" · ")),
        course.response_deadline ? el("p", { class: "muted small", text: `${t("courses.deadline")}: ${formatDay(course.response_deadline)}` }) : null,
        el("p", { class: "message-body", text: course.description }),
        course.documents.length ? [el("h3", { text: t("courses.documents") }), documentList(course.documents)] : null,
        status, form));
  }

  fill(main, pageHeader(t("nav.courses")), tabs, list);
  drawTabs();
  await load(1);
}
