// End-to-end checks of the Arabic interface with synthetic accounts.
// Run from the repository root:  node e2e/request_flow.e2e.js

const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const assert = require("assert");

const root = path.resolve(__dirname, "..");
const python = process.env.PYTHON || (fs.existsSync(path.join(root, ".venv/bin/python")) ? path.join(root, ".venv/bin/python") : "python3");
const port = process.env.E2E_PORT || "8765";
const base = `http://127.0.0.1:${port}`;
const workdir = fs.mkdtempSync(path.join(os.tmpdir(), "skychef-e2e-"));
const shots = process.env.E2E_SCREENSHOTS || path.join(workdir, "screenshots");
fs.mkdirSync(shots, { recursive: true });
const pdf = path.join(workdir, "payslip-question.pdf");
fs.writeFileSync(pdf, "%PDF-1.4\n% synthetic test file\n%%EOF\n");
const databaseUrl = `sqlite:///${path.join(workdir, "e2e.db")}`;
const env = {
  ...process.env, DATABASE_URL: databaseUrl, COOKIE_SECURE: "false", SECRET_KEY: "e2e-secret-not-for-production",
  ENVIRONMENT: "test", BACKUP_BEFORE_MIGRATE: "false", FRONTEND_ORIGINS: JSON.stringify([base]),
  RUN_AUTOMATION_IN_PROCESS: "false", DOCUMENTS_DIR: path.join(workdir, "docs"), COURSE_IMAGES_DIR: path.join(workdir, "images"),
};
const PASSWORD = "Synthetic-Pass-1234";

async function waitForServer() {
  for (let i = 0; i < 80; i++) {
    try { if ((await fetch(`${base}/ready`)).ok) return; } catch { /* starting */ }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error("server did not start");
}

const problems = [];
async function newPage(browser, options = {}) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, ...options });
  const page = await context.newPage();
  page.on("console", (m) => { if (m.type() === "error") problems.push(`${page.url()}: ${m.text()}`); });
  page.on("pageerror", (e) => problems.push(`${page.url()}: ${e}`));
  return page;
}

async function signIn(browser, identity, password = PASSWORD, expect = /dashboard/) {
  const page = await newPage(browser);
  await page.goto(base + "/");
  await page.fill("#employeeId", identity);
  await page.fill("#password", password);
  await Promise.all([page.waitForURL(expect), page.click("button[type=submit]")]);
  return page;
}

const api = (page, method, url, body) => page.evaluate(async ([method, url, body]) => {
  const csrf = (await (await fetch("/api/v1/auth/csrf")).json()).csrf_token;
  const r = await fetch(url, { method, headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: body ? JSON.stringify(body) : undefined });
  return { status: r.status, body: await r.json().catch(() => null) };
}, [method, url, body]);

(async () => {
  execFileSync(python, ["-m", "e2e.seed", databaseUrl], { cwd: root, env, stdio: "inherit" });
  const server = spawn(python, ["-m", "uvicorn", "backend.login.main:app", "--port", port], { cwd: root, env, stdio: "ignore" });
  let browser;
  const passed = [];
  const step = async (name, fn) => { await fn(); passed.push(name); console.log("  ✓", name); };
  try {
    await waitForServer();
    browser = await chromium.launch();
    const employee = await signIn(browser, "E1001");
    const admin = await signIn(browser, "hr.admin@example.com");
    const shot = (page, name, fullPage = true) => page.screenshot({ path: path.join(shots, name), fullPage });

    await step("Arabic right-to-left interface after sign-in by employee ID", async () => {
      assert.match(employee.url(), /\/dashboard$/);
      assert.strictEqual(await employee.getAttribute("html", "dir"), "rtl");
      await employee.waitForSelector(".tiles .tile");
      assert.match(await employee.locator("h1").innerText(), /مرحبًا، أحمد/);
      assert.match(admin.url(), /\/admin\/dashboard$/);
      await admin.waitForSelector(".kpis .kpi");
      await shot(employee, "01-employee-home.png");
    });

    let temporary;
    await step("HR creates an employee and gets a one-time password", async () => {
      await admin.goto(base + "/admin/employees");
      await admin.click("button:has-text('إضافة موظف')");
      const dialog = admin.locator("dialog.modal");
      await dialog.locator("input[name=employee_number]").fill("E1003");
      await dialog.locator("input[name=name]").fill("كريم حسن");
      await dialog.locator("select[name=department_id]").selectOption({ label: "العمليات" });
      await dialog.locator("button[type=submit]").click();
      await admin.waitForSelector(".temp-password");
      temporary = (await admin.locator(".temp-password").innerText()).trim();
      assert.match(temporary, /^[A-Za-z0-9]{4}-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}$/);
      await shot(admin, "02-hr-temporary-password.png", false);
      await admin.keyboard.press("Escape");
    });

    await step("first sign-in forces a password change", async () => {
      const fresh = await signIn(browser, "E1003", temporary, /change-password/);
      await fresh.waitForSelector("input[name=current]");
      await fresh.fill("input[name=current]", temporary);
      await fresh.fill("input[name=next]", "29801011234567");
      await fresh.fill("input[name=repeat]", "29801011234567");
      await fresh.click("button[type=submit]");
      await fresh.waitForSelector(".alert-error");  // national-ID style numbers are refused
      await fresh.fill("input[name=next]", "Karim-Strong-2026");
      await fresh.fill("input[name=repeat]", "Karim-Strong-2026");
      await Promise.all([fresh.waitForURL(/\/dashboard$/), fresh.click("button[type=submit]")]);
      await fresh.context().close();
    });

    let reference;
    await step("employee submits a salary inquiry with an attachment", async () => {
      await employee.goto(base + "/hr-services/salary");
      await employee.fill("textarea[name=message]", "لم يُحتسب العمل الإضافي لشهر نوفمبر في كشف المرتب.");
      await employee.setInputFiles("input[type=file]", pdf);
      await employee.click("form button[type=submit]");
      await employee.waitForSelector(".success-panel");
      reference = (await employee.locator(".reference").innerText()).trim();
      assert.match(reference, /^SAL-\d{4}-\d{6}$/);
      await shot(employee, "03-employee-submitted.png");
    });

    await step("employee tracks the request with its document", async () => {
      await employee.click(".success-panel a.btn-primary");
      await employee.waitForSelector(`dialog.drawer .meta-row:has-text("${reference}")`);
      assert.ok((await employee.locator("dialog.drawer .doc-list li").count()) === 1);
      assert.match(await employee.locator("dialog.drawer .meta-row .badge").first().innerText(), /قيد الانتظار/);
      await shot(employee, "03b-employee-drawer.png", false);
    });

    await step("HR assigns, reviews, adds a private note and responds", async () => {
      await admin.goto(base + "/admin/requests?category=salary");
      await admin.waitForSelector(".segments .segment.active");
      await shot(admin, "04a-hr-inbox.png", false);
      await admin.click(`tr:has-text("${reference}") button.row-title`);
      await admin.waitForSelector("dialog.drawer #hr-assignee");
      await admin.selectOption("#hr-assignee", { label: "هناء المسؤولة" });
      await admin.waitForSelector("dialog.drawer .alert-success");
      await admin.click("dialog.drawer button[data-action=under_review]");
      await admin.waitForSelector("dialog.drawer .meta-row .badge.status-under_review");
      await admin.click("dialog.drawer .segment:has-text('ملاحظة داخلية')");
      await admin.fill("#hr-message", "تذكرة الرواتب رقم 4411 (داخلي)");
      await admin.click("dialog.drawer button[data-action=note]");
      await admin.waitForSelector("dialog.drawer .timeline li.internal");
      await admin.fill("#hr-message", "تم التأكد من ساعات العمل الإضافي وستُصرف مع راتب ديسمبر.");
      await admin.click("dialog.drawer button[data-action=responded]");
      await admin.waitForSelector("dialog.drawer .meta-row .badge.status-responded");
      const text = await admin.locator("dialog.drawer").innerText();
      assert.ok(!/\[object|undefined|\bnull\b/.test(text));
      await shot(admin, "04-hr-request-detail.png");
    });

    await step("employee sees the response but not the private note", async () => {
      await employee.reload();
      await employee.waitForSelector("dialog.drawer .meta-row .badge.status-responded");
      const text = await employee.locator("dialog.drawer").innerText();
      assert.ok(text.includes("ستُصرف مع راتب ديسمبر"));
      assert.ok(!text.includes("4411") && !text.includes("هناء"));
      assert.ok(!/\[object|undefined|\bnull\b/.test(text));
      assert.ok(Number(await employee.locator(".bell-button .count-badge").innerText()) >= 2);
      await shot(employee, "05-employee-request-detail.png");
    });

    await step("HR publishes a course to one department; only that department sees it", async () => {
      await admin.goto(base + "/admin/courses");
      await admin.click("button:has-text('إضافة دورة')");
      const dialog = admin.locator("dialog.modal");
      const start = new Date(Date.now() + 5 * 86400000).toISOString().slice(0, 10);
      await dialog.locator("input[name=title]").fill("السلامة الغذائية");
      await dialog.locator("textarea[name=description]").fill("دورة تنشيطية في معايير سلامة الغذاء.");
      await dialog.locator("input[name=start_date]").fill(start);
      await dialog.locator("input[name=location]").fill("قاعة التدريب");
      await dialog.locator("input[type=radio][value=selected]").check();
      await dialog.locator(".check-grid label.check:has-text('العمليات') input").check();
      await dialog.locator("button[type=submit]").click();
      await admin.waitForSelector("dialog.drawer .legend:has-text('2 مكلف')");
      await employee.goto(base + "/courses");
      await employee.waitForSelector(".course-card");
      await employee.check("input[name=decision][value=excused]");
      await employee.fill("textarea[name=reason]", "مناوبة في نفس اليوم");
      await employee.click(".course-card button[type=submit]");
      await employee.waitForSelector(".course-card p:has-text('اعتذرت')");
      const other = await signIn(browser, "E1002");
      await other.goto(base + "/courses");
      await other.waitForSelector(".empty");
      await other.context().close();
      await admin.reload();
      await admin.waitForSelector("dialog.drawer td:has-text('مناوبة في نفس اليوم')");
      await shot(admin, "06-hr-course.png");
    });

    await step("requests are closed on non-working days with an explanation", async () => {
      const today = new Date(new Date().toLocaleString("en-US", { timeZone: "Africa/Cairo" })).getDay(); // JS: Sunday = 0
      const pythonToday = (today + 6) % 7;
      const result = await api(admin, "PUT", "/api/v1/admin/settings", { working_days: [0, 1, 2, 3, 4, 5, 6].filter((d) => d !== pythonToday) });
      assert.strictEqual(result.status, 200);
      await employee.goto(base + "/hr-services/holidays");
      await employee.waitForSelector(".alert-warning");
      assert.ok(await employee.locator("form button[type=submit]").isDisabled());
      const blocked = await api(employee, "POST", "/api/v1/hr/services/salary/messages", { message: "x" });
      assert.strictEqual(blocked.status, 409);
      await shot(employee, "07-employee-closed-day.png");
      await employee.goto(base + "/requests");  // other pages keep working
      await employee.waitForSelector(".rows li");
    });

    await step("HR dashboard, reports, automation, audit and settings pages render real data", async () => {
      for (const [url, selector, name] of [
        ["/admin/dashboard", ".kpis .kpi", "08-hr-dashboard.png"],
        ["/admin/employees", ".rows li", "08b-hr-employees.png"],
        ["/admin/reports", ".table", "09-hr-reports.png"],
        ["/admin/automation", ".stat-grid .kpi", "10-hr-automation.png"],
        ["/admin/audit-logs", ".table", null],
        ["/admin/settings", ".settings-form", "11-hr-settings.png"],
        ["/admin/departments", ".table", null],
        ["/admin/documents", ".table", null],
        ["/admin/activities", ".toolbar", null],
      ]) {
        await admin.goto(base + url);
        await admin.waitForSelector(selector);
        if (name) await shot(admin, name);
      }
    });

    await step("employees cannot open HR pages", async () => {
      await employee.goto(base + "/admin/employees");
      assert.match(employee.url(), /\/dashboard$/);
    });

    await step("mobile layout: no horizontal scroll, menu opens", async () => {
      const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, storageState: await employee.context().storageState() });
      const page = await mobile.newPage();
      page.on("pageerror", (e) => problems.push(String(e)));
      for (const url of ["/dashboard", "/requests", "/hr-services/holidays", "/courses"]) {
        await page.goto(base + url);
        await page.waitForSelector("main h1");
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        assert.ok(overflow <= 0, `${url} scrolls horizontally by ${overflow}px`);
      }
      await page.goto(base + "/dashboard");
      await page.waitForSelector(".tile");
      await page.screenshot({ path: path.join(shots, "12a-mobile-home.png"), fullPage: true });
      await page.click(".menu-toggle");
      await page.waitForSelector("body.nav-open");
      await page.waitForTimeout(400); // slide-in animation
      const box = await page.locator("#sidebar").boundingBox();
      assert.ok(box && box.x >= 0 && box.x + box.width <= 391, `menu is off screen: ${JSON.stringify(box)}`);
      await page.screenshot({ path: path.join(shots, "12-mobile-menu.png") });
      await mobile.close();
    });

    await step("no browser errors or blocked scripts", async () => {
      // Expected rejections (403/404/409/422) are logged by the browser as failed loads.
      const relevant = problems.filter((p) => !/status of 4(0[349]|22)/.test(p));
      assert.deepStrictEqual(relevant, []);
    });
    console.log(`\n${passed.length} end-to-end checks passed. Screenshots: ${shots}`);
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
})().catch((error) => {
  console.error("E2E FAILED:", error);
  process.exitCode = 1;
});
