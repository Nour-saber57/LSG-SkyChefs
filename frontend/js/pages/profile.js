// Profile (contact details need HR validation) and password change.
// /change-password is the forced first-sign-in screen.

import { alertBox, card, el, field, fill, get, input, onSubmit, post, put, toast } from "../core.js";
import { t } from "../i18n.js";
import { pageHeader } from "../layout.js";

function passwordForm(onDone) {
  const current = input({ type: "password", name: "current", autocomplete: "current-password", maxLength: 1024 });
  const next = input({ type: "password", name: "next", autocomplete: "new-password", maxLength: 1024, minLength: 10 });
  const repeat = input({ type: "password", name: "repeat", autocomplete: "new-password", maxLength: 1024 });
  const form = el("form", { class: "form narrow" },
    field(t("profile.current"), current, { required: true }),
    field(t("profile.new"), next, { required: true, hint: t("profile.rules") }),
    field(t("profile.repeat"), repeat, { required: true }),
    el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("common.save") })));
  onSubmit(form, async (data) => {
    if (data.get("next") !== data.get("repeat")) throw new Error(t("profile.mismatch"));
    await post("/api/v1/profile/password", { current_password: data.get("current"), new_password: data.get("next") });
    form.reset();
    await onDone();
  });
  return form;
}

export async function render({ main, me }) {
  if (location.pathname === "/change-password") {
    fill(main, pageHeader(t("nav.changePassword")),
      me.must_change_password ? alertBox(t("profile.mustChange"), "warning") : null,
      card(null, passwordForm(async () => {
        toast(t("profile.changed"));
        location.replace(me.role === "admin" ? "/admin/dashboard" : "/dashboard");
      })));
    return;
  }

  const profile = await get("/api/v1/profile");
  const email = input({ type: "email", name: "email", maxLength: 254, value: profile.email || "", autocomplete: "email" });
  const phone = input({ type: "tel", name: "phone", maxLength: 30, value: profile.phone || "", autocomplete: "tel", dir: "ltr" });
  const pending = el("div");
  const showPending = (p) => fill(pending,
    p.pending_email ? alertBox(t("profile.pending", { value: p.pending_email }), "info") : null,
    p.pending_phone ? alertBox(t("profile.pending", { value: p.pending_phone }), "info") : null);
  showPending(profile);
  const contactForm = el("form", { class: "form narrow" },
    field(t("profile.email"), email), field(t("profile.phone"), phone), pending,
    el("div", { class: "form-actions" }, el("button", { type: "submit", class: "btn btn-primary", text: t("profile.submitContact") })));
  onSubmit(contactForm, async (data) => {
    const updated = await put("/api/v1/profile/contact", { email: data.get("email").trim() || null, phone: data.get("phone").trim() || null });
    showPending(updated);
    toast(t("profile.contactSent"));
  });

  const facts = [
    [t("profile.number"), profile.employee_number.toUpperCase()],
    [t("profile.role"), t(`roles.${profile.role}`)],
    [t("profile.department"), profile.department || "—"],
    [t("profile.jobTitle"), profile.job_title || "—"],
  ];
  fill(main, pageHeader(t("profile.title"), me.name),
    el("div", { class: "grid-2" },
      card(null, el("dl", { class: "details" }, facts.map(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })]))),
      card(t("profile.contact"), el("p", { class: "muted", text: t("profile.contactHint") }), contactForm)),
    card(t("profile.password"), passwordForm(async () => toast(t("profile.changed")))));
}
