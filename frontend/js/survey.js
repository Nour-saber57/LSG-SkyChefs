// Course evaluation form (employee side). Five-point scale questions use
// radio groups so they work with a keyboard and screen readers.

import { alertBox, drawer, el, fill, formatDay, get, loading, onSubmit, post, section, setParam, toast } from "./core.js";
import { t } from "./i18n.js";

export async function openSurvey(courseId, onDone) {
  const panel = drawer(() => setParam("survey", null));
  setParam("survey", courseId);
  fill(panel.body, loading());
  try {
    const s = await get(`/api/v1/courses/${courseId}/survey`);
    panel.setHead(t("survey.title", { title: s.title }), el("span", { text: t(`survey.state.${s.state}`) }),
      t("survey.closes", { date: formatDay(s.closes_on) }));
    // Honest about who sees the answers; never promises anonymity.
    const privacy = alertBox(t(`survey.visibility.${s.results_visibility}`), "info");
    if (s.state === "submitted") {
      fill(panel.body, privacy, alertBox(t("survey.thanks"), "success"), answersView(s));
      return;
    }
    if (s.state !== "open") {
      fill(panel.body, privacy, alertBox(t(`survey.notOpen.${s.state}`, { date: formatDay(s.opens_on) }), "info"));
      return;
    }
    const form = el("form", { class: "form survey-form" },
      s.questions.map((q, i) => q.kind === "scale"
        ? el("fieldset", { class: "scale" },
            el("legend", {}, `${i + 1}. ${q.text}`, q.required ? el("span", { class: "required", "aria-hidden": "true", text: " *" }) : null),
            el("div", { class: "scale-options" }, [1, 2, 3, 4, 5].map((v) => el("label", { class: "scale-option" },
              el("input", { type: "radio", name: q.id, value: String(v), required: q.required }),
              el("span", { class: "scale-value", text: String(v) }),
              el("small", { text: t(`survey.scale.${v}`) })))))
        : el("label", { class: "field" }, el("span", { class: "label", text: `${i + 1}. ${q.text}` }),
            el("textarea", { name: q.id, rows: 3, maxLength: 2000, required: q.required }))),
      el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("survey.submit") })));
    onSubmit(form, async (data) => {
      const answers = {};
      for (const q of s.questions) {
        const value = data.get(q.id);
        if (value === null || value === "") continue;
        answers[q.id] = q.kind === "scale" ? Number(value) : String(value).trim();
      }
      await post(`/api/v1/courses/${courseId}/survey/responses`, { answers });
      toast(t("survey.thanks"));
      panel.close();
      if (onDone) onDone();
    });
    fill(panel.body, privacy, form);
  } catch (error) {
    fill(panel.body, alertBox(error.message, "error"));
  }
}

function answersView(s) {
  return section(t("survey.yourAnswers"), el("dl", { class: "details" }, s.questions.map((q) => [
    el("dt", { text: q.text }),
    el("dd", { text: s.answers?.[q.id] === undefined ? "—" : q.kind === "scale" ? `${s.answers[q.id]} / 5` : s.answers[q.id] })])));
}
