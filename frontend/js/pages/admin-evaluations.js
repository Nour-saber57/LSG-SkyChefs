// Course evaluations (HR, "training" permission): set the questions and the
// open/close dates, choose how results are shown, publish, read the results
// and export them. Accepting a course is not proof of attendance.

import {
  alertBox, drawer, el, emptyState, errorState, field, fill, formatDay, formatNumber, get, input, kpi, loading, onSubmit, pager,
  param, post, put, query, section, segments, select, setParam, toast,
} from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

export async function render({ main }) {
  let tab = "courses";
  const tabs = el("div");
  const body = el("div");

  async function drawCourses(page = 1) {
    fill(body, loading());
    try {
      const [courses, surveys] = await Promise.all([
        get("/api/v1/admin/courses" + query({ status: "active", page, page_size: 20 })),
        get("/api/v1/admin/reports/surveys"),
      ]);
      const byCourse = new Map(surveys.map((s) => [s.course_id, s]));
      fill(body, courses.items.length ? el("section", { class: "card flush" }, el("div", { class: "table-wrap" }, el("table", { class: "table" },
        el("thead", {}, el("tr", {}, [t("evaluations.course"), t("evaluations.accepted"), t("evaluations.state"), t("evaluations.responses")]
          .map((h) => el("th", { scope: "col", text: h })))),
        el("tbody", {}, courses.items.map((c) => {
          const s = byCourse.get(c.id);
          return el("tr", { class: "clickable", onclick: () => open(c.id) },
            el("td", {}, el("button", { type: "button", class: "btn-link row-title", text: c.title, onclick: () => open(c.id) }),
              el("div", { class: "row-sub", text: formatDay(c.start_date) })),
            el("td", { text: formatNumber(c.stats.accepted) }),
            el("td", {}, el("span", { class: `badge survey-${s ? s.state : "none"}`, text: t(`evaluations.states.${s ? s.state : "none"}`) })),
            el("td", { text: s ? `${formatNumber(s.responses)} / ${formatNumber(s.eligible)}` : "—" }));
        })))), pager(courses, drawCourses)) : emptyState(t("courses.none")));
    } catch (error) {
      fill(body, errorState(error, () => drawCourses(page)));
    }
  }

  async function open(courseId) {
    const panel = drawer(() => setParam("course", null));
    setParam("course", courseId);
    fill(panel.body, loading());
    const draw = async (notice) => {
      const [course, survey] = await Promise.all([get(`/api/v1/admin/courses/${courseId}`), get(`/api/v1/admin/courses/${courseId}/survey`)]);
      panel.setHead(course.title, el("span", { class: `badge survey-${survey.state}`, text: t(`evaluations.states.${survey.state}`) }),
        `${formatDay(course.start_date)} · ${t("evaluations.eligibleCount", { count: survey.eligible })}`);
      const feedback = el("div", { "aria-live": "polite" }, notice ? alertBox(notice, "success") : null);
      const parts = [feedback, alertBox(t("evaluations.attendanceNote"), "info"), editor(course, survey, draw, feedback)];
      if (survey.exists && survey.published) parts.push(await results(courseId));
      fill(panel.body, parts);
    };
    try { await draw(); } catch (error) { fill(panel.body, alertBox(error.message, "error")); }
  }

  function editor(course, survey, redraw, feedback) {
    const rows = el("ol", { class: "question-list" });
    let counter = 0;
    const addRow = (q = { id: "", kind: "scale", text: "", required: true }) => {
      counter += 1;
      const id = q.id || `q${Date.now().toString(36)}${counter}`;
      const text = input({ value: q.text, maxLength: 300, required: true, "aria-label": t("evaluations.questionText"), disabled: survey.locked });
      const kind = select([["scale", t("evaluations.kinds.scale")], ["text", t("evaluations.kinds.text")]], q.kind, { "aria-label": t("evaluations.kind"), disabled: survey.locked });
      const required = el("input", { type: "checkbox", checked: q.required, disabled: survey.locked });
      const row = el("li", { class: "question-row", dataset: { id } }, text, kind,
        el("label", { class: "check" }, required, el("span", { text: t("common.required") })),
        survey.locked ? null : el("button", { type: "button", class: "btn btn-link danger", text: t("common.remove"), onclick: () => row.remove() }));
      row.read = () => ({ id, kind: kind.value, text: text.value.trim(), required: required.checked });
      rows.append(row);
    };
    survey.questions.forEach(addRow);
    const opens = input({ type: "date", value: survey.opens_on, required: true });
    const closes = input({ type: "date", value: survey.closes_on, required: true });
    const visibility = el("fieldset", { class: "choice" }, el("legend", { text: t("evaluations.visibility") }),
      ["identified", "aggregate"].map((v) => el("label", { class: "radio" },
        el("input", { type: "radio", name: "visibility", value: v, checked: survey.results_visibility === v, disabled: survey.locked }),
        el("span", {}, el("strong", { text: t(`evaluations.vis.${v}`) }), el("small", { class: "muted", text: ` — ${t(`evaluations.visHint.${v}`)}` })))));
    const form = el("form", { class: "form" },
      survey.locked ? alertBox(t("evaluations.locked"), "info") : null,
      rows,
      survey.locked ? null : el("button", { type: "button", class: "btn btn-ghost btn-sm", text: t("evaluations.addQuestion"), onclick: () => addRow() }),
      el("div", { class: "form-row" }, field(t("evaluations.opens"), opens, { required: true }), field(t("evaluations.closes"), closes, { required: true })),
      visibility,
      el("div", { class: "form-actions" },
        el("button", { type: "submit", class: "btn btn-secondary", text: t("common.save") }),
        el("button", { type: "button", class: "btn btn-primary", text: survey.published ? t("evaluations.notifyAgain") : t("evaluations.publish"),
          disabled: !survey.exists, onclick: async () => {
            try {
              const result = await post(`/api/v1/admin/courses/${course.id}/survey/publish`);
              await redraw(t("evaluations.published", { count: result.notified }));
              await drawCourses();
            } catch (error) { fill(feedback, alertBox(error.message, "error")); }
          } })),
      survey.exists ? null : el("p", { class: "hint", text: t("evaluations.saveFirst") }));
    onSubmit(form, async (data) => {
      const questions = [...rows.children].map((row) => row.read());
      await put(`/api/v1/admin/courses/${course.id}/survey`, { questions, opens_on: opens.value, closes_on: closes.value,
        results_visibility: data.get("visibility") || survey.results_visibility });
      toast(t("common.saved"));
      await redraw();
      await drawCourses();
    });
    return section(t("evaluations.setup"), survey.exists ? null : el("p", { class: "muted small", text: t("evaluations.defaultsNote") }), form);
  }

  async function results(courseId) {
    const r = await get(`/api/v1/admin/reports/surveys/${courseId}`);
    const scale = r.questions.filter((q) => q.kind === "scale");
    const text = r.questions.filter((q) => q.kind === "text");
    return section(t("evaluations.results"),
      el("div", { class: "kpis" },
        kpi(t("evaluations.responses"), r.responses), kpi(t("evaluations.eligible"), r.eligible),
        kpi(t("evaluations.rate"), r.response_rate ?? 0, { format: (v) => (r.response_rate === null ? "—" : `${v}%`) }),
        kpi(t("evaluations.overall"), r.overall_average ?? 0, { format: (v) => (r.overall_average === null ? "—" : `${v} / 5`) })),
      r.results_visibility === "aggregate" ? alertBox(t("evaluations.aggregateNote"), "info") : null,
      el("ul", { class: "score-list" }, scale.map((q) => el("li", {},
        el("div", { class: "score-head" }, el("span", { text: q.text }), el("strong", { text: q.average === null ? "—" : `${q.average} / 5` })),
        distribution(q)))),
      text.map((q) => el("div", {}, el("h4", { text: `${q.text} (${q.count})` }),
        q.answers.length ? el("ul", { class: "comment-list" }, q.answers.map((a) => el("li", {},
          el("p", { class: "message-body", text: a.text }), a.name ? el("small", { class: "muted", text: a.name }) : null)))
          : el("p", { class: "muted", text: t("common.empty") }))),
      el("div", { class: "form-actions" },
        el("a", { class: "btn btn-secondary", href: `/api/v1/admin/reports/surveys/${courseId}.csv`, download: "", text: t("reports.export") })));
  }

  // Five counts as a single stacked bar plus the numbers (no colour-only meaning).
  function distribution(q) {
    const total = Object.values(q.distribution).reduce((a, b) => a + b, 0) || 1;
    return el("div", { class: "dist" },
      el("div", { class: "dist-bar", role: "img", "aria-label": [1, 2, 3, 4, 5].map((v) => `${v}: ${q.distribution[v]}`).join("، ") },
        [1, 2, 3, 4, 5].map((v) => (q.distribution[v] ? el("span", { class: `dist-seg dist-${v}`, style: `width:${(q.distribution[v] * 100) / total}%` }) : null))),
      el("div", { class: "dist-legend" }, [1, 2, 3, 4, 5].map((v) => el("span", {}, el("i", { class: `dist-key dist-${v}`, "aria-hidden": "true" }),
        `${v}: ${formatNumber(q.distribution[v])}`))));
  }

  async function drawSummary() {
    fill(body, loading());
    try {
      const surveys = await get("/api/v1/admin/reports/surveys");
      fill(body, surveys.length ? el("section", { class: "card flush" }, el("div", { class: "table-wrap" }, el("table", { class: "table" },
        el("thead", {}, el("tr", {}, [t("evaluations.course"), t("evaluations.state"), t("evaluations.window"), t("evaluations.rate")]
          .map((h) => el("th", { scope: "col", text: h })))),
        el("tbody", {}, surveys.map((s) => el("tr", { class: "clickable", onclick: () => open(s.course_id) },
          el("td", {}, el("button", { type: "button", class: "btn-link row-title", text: s.title, onclick: () => open(s.course_id) })),
          el("td", {}, el("span", { class: `badge survey-${s.state}`, text: t(`evaluations.states.${s.state}`) })),
          el("td", { class: "small", text: `${formatDay(s.opens_on)} – ${formatDay(s.closes_on)}` }),
          el("td", { text: s.response_rate === null ? "—" : `${s.response_rate}% (${s.responses}/${s.eligible})` }))))))) : emptyState(t("evaluations.noneYet")));
    } catch (error) { fill(body, errorState(error, drawSummary)); }
  }

  fill(tabs, segments([["courses", t("evaluations.tabCourses")], ["surveys", t("evaluations.tabSurveys")]], tab,
    (v) => { tab = v; if (v === "courses") drawCourses(); else drawSummary(); }));
  fill(main, pageHeader(t("nav.evaluations"), t("evaluations.intro")), tabs, body);
  await drawCourses();
  if (param("course")) await open(Number(param("course")));
}
