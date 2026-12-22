// Takes screenshots of app pages in the installed Google Chrome (headless, throwaway profile).
// Usage: node scripts/shot.mjs <outDir> <path> [widths=390,1440] [sessionFile]
// sessionFile (optional): a JSON {token, expiresAt} put into sessionStorage first, to view signed-in pages.
import { chromium } from "playwright-core";
import { readFileSync } from "node:fs";

const [outDir, path = "/", widthsArg = "390,1440", sessionFile] = process.argv.slice(2);
const base = process.env.APP_URL || "http://localhost:5173";
const widths = widthsArg.split(",").map(Number);
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  for (const width of widths) {
    const context = await browser.newContext({ viewport: { width, height: width < 768 ? 844 : 900 }, deviceScaleFactor: 1 });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => message.type() === "error" && errors.push(message.text()));
    if (sessionFile) {
      const session = readFileSync(sessionFile, "utf8");
      await page.goto(base + "/login");
      await page.evaluate((value) => sessionStorage.setItem("nsut-bites.session", value), session);
    }
    await page.goto(base + path, { waitUntil: "networkidle" });
    // Scroll through the page so lazy-loaded images load before the full-page capture, then back to the top.
    await page.evaluate(async () => { for (let y = 0; y < document.body.scrollHeight; y += 600) { window.scrollTo(0, y); await new Promise((r) => setTimeout(r, 60)); } window.scrollTo(0, 0); });
    await page.waitForTimeout(700);
    const name = `${outDir}/${path.replace(/[^a-z0-9]+/gi, "_").replace(/^_|_$/g, "") || "root"}-${width}.png`;
    await page.screenshot({ path: name, fullPage: true });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    console.log(`${name}  horizontal-overflow=${overflow}px  errors=${errors.length ? errors.join(" | ") : "none"}`);
    await context.close();
  }
} finally {
  await browser.close();
}
