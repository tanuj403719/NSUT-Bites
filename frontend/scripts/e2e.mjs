// End-to-end journeys in the installed Google Chrome (headless) against the ISOLATED test backend.
// Usage: APP_URL=http://localhost:5174 node scripts/e2e.mjs <outDir> <stateJson>
// stateJson holds the fictional demo operator's login for the throwaway database (never printed).
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";

const [outDir, stateFile] = process.argv.slice(2);
const base = process.env.APP_URL || "http://localhost:5174";
const state = JSON.parse(readFileSync(stateFile, "utf8"));
const results = [];
const consoleErrors = [];
const run = Date.now().toString(36);
const restaurant = `E2E Kitchen ${run}`;

// Records one check as pass/fail with a short note.
function check(name, ok, note = "") {
  results.push({ name, ok: Boolean(ok), note });
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${note ? `  — ${note}` : ""}`);
}

// Asia/Kolkata wall time N minutes from now, as a datetime-local value.
function kolkataInput(minutesAhead) {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .formatToParts(new Date(Date.now() + minutesAhead * 60_000));
  const get = (type) => parts.find((p) => p.type === type).value;
  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

// A fresh browser context (separate session storage = separate logged-in user).
async function newUser(browser, width = 390) {
  const context = await browser.newContext({ viewport: { width, height: width < 768 ? 844 : 900 } });
  const page = await context.newPage();
  page.on("pageerror", (error) => consoleErrors.push(`${page.url()} :: ${error.message}`));
  page.on("console", (message) => { if (message.type() === "error" && !/status of 4\d\d/.test(message.text())) consoleErrors.push(`${page.url()} :: ${message.text()}`); });
  return { context, page };
}

// Logs in through the real form.
async function login(page, email, password) {
  await page.goto(`${base}/login`);
  await page.getByLabel("E-mail").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 15_000 });
}

// Registers a fictional student through the real form.
async function register(page, name) {
  const email = `e2e-${name.toLowerCase()}-${run}@example.com`;
  await page.goto(`${base}/register`);
  await page.getByLabel("Full name").fill(`${name} Student`);
  await page.getByLabel("E-mail").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(`a long test password ${run}`);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.waitForURL(`${base}/`, { timeout: 15_000 });
  return email;
}

// Saves a full-page screenshot.
async function shot(page, name) {
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${outDir}/${name}.png`, fullPage: true });
}

// Joins the E2E drop as a student, adds dishes, opens the basket and confirms it. Returns the drop URL.
async function studentBuildsBasket(page, dishName, plusClicks, label) {
  await page.goto(`${base}/drops`);
  await page.getByRole("link", { name: new RegExp(`${restaurant} drop`) }).click();
  await page.getByRole("button", { name: "Join Campus Drop" }).click();
  await page.getByRole("heading", { name: "Choose your food" }).waitFor();
  await page.getByText("Simulated price", { exact: true }).first().waitFor({ timeout: 15_000 });
  check(`${label}: joined and sees the simulated menu`, true);
  const card = page.getByRole("article").filter({ hasText: dishName });
  await card.getByRole("button", { name: "Add to basket" }).click();
  for (let i = 0; i < plusClicks; i += 1) await card.getByRole("button", { name: `Add one ${dishName}` }).click();
  await page.waitForTimeout(1200);
  const dropUrl = page.url();
  await page.goto(`${dropUrl}/basket`);
  await page.getByRole("heading", { name: "Your basket" }).waitFor();
  const qtyText = await page.getByRole("group", { name: `Quantity of ${dishName}` }).innerText();
  check(`${label}: basket saved with ${plusClicks + 1} × ${dishName}`, qtyText.includes(String(plusClicks + 1)), `stepper shows "${qtyText.replace(/\s+/g, " ")}"`);
  await page.getByRole("button", { name: "Confirm simulated basket" }).click();
  const dialog = page.getByRole("alertdialog");
  check(`${label}: confirm button disabled until the box is ticked`, await dialog.getByRole("button", { name: "Confirm basket" }).isDisabled());
  await dialog.getByRole("checkbox").check();
  await dialog.getByRole("button", { name: "Confirm basket" }).click();
  await page.getByText("Confirmed — you're counted in the delivery split.").waitFor({ timeout: 10_000 });
  return dropUrl;
}

// Reads "Your delivery share" from the basket estimate panel.
async function deliveryShare(page) {
  const row = page.getByText("Your delivery share", { exact: true }).locator("..");
  return (await row.innerText()).replace(/\s+/g, " ");
}

const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  // 1. Protected route while logged out.
  const anon = await newUser(browser);
  await anon.page.goto(`${base}/drops`);
  await anon.page.waitForURL(/\/login/);
  check("Logged-out visit to /drops redirects to login", anon.page.url().includes("/login?next=%2Fdrops"), anon.page.url().replace(base, ""));
  await anon.context.close();

  // 2. Operator creates a drop (cutoff in 4 minutes) and adds simulated dishes.
  const op = await newUser(browser, 1440);
  await login(op.page, state.operator_email, state.operator_password);
  await op.page.goto(`${base}/operator`);
  await op.page.getByRole("heading", { name: "Operator dashboard" }).waitFor({ timeout: 15_000 });
  check("Operator sees the Operator dashboard", true);
  check("Operator nav link shown for operator role", await op.page.getByRole("link", { name: "Operator" }).first().isVisible());
  await op.page.getByRole("button", { name: "Create drop" }).first().click();
  const createDialog = op.page.getByRole("dialog");
  await createDialog.getByLabel("Title").fill("E2E Lunch Drop");
  await createDialog.getByLabel("Restaurant name").fill(restaurant);
  await createDialog.getByLabel("Restaurant ID").fill(`e2e-${run}`);
  await createDialog.getByLabel("Booking cutoff").fill(kolkataInput(4));
  await createDialog.getByLabel("Pickup starts").fill(kolkataInput(10));
  await createDialog.getByLabel("Pickup ends").fill(kolkataInput(40));
  await createDialog.getByLabel("Goal (students)").fill("5");
  await createDialog.getByLabel("Capacity").fill("10");
  await createDialog.getByLabel("Delivery estimate (₹)").fill("60");
  await shot(op.page, "operator-create-dialog-1440");
  await createDialog.getByRole("button", { name: "Create drop" }).click();
  await createDialog.waitFor({ state: "hidden", timeout: 10_000 });
  const opRow = op.page.getByRole("article").filter({ hasText: restaurant });
  check("Operator: new drop appears in the Open list", await opRow.isVisible());
  await opRow.getByRole("button", { name: "Menu" }).click();
  const menuDialog = op.page.getByRole("dialog");
  for (const [dish, price] of [["Paneer Roll", "89"], ["Veg Momos", "79"], ["Chole Bhature", "99"]]) {
    await menuDialog.getByLabel("Dish name").fill(dish);
    await menuDialog.getByLabel("Price (₹)").fill(price);
    await menuDialog.getByRole("button", { name: "Add dish" }).click();
    await menuDialog.getByText(dish, { exact: true }).waitFor({ timeout: 10_000 });
  }
  check("Operator: 3 simulated dishes added", await menuDialog.getByText("₹89").isVisible());
  await shot(op.page, "operator-menu-dialog-1440");
  await op.page.keyboard.press("Escape");
  const createdAt = Date.now();

  // 3. Student A registers, joins, builds and confirms a basket.
  const a = await newUser(browser, 390);
  const emailA = await register(a.page, "Asha");
  check("Student A registered and landed on Home", await a.page.getByRole("heading", { level: 1 }).innerText().then((t) => /Good (morning|afternoon|evening), Asha/.test(t)));
  await shot(a.page, "home-390");
  const dropUrl = await studentBuildsBasket(a.page, "Paneer Roll", 1, "Student A");
  check("Student A alone: provisional share is the whole ₹60", (await deliveryShare(a.page)).includes("₹60"), await deliveryShare(a.page));
  check("Estimate labelled Provisional", await a.page.getByText("Provisional", { exact: true }).isVisible());
  await shot(a.page, "basket-provisional-390");

  // 4. Student B joins too; A's share halves.
  const b = await newUser(browser, 390);
  await register(b.page, "Bilal");
  await studentBuildsBasket(b.page, "Veg Momos", 0, "Student B");
  await a.page.reload();
  await a.page.getByRole("heading", { name: "Your basket" }).waitFor();
  check("With 2 confirmed baskets, A's provisional share is ₹30", (await deliveryShare(a.page)).includes("₹30"), await deliveryShare(a.page));
  await a.page.goto(dropUrl);
  await a.page.getByText(/2 joined/).first().waitFor({ timeout: 15_000 });
  check("Seat strip shows 2 joined · goal 5", (await a.page.getByText(/2 joined/).first().locator("..").innerText()).includes("goal 5"));
  await shot(a.page, "drop-detail-390");

  // 5. Campus Finds journey on MOCK order data (whatever the backend answers is recorded honestly).
  await a.page.goto(`${base}/finds`);
  await shot(a.page, "finds-390");
  await a.page.goto(`${base}/swiggy`);
  await a.page.waitForTimeout(800);
  const swiggyText = (await a.page.locator("main").innerText()).split("\n").slice(0, 6).join(" | ");
  check("Swiggy page renders a status", /Connected|Not connected|Reconnection needed|Waiting/.test(swiggyText), swiggyText.slice(0, 140));
  await a.page.goto(`${base}/finds/new`);
  await a.page.waitForTimeout(1500);
  const orderButtons = a.page.getByRole("listitem").getByRole("button");
  const orderCount = await orderButtons.count();
  check("Review wizard lists previous orders", orderCount > 0, `${orderCount} orders (mock mode)`);
  if (orderCount > 0) {
    await orderButtons.first().click();
    await a.page.getByRole("button", { name: "Continue" }).click();
    await a.page.waitForTimeout(1200);
    const radios = a.page.getByRole("radio");
    if (await radios.count()) {
      await radios.first().check();
      await a.page.getByRole("button", { name: "Continue" }).click();
      await a.page.locator("label").filter({ has: a.page.getByRole("radio", { name: /^4 stars/ }) }).click();
      await a.page.getByRole("button", { name: "Continue" }).click();
      await a.page.getByRole("textbox").fill("Generous portion and still hot at the gate. Would order again for lunch.");
      await a.page.getByRole("button", { name: "Continue" }).click();
      check("Share button disabled until consent", await a.page.getByRole("button", { name: "Share find" }).isDisabled());
      await a.page.getByRole("checkbox").check();
      await a.page.getByRole("button", { name: "Share find" }).click();
      await a.page.waitForTimeout(2500);
      const outcome = (await a.page.locator("main").innerText()).replace(/\s+/g, " ");
      const shared = outcome.includes("Find shared");
      check("Review submit returned a real backend answer (shared, or a clear refusal)", shared || /mock|verif|can't|cannot|not/i.test(outcome), outcome.slice(0, 220));
      await shot(a.page, "find-submit-result-390");
    } else {
      const reason = (await a.page.locator("main").innerText()).replace(/\s+/g, " ");
      check("Selected order shows its eligibility", /can't be used|eligible|deliver/i.test(reason), reason.slice(0, 200));
    }
  }
  await a.page.goto(`${base}/activity`);
  await shot(a.page, "activity-390");

  // 6. Session expiry: a broken token must log the student out cleanly.
  await b.page.evaluate(() => sessionStorage.setItem("nsut-bites.session", JSON.stringify({ token: "not-a-valid-token", expiresAt: Date.now() + 600000 })));
  await b.page.goto(`${base}/activity`);
  await b.page.waitForURL(/\/login/, { timeout: 15_000 });
  check("Invalid/expired token → logged out with an explanation", await b.page.getByText("Your session ended").isVisible(), b.page.url().replace(base, ""));

  // 7. After the cutoff: operator finalizes; A sees the frozen estimate.
  const waitMs = Math.max(0, createdAt + 4.3 * 60_000 - Date.now());
  console.log(`…waiting ${Math.round(waitMs / 1000)}s for the booking cutoff`);
  await op.page.waitForTimeout(waitMs);
  await op.page.reload();
  const row = op.page.getByRole("article").filter({ hasText: restaurant });
  await row.getByRole("button", { name: "Finalize" }).click();
  await op.page.getByRole("alertdialog").getByRole("button", { name: "Finalize" }).click();
  await op.page.waitForTimeout(1500);
  await op.page.getByRole("button", { name: "Locked", exact: true }).click();
  await op.page.waitForTimeout(800);
  const lockedRow = op.page.getByRole("article").filter({ hasText: restaurant });
  check("Operator: drop is Locked with 2 finalized baskets", (await lockedRow.innerText()).includes("2 finalized baskets"), (await lockedRow.innerText()).replace(/\s+/g, " ").slice(0, 160));
  await shot(op.page, "operator-dashboard-locked-1440");
  await a.page.goto(`${dropUrl}/basket`);
  await a.page.getByRole("heading", { name: "Your basket" }).waitFor();
  check("Student A sees the Finalized simulation estimate", await a.page.getByRole("heading", { name: "Finalized simulation estimate" }).isVisible());
  check("Finalized share is frozen at ₹30", (await deliveryShare(a.page)).includes("₹30"), await deliveryShare(a.page));
  check("No payment/order-confirmation language on the finalized bill", !/payment successful|order placed|order confirmed|track/i.test(await a.page.locator("main").innerText()));
  await shot(a.page, "basket-finalized-390");
  console.log(`(student A: ${emailA})`);
} catch (error) {
  check("Journey completed without an exception", false, error.message.split("\n")[0]);
  for (const context of browser.contexts()) for (const page of context.pages()) await page.screenshot({ path: `${outDir}/failure-${context.pages().indexOf(page)}-${browser.contexts().indexOf(context)}.png` }).catch(() => {});
} finally {
  await browser.close();
  const failed = results.filter((r) => !r.ok).length;
  console.log(`\n${results.length - failed}/${results.length} checks passed. Console/page errors: ${consoleErrors.length}`);
  for (const line of consoleErrors.slice(0, 10)) console.log("  console:", line.slice(0, 200));
}
