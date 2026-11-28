// End-to-end: employee submits -> HR reviews and responds -> employee sees it.
// Run from the repository root:  node e2e/request_flow.e2e.js
// Uses synthetic accounts in a throwaway database.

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
const databaseUrl = `sqlite:///${path.join(workdir, "e2e.db")}`;
const env = {
  ...process.env,
  DATABASE_URL: databaseUrl,
  COOKIE_SECURE: "false",
  SECRET_KEY: "e2e-secret-not-for-production",
  ENVIRONMENT: "test",
  BACKUP_BEFORE_MIGRATE: "false",
  FRONTEND_ORIGINS: JSON.stringify([base]),
};

async function waitForServer() {
  for (let i = 0; i < 60; i++) {
    try {
      const response = await fetch(`${base}/ready`);
      if (response.ok) return;
    } catch (_) { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error("server did not start");
}

async function signIn(browser, identity) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  const problems = [];
  page.on("console", (m) => { if (m.type() === "error") problems.push(m.text()); });
  page.on("pageerror", (e) => problems.push(String(e)));
  await page.goto(base + "/");
  await page.fill("#employeeId", identity);
  await page.fill("#password", "Synthetic-Pass-1234");
  await Promise.all([page.waitForURL(/dashboard/), page.click("button[type=submit]")]);
  return { context, page, problems };
}

(async () => {
  execFileSync(python, ["-m", "e2e.seed", databaseUrl], { cwd: root, env, stdio: "inherit" });
  const server = spawn(python, ["-m", "uvicorn", "backend.login.main:app", "--port", port], { cwd: root, env, stdio: "ignore" });
  let browser;
  const results = [];
  const step = async (name, fn) => { await fn(); results.push(name); console.log("  ✓", name); };
  try {
    await waitForServer();
    browser = await chromium.launch();

    const employee = await signIn(browser, "emp.one@example.com");
    const admin = await signIn(browser, "hr.admin@example.com");

    await step("role-based redirect after sign-in", async () => {
      assert.match(employee.page.url(), /\/dashboard$/);
      assert.match(admin.page.url(), /\/admin\/dashboard$/);
    });

    await step("signed-in user visiting the login page is redirected", async () => {
      await employee.page.goto(base + "/");
      assert.match(employee.page.url(), /\/dashboard$/);
    });

    let reference;
    await step("employee submits a salary inquiry and gets a reference", async () => {
      await employee.page.goto(base + "/hr-services/salary");
      await employee.page.fill("#message", "My overtime for November is missing from the payslip.");
      await employee.page.click("#salary-form button[type=submit]");
      await employee.page.waitForSelector("#salary-feedback[data-kind=success]");
      const text = await employee.page.locator("#salary-feedback").innerText();
      reference = text.match(/SAL-\d{4}-\d{6}/)[0];
      await employee.page.screenshot({ path: path.join(shots, "1-employee-submitted.png") });
    });

    await step("double-click does not create duplicate requests", async () => {
      await employee.page.fill("#message", "Second question");
      await employee.page.evaluate(() => document.getElementById("salary-feedback").removeAttribute("data-kind"));
      await employee.page.dblclick("#salary-form button[type=submit]");
      await employee.page.waitForSelector("#salary-feedback[data-kind=success]");
      await employee.page.waitForTimeout(500);
      const count = await employee.page.evaluate(async () => (await (await fetch("/api/v1/requests")).json()).total);
      assert.strictEqual(count, 2);
    });

    await step("employee sees the request in My Requests", async () => {
      await employee.page.click("#salary-feedback a");
      await employee.page.waitForSelector("#my-request-detail h2");
      await employee.page.click(`#my-requests-rows button:has-text("${reference}")`);
      await employee.page.waitForSelector(`#my-request-detail h2:has-text("${reference}")`);
      assert.ok(await employee.page.locator("#my-requests-rows tr").count() >= 1);
      assert.strictEqual(await employee.page.locator("#my-request-detail .status").innerText(), "Pending");
    });

    await step("HR dashboard shows live figures", async () => {
      await admin.page.reload();
      await admin.page.waitForSelector("#admin-stats .stat");
      const open = await admin.page.locator("#admin-stats .stat-value").first().innerText();
      assert.strictEqual(open, "2");
      await admin.page.screenshot({ path: path.join(shots, "2-admin-dashboard.png"), fullPage: true });
    });

    await step("HR is notified of the new request", async () => {
      assert.strictEqual(await admin.page.locator("#bell-count").innerText(), "2");
    });

    await step("HR assigns, reviews and responds", async () => {
      await admin.page.goto(base + "/admin/requests");
      await admin.page.click(`#admin-requests-rows button:has-text("${reference}")`);
      await admin.page.waitForSelector("#admin-request-detail #ar-assignee");
      await admin.page.selectOption("#ar-assignee", { label: "Hana Admin" });
      await admin.page.waitForSelector('#admin-request-detail .feedback[data-kind=success]');
      await admin.page.click('#admin-request-detail button:has-text("Start review")');
      await admin.page.waitForSelector('#admin-request-detail .status:has-text("Under review")');
      await admin.page.fill("#ar-message", "Checked with payroll: overtime will be paid with December salary.");
      await admin.page.click('#admin-request-detail button:has-text("Add message")');
      await admin.page.waitForSelector('#admin-request-detail .feedback[data-kind=success]');
      await admin.page.fill("#ar-message", "Payroll ticket 4411 (internal)");
      await admin.page.check("#ar-internal");
      await admin.page.click('#admin-request-detail button:has-text("Add message")');
      await admin.page.waitForSelector('#admin-request-detail .timeline .internal');
      await admin.page.fill("#ar-message", "Your overtime is confirmed and will be included in December.");
      await admin.page.click('#admin-request-detail button:has-text("Send response")');
      await admin.page.waitForSelector('#admin-request-detail .status:has-text("Responded")');
      const text = await admin.page.locator("#admin-request-detail").innerText();
      assert.ok(!/\[object|\bnull\b|undefined/.test(text), "detail view shows raw object/null text");
      await admin.page.screenshot({ path: path.join(shots, "3-admin-request-detail.png"), fullPage: true });
    });

    await step("employee sees HR's response, not the internal note", async () => {
      await employee.page.reload();
      await employee.page.waitForSelector('#my-request-detail .status:has-text("Responded")');
      const detail = await employee.page.locator("#my-request-detail").innerText();
      assert.ok(detail.includes("Your overtime is confirmed"));
      assert.ok(detail.includes("Checked with payroll"));
      assert.ok(!detail.includes("Payroll ticket 4411"));
      assert.ok(!detail.includes("Hana Admin"));
      assert.ok(!/\[object|\bnull\b|undefined/.test(detail));
      await employee.page.screenshot({ path: path.join(shots, "4-employee-response.png"), fullPage: true });
    });

    await step("HR sees holiday details correctly formatted", async () => {
      const holiday = await employee.page.evaluate(async () => {
        const csrf = (await (await fetch("/api/v1/auth/csrf")).json()).csrf_token;
        const r = await fetch("/api/v1/hr/services/holidays/requests", { method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          body: JSON.stringify({ start_date: "2026-12-20", end_date: "2026-12-24", reason: "Family visit" }) });
        return r.json();
      });
      await admin.page.goto(base + `/admin/requests?id=${holiday.id}`);
      await admin.page.waitForSelector("#admin-request-detail dl.details");
      const text = await admin.page.locator("#admin-request-detail").innerText();
      assert.ok(text.includes("First day") && text.includes("2026-12-20"), "holiday dates shown");
      assert.ok(!/\[object|\bnull\b|undefined/.test(text), "detail view shows raw object/null text");
    });

    await step("employee gets notifications and can open them", async () => {
      const badge = await employee.page.locator("#bell-count").innerText();
      assert.ok(Number(badge) >= 2);
      await employee.page.click("#bell");
      await employee.page.waitForSelector("#bell-list li.unread");
      await employee.page.screenshot({ path: path.join(shots, "5-employee-notifications.png") });
    });

    await step("employee opening an HR page is sent back to their dashboard", async () => {
      await employee.page.goto(base + "/admin/requests");
      assert.match(employee.page.url(), /\/dashboard$/);
      const api = await employee.page.evaluate(async () => (await fetch("/api/v1/admin/requests")).status);
      assert.strictEqual(api, 403);
      employee.problems.length = 0; // the deliberate 403 above is logged by the browser
    });

    await step("expired session on a page goes to sign-in", async () => {
      const anonymous = await browser.newContext();
      const page = await anonymous.newPage();
      await page.goto(base + "/requests");
      assert.match(page.url(), /\/\?expired=1$/);
      await anonymous.close();
    });

    await step("mobile layout has no horizontal scroll", async () => {
      const mobile = await browser.newContext({ viewport: { width: 375, height: 800 }, storageState: await employee.context.storageState() });
      const page = await mobile.newPage();
      await page.goto(base + "/requests");
      await page.waitForSelector("#my-requests-rows tr");
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      assert.ok(overflow <= 0, `page scrolls horizontally by ${overflow}px`);
      await page.screenshot({ path: path.join(shots, "6-mobile-my-requests.png"), fullPage: true });
      await mobile.close();
    });

    await step("no browser errors or CSP violations", async () => {
      assert.deepStrictEqual([...employee.problems, ...admin.problems], []);
    });

    console.log(`\n${results.length} end-to-end checks passed. Screenshots: ${shots}`);
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
})().catch((error) => {
  console.error("E2E FAILED:", error);
  process.exitCode = 1;
});
