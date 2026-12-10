// End-to-end: a new coach signs up and uses every page. Real backend, real Neon, real AI key.
// Run (backend API + worker + frontend running):
//   NODE_PATH=$(npm root -g) node e2e/flow.cjs <screenshot dir> <file with ANTHROPIC_API_KEY=...>
// Needs Playwright (npm i -g playwright) and Google Chrome. Costs one real research question (~$0.20).
// Creates a throwaway account and deletes it at the end.
const { chromium } = require("playwright");
const fs = require("fs");
const BASE = process.env.BASE_URL || "http://localhost:3100";
const SHOTS = process.argv[2];
const key = fs.readFileSync(process.argv[3], "utf8").match(/^ANTHROPIC_API_KEY=(.*)$/m)[1].trim().replace(/^["']|["']$/g, "");
const email = `e2e-${Date.now()}@example.com`, password = "E2e-pass-" + Math.random().toString(36).slice(2, 10);
const log = (ok, msg) => console.log(`${ok ? "PASS" : "FAIL"}  ${msg}`);
let failures = 0;
const check = (cond, msg) => { log(cond, msg); if (!cond) failures++; };

(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const shot = (n) => page.screenshot({ path: `${SHOTS}/${n}.png`, fullPage: true });
  const text = () => page.locator("body").innerText();

  // 1. signed out -> sign-in
  await page.goto(`${BASE}/dashboard`);
  check(page.url().includes("/auth/sign-in"), "signed-out visitor is sent to sign-in");

  // 1b. legal pages are public and linked from sign-up
  for (const path of ["/terms", "/privacy", "/costs"]) {
    await page.goto(`${BASE}${path}`);
    check(page.url().endsWith(path) && (await page.locator("h1").count()) === 1, `${path} is public`);
  }
  await page.goto(`${BASE}/auth/sign-up`);
  check((await page.locator("a[href='/terms']").count()) > 0, "sign-up links to the terms");

  // 2. sign up
  await page.goto(`${BASE}/auth/sign-up`);
  await page.fill("#name", "E2E Coach");
  await page.fill("#email", email);
  await page.fill("#password", password);
  await page.click("button[type=submit]");
  await page.waitForURL("**/dashboard", { timeout: 30000 });
  await page.getByText("Finish setup (0/3)").waitFor({ timeout: 30000 });
  check(true, "sign-up lands on dashboard with setup 0/3");
  await shot("01-dashboard-new");

  // 3. profile
  await page.goto(`${BASE}/settings/profile`);
  await page.fill("#niche", "Online fat-loss coaching for working women in India");
  await page.fill("#audience", "Women 25-40 in metro cities with desk jobs");
  await page.fill("#offers", "12-week program, ₹12,000\nMonthly WhatsApp check-ins, ₹2,500");
  await page.fill("#competitors", "Fittr\nHealthifyMe");
  await page.click("button[type=submit]");
  await page.getByText("Profile saved.").waitFor({ timeout: 30000 });
  await page.reload();
  check((await page.inputValue("#niche")).startsWith("Online fat-loss"), "profile saved and reloads with values");
  check((await page.inputValue("#offers")).includes("₹2,500"), "list fields round-trip (offers)");

  // 4. keys: a bad key is refused, the real one works and is never shown
  await page.goto(`${BASE}/settings/keys`);
  await page.fill("#key", "sk-ant-this-is-not-a-real-key-123456");
  await page.click("button[type=submit]");
  await page.getByText("rejected this key").waitFor({ timeout: 30000 });
  check(true, "invalid key is rejected with a clear message");
  await page.fill("#key", key);
  await page.click("button[type=submit]");
  await page.getByText("Key works.").waitFor({ timeout: 30000 });
  await page.getByText("Working").waitFor();
  check(!(await page.content()).includes(key), "valid key saved; full key never appears in the page");
  await shot("02-keys");

  // 5. telegram: no public URL on this machine -> clear message
  await page.goto(`${BASE}/settings/telegram`);
  await page.fill("#token", "123456789:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA");
  await page.click("button[type=submit]");
  await page.getByText("no public HTTPS address").waitFor({ timeout: 30000 });
  check(true, "telegram connect explains the missing public URL");
  await shot("03-telegram");

  // 6. limit
  await page.goto(`${BASE}/settings/account`);
  await page.fill("#daily_limit_usd", "1");
  await page.click("form:has(#daily_limit_usd) button[type=submit]");
  await page.getByText("Daily limit saved.").waitFor({ timeout: 30000 });
  check(true, "daily limit saved");

  // 6b. weekly brief
  await page.goto(`${BASE}/settings/brief`);
  await page.check("input[name=enabled]");
  await page.selectOption("#weekday", "4");
  await page.selectOption("#hour", "7");
  await page.click("button[type=submit]");
  await page.getByText("Weekly brief is on.").waitFor({ timeout: 30000 });
  await page.reload();
  check((await page.inputValue("#weekday")) === "4" && (await page.inputValue("#hour")) === "7"
    && (await page.isChecked("input[name=enabled]")), "weekly brief saved and reloads");
  await shot("03b-weekly-brief");

  // 7. dashboard shows progress
  await page.goto(`${BASE}/dashboard`);
  await page.getByText("Finish setup (2/3)").waitFor({ timeout: 30000 });
  check((await text()).includes("of $1.00"), "dashboard shows 2/3 and the new limit");

  // 8. ask -> worker -> report
  await page.goto(`${BASE}/ask`);
  await page.fill("#text", "Which short-video hooks are working for Indian fitness coaches this month?");
  await page.click("button[type=submit]");
  await page.getByText(/Waiting|Researching/).first().waitFor({ timeout: 30000 });
  check(true, "question queued; status shows");
  await shot("04-ask-running");
  await page.getByText("Open the report →").waitFor({ timeout: 400000 });
  await shot("05-ask-done");
  await page.click("text=Open the report →");
  await page.waitForURL("**/reports/*");
  await page.getByText("What this means for you").waitFor({ timeout: 30000 });
  const sources = await page.locator("a:has-text('Source')").count();
  check(sources > 0, `report page shows findings with sources (${sources})`);
  await page.locator("button:has-text('Useful')").first().click();
  await page.locator("button:has-text('Useful').bg-emerald-50").first().waitFor({ timeout: 30000 });
  check(true, "feedback button saves");
  await shot("06-report");
  const reportUrl = page.url();

  // 9. reports list
  await page.goto(`${BASE}/reports`);
  check((await page.locator("a[href^='/reports/']").count()) >= 1, "reports list shows the report");

  // 10. not someone else's report
  const res = await page.goto(`${BASE}/reports/999999999`);
  check((await text()).toLowerCase().includes("not found") || res.status() === 404, "unknown report id shows not found");

  // 11. sign out, wrong password, sign in, reload keeps session
  await page.goto(`${BASE}/dashboard`);
  await page.click("text=Sign out");
  await page.waitForURL("**/auth/sign-in");
  await page.goto(`${BASE}/dashboard`);
  check(page.url().includes("/auth/sign-in"), "after sign-out the dashboard is protected again");
  await page.fill("#email", email);
  await page.fill("#password", "wrong-password-123");
  await page.click("button[type=submit]");
  await page.getByText("Wrong email or password.").waitFor({ timeout: 30000 });
  check(true, "wrong password shows a clear message");
  await page.fill("#password", password);
  await page.click("button[type=submit]");
  await page.waitForURL("**/dashboard", { timeout: 30000 });
  await page.reload();
  await page.getByText("Recent reports").waitFor({ timeout: 30000 });
  check(page.url().endsWith("/dashboard"), "sign-in works and the session survives a reload");
  await page.goto(reportUrl);
  await page.getByText("What this means for you").waitFor({ timeout: 30000 });

  // 12. delete account
  await page.goto(`${BASE}/settings/account`);
  await page.fill("#confirm", "DELETE");
  await page.click("text=Delete everything");
  await page.waitForURL(BASE + "/", { timeout: 30000 });
  check(true, "account deleted, back on the landing page");
  await page.goto(`${BASE}/dashboard`);
  check(page.url().includes("/auth/sign-in"), "deleted account is signed out");

  check(errors.length === 0, `no browser errors${errors.length ? ": " + errors.join(" | ") : ""}`);
  await browser.close();
  console.log(failures ? `\n${failures} FAILED` : "\nALL PASSED");
  process.exit(failures ? 1 : 0);
})().catch(async (e) => { console.log("CRASH", e.message.split("\n")[0]); process.exit(2); });
