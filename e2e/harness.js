// Shared set-up for the browser tests: a migrated SQLite database with the
// synthetic accounts from e2e/seed.py, a local server and sign-in helpers.

const { chromium } = require("playwright");
const { spawn, execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const root = path.resolve(__dirname, "..");
const PASSWORD = "Synthetic-Pass-1234";

async function start({ port = "8766" } = {}) {
  const python = process.env.PYTHON || (fs.existsSync(path.join(root, ".venv/bin/python")) ? path.join(root, ".venv/bin/python") : "python3");
  const base = `http://127.0.0.1:${port}`;
  const workdir = fs.mkdtempSync(path.join(os.tmpdir(), "skychef-e2e-"));
  const shots = process.env.E2E_SCREENSHOTS || path.join(workdir, "screenshots");
  fs.mkdirSync(shots, { recursive: true });
  const pdf = path.join(workdir, "synthetic.pdf");
  fs.writeFileSync(pdf, "%PDF-1.4\n% synthetic test file\n%%EOF\n");
  const databaseUrl = `sqlite:///${path.join(workdir, "e2e.db")}`;
  const env = {
    ...process.env, DATABASE_URL: databaseUrl, COOKIE_SECURE: "false", SECRET_KEY: "e2e-secret-not-for-production",
    ENVIRONMENT: "test", BACKUP_BEFORE_MIGRATE: "false", FRONTEND_ORIGINS: JSON.stringify([base]),
    RUN_AUTOMATION_IN_PROCESS: "false", DOCUMENTS_DIR: path.join(workdir, "docs"), COURSE_IMAGES_DIR: path.join(workdir, "images"),
  };
  execFileSync(python, ["-m", "e2e.seed", databaseUrl], { cwd: root, env, stdio: "inherit" });
  const server = spawn(python, ["-m", "uvicorn", "backend.login.main:app", "--port", port], { cwd: root, env, stdio: "ignore" });
  for (let i = 0; ; i++) {
    try { if ((await fetch(`${base}/ready`)).ok) break; } catch { /* starting */ }
    if (i > 80) { server.kill(); throw new Error("server did not start"); }
    await new Promise((r) => setTimeout(r, 250));
  }
  const browser = await chromium.launch();
  const problems = [];

  async function newPage(options = {}) {
    const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, ...options });
    const page = await context.newPage();
    page.on("console", (m) => { if (m.type() === "error") problems.push(`${page.url()}: ${m.text()}`); });
    page.on("pageerror", (e) => problems.push(`${page.url()}: ${e}`));
    return page;
  }

  async function signIn(identity, { password = PASSWORD, expect = /dashboard/ } = {}) {
    const page = await newPage();
    await page.goto(base + "/");
    await page.fill("#employeeId", identity);
    await page.fill("#password", password);
    await Promise.all([page.waitForURL(expect), page.click("button[type=submit]")]);
    return page;
  }

  return {
    base, browser, shots, pdf, problems, newPage, signIn,
    // Waits for entrance animations (page fade, drawer slide) so the picture
    // shows the settled screen.
    shot: async (page, name, fullPage = true) => {
      await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished.catch(() => null))));
      await page.screenshot({ path: path.join(shots, name), fullPage });
    },
    async stop() { await browser.close(); server.kill(); },
  };
}

/** JSON API call from inside a signed-in page (uses its cookies and CSRF token). */
const api = (page, method, url, body) => page.evaluate(async ([method, url, body]) => {
  const csrf = (await (await fetch("/api/v1/auth/csrf")).json()).csrf_token;
  const r = await fetch(url, { method, headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf }, body: body ? JSON.stringify(body) : undefined });
  return { status: r.status, body: await r.json().catch(() => null) };
}, [method, url, body]);

/** Multipart form call (fields only) from inside a signed-in page. */
const form = (page, url, fields) => page.evaluate(async ([url, fields]) => {
  const csrf = (await (await fetch("/api/v1/auth/csrf")).json()).csrf_token;
  const data = new FormData();
  Object.entries(fields).forEach(([k, v]) => data.append(k, v));
  const r = await fetch(url, { method: "POST", headers: { "X-CSRF-Token": csrf }, body: data });
  return { status: r.status, body: await r.json().catch(() => null) };
}, [url, fields]);

/** Accept the confirmation dialog opened by the last click. */
async function confirm(page) {
  await page.locator("dialog.modal .modal-actions button").last().click();
}

module.exports = { start, api, form, confirm };
