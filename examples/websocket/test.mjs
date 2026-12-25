import { chromium } from "playwright-core";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { once } from "node:events";
import assert from "node:assert/strict";
const child = spawn(
  process.env.PYTHON || "../../.venv-web/Scripts/python.exe",
  ["-I", "-u", "server.py", "--no-browser"],
  { stdio: ["pipe", "pipe", "inherit"] },
);
let browser;
try {
  const [url] = await once(createInterface({ input: child.stdout }), "line", { signal: AbortSignal.timeout(15000) });
  browser = await chromium.launch(
    process.env.CHANNEL === "bundled" ? {} : { channel: process.env.CHANNEL || "chrome" },
  );
  const page = await browser.newPage({ viewport: { width: 1360, height: 850 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (req) => {
    if (/^https?:/.test(req.url())) errors.push("HTTP request");
  });
  await page.goto(url);
  await page.getByText("Verbunden", { exact: true }).waitFor({ timeout: 8000 });
  await page.getByRole("button", { name: "Alle testen" }).click();
  await page.waitForSelector("[data-finished=true]", { timeout: 45000 });
  console.log(await page.locator("output").innerText());
  const bad = await page.locator("[data-pass=false]").allInnerTexts();
  console.log(bad);
  await page.screenshot({ path: "../../.test-tmp/console.png" });
  assert.deepEqual(bad, []);
  assert.equal(await page.locator("[data-pass=true]").count(), 25);
  const upload = page.getByRole("button", { name: /Datei lesen/ }).first();
  await upload.click();
  await page
    .getByLabel("Datei auswählen")
    .setInputFiles({ name: "demo.txt", mimeType: "text/plain", buffer: Buffer.from("WebSocket!") });
  await page.getByRole("button", { name: /Ausführen/ }).click();
  await page.locator("pre").filter({ hasText: '"bytes": 10' }).waitFor({ timeout: 4000 });
  await page.getByRole("button", { name: "Schema", exact: true }).click();
  assert.match(await page.locator("pre").innerText(), /65536/);
  await page.setViewportSize({ width: 390, height: 844 });
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  assert.deepEqual(errors, []);
} finally {
  await browser?.close();
  child.kill();
}
