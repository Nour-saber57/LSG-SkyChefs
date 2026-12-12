// Phase 3 browser checks: new document services, medical certificates,
// complaints, disciplinary notices, contract renewals, course evaluations and
// granular HR permissions. Synthetic accounts only (see e2e/seed.py).
// Run from the repository root:  node e2e/phase3.e2e.js

const assert = require("assert");
const { start, api, form, confirm } = require("./harness");

const NO_RENDER_BUGS = /\[object|undefined|\bnull\b|NaN/;
const SALARY_ACK = "تم استلام طلب مفردات المرتب بنجاح، وسيتم التعامل مع الطلب خلال 48 ساعة وفقًا لسياسة العمل المعتمدة.";
const SALARY_READY = "تم تجهيز مفردات المرتب الخاصة بك، يرجى التوجه إلى قسم الموارد البشرية للاستلام.";
const MEDICAL_ACK = "تم استلام الشهادة المرضية بنجاح، وسيتم مراجعتها خلال 24 ساعة وفقًا لسياسة العمل المعتمدة.";
const DISCIPLINARY_NOTICE = "يرجى التوجه إلى قسم الموارد البشرية لاستلام المستند الخاص بك.";

(async () => {
  const run = await start({ port: process.env.E2E_PORT || "8766" });
  const { base, shot } = run;
  const passed = [];
  const step = async (name, fn) => { await fn(); passed.push(name); console.log("  ✓", name); };
  try {
    const employee = await run.signIn("E1001");
    const hr = await run.signIn("hr.admin@example.com");          // standard HR set
    const medicalHr = await run.signIn("hr.medical@example.com");  // + medical only
    const casesHr = await run.signIn("hr.cases@example.com");      // complaints + disciplinary
    const otherCasesHr = await run.signIn("hr.cases2@example.com"); // complaints only
    const accessHr = await run.signIn("hr.access@example.com");    // access_admin only

    await step("navigation shows only what each HR account may use", async () => {
      const links = async (page) => page.$$eval("#sidebar a[href]", (as) => as.map((a) => a.getAttribute("href")));
      const standard = await links(hr);
      assert.ok(standard.includes("/admin/contracts") && standard.includes("/admin/evaluations"));
      assert.ok(!standard.includes("/admin/complaints") && !standard.includes("/admin/disciplinary") && !standard.includes("/admin/permissions"));
      const cases = await links(casesHr);
      assert.ok(cases.includes("/admin/complaints") && cases.includes("/admin/disciplinary"));
      assert.ok(!cases.includes("/admin/contracts") && !cases.includes("/admin/employees"));
      assert.ok((await links(accessHr)).includes("/admin/permissions"));
      // The server refuses what the menu hides.
      assert.strictEqual((await api(hr, "GET", "/api/v1/admin/complaints")).status, 403);
      assert.strictEqual((await api(casesHr, "GET", "/api/v1/admin/employees")).status, 403);
      await shot(casesHr, "p3-01-cases-hr-nav.png", false);
    });

    await step("each HR dashboard works with that account's permissions", async () => {
      // Complaints/disciplinary staff have no request inbox: a short page with their areas.
      await casesHr.waitForSelector("main a.kpi[href='/admin/complaints']");
      await casesHr.waitForSelector("main a.kpi[href='/admin/disciplinary']");
      assert.strictEqual(await casesHr.locator("main a.kpi[href='/admin/contracts']").count(), 0);
      await accessHr.waitForSelector("main a.row-title[href='/admin/permissions']");
      await shot(accessHr, "p3-01b-access-hr-home.png", false);
      // Standard HR: request dashboard with the within-target figure and contract files.
      await hr.waitForSelector("main .kpi:has-text('أُغلقت ضمن الموعد المستهدف')");
      await hr.waitForSelector("main a.kpi[href='/admin/contracts']");
      assert.strictEqual(await hr.locator("main a.kpi[href='/admin/complaints']").count(), 0);
    });

    let salaryRef;
    await step("salary certificate: immediate acknowledgement with the approved wording", async () => {
      await employee.goto(base + "/hr-services/salary-certificate");
      await employee.fill("input[name=purpose]", "تقديم للبنك");
      await employee.click("form button[type=submit]");
      await employee.waitForSelector(".success-panel");
      salaryRef = (await employee.locator(".reference").innerText()).trim();
      assert.match(salaryRef, /^SCT-\d{4}-\d{6}$/);
      assert.ok((await employee.locator(".success-panel").innerText()).includes(SALARY_ACK));
      await shot(employee, "p3-02-salary-certificate-ack.png");
      // A second one is refused while the first is open.
      const again = await api(employee, "POST", "/api/v1/hr/services/salary-certificate/requests", { purpose: "" });
      assert.strictEqual(again.status, 409);
    });

    await step("HR marks it ready (never automatic), the employee is told to collect, HR records collection", async () => {
      await hr.goto(base + "/admin/requests?category=salary_certificate");
      await hr.click(`tr:has-text("${salaryRef}") button.row-title`);
      await hr.waitForSelector("dialog.drawer button[data-action=under_review]");
      assert.strictEqual(await hr.locator("dialog.drawer button[data-action=ready_for_collection]").count(), 0);
      await hr.click("dialog.drawer button[data-action=under_review]");
      await hr.click("dialog.drawer button[data-action=ready_for_collection]");
      await confirm(hr);
      await hr.waitForSelector("dialog.drawer .meta-row .badge.status-ready_for_collection");
      await hr.waitForSelector("dialog.drawer .alert-info");
      await shot(hr, "p3-03-hr-ready-for-collection.png", false);
      const notes = await api(employee, "GET", "/api/v1/notifications");
      assert.ok(notes.body.items.some((n) => n.body === SALARY_READY), "ready notification uses the approved text");
      await employee.goto(base + "/requests");
      await employee.click(`li:has-text("${salaryRef}") button.row-title`);
      await employee.waitForSelector("dialog.drawer .alert-success");
      await shot(employee, "p3-04-employee-ready.png", false);
      await hr.click("dialog.drawer button[data-action=collected]");
      await confirm(hr);
      await hr.waitForSelector("dialog.drawer .meta-row .badge.status-collected");
      assert.ok(!NO_RENDER_BUGS.test(await hr.locator("dialog.drawer").innerText()));
    });

    await step("embassy letter: appointment in the past is refused, a valid one is accepted", async () => {
      await employee.goto(base + "/hr-services/embassy-letter");
      await employee.waitForSelector("input[name=appointment_date]");
      assert.ok(await employee.getAttribute("input[name=appointment_date]", "min"));
      const past = await api(employee, "POST", "/api/v1/hr/services/embassy-letter/requests",
        { embassy: "سفارة تجريبية", appointment_date: "2020-01-01", appointment_time: "10:00", purpose: "سياحة" });
      assert.strictEqual(past.status, 422);
      const soon = new Date(Date.now() + 10 * 86400000).toISOString().slice(0, 10);
      await employee.fill("input[name=embassy]", "سفارة تجريبية");
      await employee.fill("input[name=appointment_date]", soon);
      await employee.fill("input[name=appointment_time]", "10:30");
      await employee.fill("input[name=purpose]", "تأشيرة سياحة");
      await shot(employee, "p3-05-embassy-form.png");
      await employee.click("form button[type=submit]");
      await employee.waitForSelector(".success-panel");
      assert.match((await employee.locator(".reference").innerText()).trim(), /^EMB-\d{4}-\d{6}$/);
    });

    await step("insurance letter shows the employee number from the account; job title letter is one button", async () => {
      await employee.goto(base + "/hr-services/insurance");
      await employee.waitForSelector("main form");
      assert.ok((await employee.locator("main").innerText()).includes("E1001"));
      await shot(employee, "p3-06-insurance-hub.png");
      const jobTitle = employee.locator("main form:has(button:has-text('طلب الخطاب'))");
      assert.strictEqual(await jobTitle.locator("input, textarea, select").count(), 0, "no text to fill in");
      await jobTitle.locator("button[type=submit]").click();
      await employee.waitForSelector(".success-panel .reference");
      assert.match((await employee.locator(".success-panel .reference").innerText()).trim(), /^JTL-/);
      // Duplicate prevention while the first is open.
      const again = await api(employee, "POST", "/api/v1/hr/services/job-title-letter/requests", {});
      assert.strictEqual(again.status, 409);
    });

    let medicalId;
    await step("medical certificate: file required, private acknowledgement, hidden from standard HR", async () => {
      await employee.goto(base + "/hr-services/medical-certificate");
      await employee.waitForSelector("main .alert-info");
      await employee.setInputFiles("input[type=file][name=files]", run.pdf);
      await employee.fill("textarea[name=notes]", "راحة يومين");
      await employee.click("form button[type=submit]");
      await employee.waitForSelector(".success-panel");
      assert.ok((await employee.locator(".success-panel").innerText()).includes(MEDICAL_ACK));
      await shot(employee, "p3-07-medical-ack.png");
      const mine = await api(employee, "GET", "/api/v1/requests?category=medical_certificate");
      medicalId = (mine.body.items || mine.body)[0].id;
      assert.strictEqual((await api(hr, "GET", `/api/v1/admin/requests/${medicalId}`)).status, 404);
      assert.strictEqual((await api(medicalHr, "GET", `/api/v1/admin/requests/${medicalId}`)).status, 200);
      // Notifications to HR never carry the employee's notes.
      const hrNotes = await api(medicalHr, "GET", "/api/v1/notifications");
      assert.ok(!JSON.stringify(hrNotes.body).includes("راحة يومين"));
      await medicalHr.goto(base + `/admin/requests?category=medical_certificate&id=${medicalId}`);
      await medicalHr.waitForSelector("dialog.drawer .doc-list li");
      await shot(medicalHr, "p3-08-medical-hr.png", false);
    });

    let complaintId;
    await step("complaint: not anonymous, the person it concerns cannot see it", async () => {
      await employee.goto(base + "/complaints?new=1");
      await employee.waitForSelector("form input[name=subject]");
      assert.ok((await employee.locator("form .alert-info").innerText()).length > 0);
      await employee.fill("input[name=subject]", "توزيع المناوبات");
      await employee.fill("textarea[name=body]", "تم تغيير مناوبتي ثلاث مرات هذا الشهر دون إخطار مسبق.");
      await employee.click("details.more summary");
      await employee.check("label.check:has-text('كريم الشكاوى') input");
      await shot(employee, "p3-09-complaint-form.png");
      await employee.click("form button[type=submit]");
      await employee.waitForSelector("dialog.drawer .badge");
      complaintId = Number(new URL(employee.url()).searchParams.get("id"));
      assert.ok(complaintId > 0);
      assert.strictEqual((await api(otherCasesHr, "GET", `/api/v1/admin/complaints/${complaintId}`)).status, 404);
      const list = await api(otherCasesHr, "GET", "/api/v1/admin/complaints?status=");
      assert.ok(!list.body.items.some((c) => c.id === complaintId));
    });

    await step("complaint: HR asks for clarification, employee answers, HR resolves", async () => {
      await casesHr.goto(base + `/admin/complaints?id=${complaintId}`);
      await casesHr.click("dialog.drawer button:has-text('بدء المراجعة')");
      await casesHr.waitForSelector("dialog.drawer button:has-text('طلب توضيح')");
      await casesHr.fill("dialog.drawer textarea", "ما تواريخ المناوبات التي تم تغييرها؟");
      await casesHr.click("dialog.drawer button:has-text('طلب توضيح')");
      await casesHr.waitForSelector("dialog.drawer .alert-success");
      await employee.goto(base + `/complaints?id=${complaintId}`);
      await employee.waitForSelector("dialog.drawer .alert-warning");
      await employee.fill("dialog.drawer textarea[name=body]", "الأيام 3 و 9 و 17 من الشهر.");
      await employee.click("dialog.drawer button:has-text('إرسال الرد')");
      await employee.waitForSelector("dialog.drawer .timeline li:has-text('17')");
      await casesHr.reload();
      await casesHr.waitForSelector("dialog.drawer button:has-text('تسجيل المعالجة')");
      await casesHr.fill("dialog.drawer textarea", "تمت مراجعة الجدول مع المشرف واعتماد إخطار قبل 48 ساعة.");
      await casesHr.click("dialog.drawer button:has-text('تسجيل المعالجة')");
      await confirm(casesHr);
      await casesHr.waitForSelector("dialog.drawer button:has-text('إغلاق الشكوى')");
      assert.ok(!NO_RENDER_BUGS.test(await casesHr.locator("dialog.drawer").innerText()));
      await shot(casesHr, "p3-10-complaint-hr.png");
      await employee.reload();
      await employee.waitForSelector("dialog.drawer .message-body:has-text('إخطار قبل 48 ساعة')");
      await shot(employee, "p3-11-complaint-employee.png");
    });

    await step("disciplinary notice: fixed private text, acknowledgement, collection recorded", async () => {
      await casesHr.goto(base + "/admin/disciplinary");
      await casesHr.click("button:has-text('إشعار جديد')");
      await casesHr.fill(".picker input[type=search]", "E1001");
      await casesHr.check(".picker-results label.check:has-text('أحمد') input");
      await casesHr.fill("input[name=internal_reference]", "DC-TEST-01");
      await casesHr.check("input[name=send_now]");
      await shot(casesHr, "p3-12-disciplinary-create.png");
      await casesHr.click("form button[type=submit]");
      await casesHr.waitForSelector("dialog.drawer button:has-text('تسجيل الاستلام')");
      await employee.goto(base + "/notices");
      await employee.waitForSelector(`.notice-card:has-text("${DISCIPLINARY_NOTICE}")`);
      const text = await employee.locator("main").innerText();
      assert.ok(!text.includes("DC-TEST-01"), "internal reference is never shown to the employee");
      await employee.click(".notice-card button:has-text('تأكيد الاطلاع')");
      await employee.waitForSelector(".notice-card button:has-text('تأكيد الاطلاع')", { state: "detached" });
      await shot(employee, "p3-13-employee-notices.png");
      await casesHr.click("dialog.drawer button:has-text('تسجيل الاستلام')");
      await confirm(casesHr);
      await casesHr.waitForSelector("dialog.drawer .badge.status-collected, dialog.drawer .badge:has-text('تم الاستلام')");
      const emails = await api(employee, "GET", "/api/v1/notifications");
      const notice = emails.body.items.find((n) => n.kind === "private.disciplinary.notice");
      assert.ok(notice && notice.body === DISCIPLINARY_NOTICE);
    });

    await step("contract renewal: HR notifies, employee acknowledges (not a signature)", async () => {
      await hr.goto(base + "/admin/contracts");
      await hr.click("button:has-text('ملف تجديد جديد')");
      await hr.fill(".picker input[type=search]", "E1001");
      await hr.check(".picker-results label.check:has-text('أحمد') input");
      const end = new Date(Date.now() + 40 * 86400000).toISOString().slice(0, 10);
      await hr.fill("input[name=contract_end_date]", end);
      await hr.check("input[name=send_now]");
      await hr.click("form button[type=submit]");
      await hr.waitForSelector("table tr:has-text('أحمد')");
      await shot(hr, "p3-14-hr-contracts.png");
      await employee.goto(base + "/contracts");
      await employee.waitForSelector(".notice-card button:has-text('تأكيد الاطلاع')");
      await employee.click(".notice-card button:has-text('تأكيد الاطلاع')");
      await employee.waitForSelector(".notice-card button:has-text('تأكيد الاطلاع')", { state: "detached" });
      const contracts = await api(employee, "GET", "/api/v1/contracts");
      assert.strictEqual(contracts.body[0].status, "acknowledged");
    });

    await step("course evaluation: HR publishes, employee answers once on a 1–5 scale, HR reads results", async () => {
      const today = new Date().toLocaleDateString("en-CA", { timeZone: "Africa/Cairo" });
      const course = await form(hr, "/api/v1/admin/courses",
        { title: "إجراءات النظافة", description: "دورة تجريبية", start_date: today, end_date: today, location: "قاعة 2" });
      assert.strictEqual(course.status, 201);
      const courseId = course.body.id;
      assert.strictEqual((await api(employee, "PUT", `/api/v1/courses/${courseId}/decision`, { decision: "enrolled" })).status, 200);
      await hr.goto(base + `/admin/evaluations?course=${courseId}`);
      await hr.waitForSelector("dialog.drawer .question-row");
      assert.strictEqual(await hr.locator("dialog.drawer .question-row").count(), 6);
      await hr.click("dialog.drawer button[type=submit]");
      await hr.waitForSelector("dialog.drawer button:has-text('نشر وإشعار المشاركين'):not([disabled])");
      await hr.click("dialog.drawer button:has-text('نشر وإشعار المشاركين')");
      await hr.waitForSelector("dialog.drawer .alert-success");
      await employee.goto(base + "/courses");
      // The pending-evaluation card on the courses page opens the form.
      await employee.click(".attention-card li:has-text('إجراءات النظافة') button");
      await employee.waitForSelector("dialog.drawer .survey-form");
      for (const [i, value] of [5, 4, 4, 3, 5].entries()) {
        await employee.locator("dialog.drawer fieldset.scale").nth(i).locator(`label.scale-option:has(input[value="${value}"])`).click();
      }
      await employee.fill("dialog.drawer textarea", "مفيدة جدًا");
      await shot(employee, "p3-15-survey-form.png", false);
      await employee.click("dialog.drawer button[type=submit]");
      await employee.waitForSelector("dialog.drawer", { state: "detached" });
      const duplicate = await api(employee, "POST", `/api/v1/courses/${courseId}/survey/responses`,
        { answers: { content: 1, trainer: 1, relevance: 1, organisation: 1, overall: 1 } });
      assert.strictEqual(duplicate.status, 409);
      await hr.reload();
      await hr.waitForSelector("dialog.drawer .dist-bar");
      assert.ok((await hr.locator("dialog.drawer").innerText()).includes("مفيدة جدًا"));
      await shot(hr, "p3-16-evaluation-results.png");
    });

    await step("reports show the within-target share per service", async () => {
      await hr.goto(base + "/admin/reports");
      await hr.waitForSelector(`main tr:has-text("مفردات") td:has-text("%")`);
      await shot(hr, "p3-16b-reports.png");
    });

    await step("settings show the approved message texts and keep saved holidays", async () => {
      assert.strictEqual((await api(hr, "PUT", "/api/v1/admin/settings", { public_holidays: ["2026-12-25"] })).status, 200);
      await hr.goto(base + "/admin/settings");
      await hr.waitForSelector(".settings-form");
      assert.strictEqual(await hr.inputValue("textarea[name='tpl_submitted.salary_certificate']"), SALARY_ACK);
      assert.strictEqual(await hr.inputValue("textarea[name=holidays]"), "2026-12-25");
      // Saving without changes keeps the holiday and stores no template override.
      await hr.click(".settings-form button[type=submit]");
      await hr.waitForSelector(".toast");
      const saved = (await api(hr, "GET", "/api/v1/admin/settings")).body;
      assert.deepStrictEqual(saved.public_holidays.value, ["2026-12-25"]);
      assert.deepStrictEqual(saved.message_templates.value, {});
    });

    await step("permissions: access admin grants medical access; nobody edits their own access", async () => {
      await accessHr.goto(base + "/admin/permissions");
      await accessHr.waitForSelector(".permission-grid");
      const self = accessHr.locator(".card:has-text('hr.access@example.com')");
      assert.ok(await self.locator("input[type=checkbox]").first().isDisabled());
      const target = accessHr.locator(".card:has-text('hr.admin@example.com')");
      await target.locator("input[value=medical]").check();
      await target.locator("button:has-text('حفظ')").click();
      await accessHr.waitForSelector(".card:has-text('hr.admin@example.com') input[value=medical]:checked");
      await shot(accessHr, "p3-17-permissions.png");
      assert.strictEqual((await api(hr, "GET", `/api/v1/admin/requests/${medicalId}`)).status, 200);
      const own = await api(accessHr, "PUT", "/api/v1/admin/permissions/" + (await api(accessHr, "GET", "/api/v1/auth/me")).body.id,
        { permissions: ["access_admin", "complaints"] });
      assert.ok(own.status >= 400);
    });

    await step("employee cannot reach any Phase 3 HR endpoint", async () => {
      for (const url of ["/api/v1/admin/complaints", "/api/v1/admin/disciplinary", "/api/v1/admin/contracts", "/api/v1/admin/permissions",
        `/api/v1/admin/requests/${medicalId}`, "/api/v1/admin/people"]) {
        assert.ok([401, 403, 404].includes((await api(employee, "GET", url)).status), url);
      }
    });

    await step("mobile: new screens fit without horizontal scrolling", async () => {
      for (const [page, urls] of [
        [employee, ["/hr-services/salary-certificate", "/hr-services/medical-certificate", "/complaints", "/notices", "/contracts"]],
        [casesHr, ["/admin/complaints", "/admin/disciplinary"]],
        [hr, ["/admin/contracts", "/admin/evaluations", "/admin/settings"]],
      ]) {
        const mobile = await run.browser.newContext({ viewport: { width: 390, height: 844 }, storageState: await page.context().storageState() });
        const tab = await mobile.newPage();
        tab.on("pageerror", (e) => run.problems.push(String(e)));
        for (const url of urls) {
          await tab.goto(base + url);
          await tab.waitForSelector("main h1");
          await tab.waitForLoadState("networkidle");
          const overflow = await tab.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
          assert.ok(overflow <= 0, `${url} scrolls horizontally by ${overflow}px`);
        }
        await tab.screenshot({ path: require("path").join(run.shots, `p3-18-mobile-${page === employee ? "employee" : page === hr ? "hr" : "cases"}.png`), fullPage: true });
        await mobile.close();
      }
    });

    await step("no browser errors", async () => {
      const relevant = run.problems.filter((p) => !/status of 4(0[1349]|22)/.test(p));
      assert.deepStrictEqual(relevant, []);
    });
    console.log(`\n${passed.length} Phase 3 end-to-end checks passed. Screenshots: ${run.shots}`);
  } finally {
    await run.stop();
  }
})().catch((error) => {
  console.error("E2E FAILED:", error);
  process.exitCode = 1;
});
