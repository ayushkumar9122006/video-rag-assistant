// Drives the running app in a real browser: real API, worker, models, and language model.
//
//   BASE_URL=http://127.0.0.1:5173 VIDEO_URL=https://youtu.be/... TRANSCRIPT=file.srt \
//   QUESTION="..." SHOTS=docs/screenshots node scripts/e2e.mjs
//
// It adds a video, so use a scratch database. Needs Playwright.
import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const { BASE_URL = "http://127.0.0.1:5173", VIDEO_URL, TRANSCRIPT, QUESTION, SHOTS } = process.env;
assert(VIDEO_URL && TRANSCRIPT && QUESTION, "Set VIDEO_URL, TRANSCRIPT, and QUESTION");
if (SHOTS) mkdirSync(SHOTS, { recursive: true });

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2 });
const problems = [];
const local = (url) => url.startsWith(BASE_URL);
page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
page.on("response", (r) => local(r.url()) && r.status() >= 400 && problems.push(`${r.status()} ${r.url()}`));
page.on("console", (m) => {
  if (m.type() === "error" && !/Failed to load resource|youtube|ERR_/i.test(m.text())) problems.push(m.text());
});
page.on("dialog", (d) => d.accept());

const step = async (name, run) => {
  const started = Date.now();
  await run();
  console.log(`ok  ${name} (${((Date.now() - started) / 1000).toFixed(1)} s)`);
};
const shot = (name) => SHOTS && page.screenshot({ path: `${SHOTS}/${name}.png` });
const open = (path) => page.goto(BASE_URL + path, { waitUntil: "domcontentloaded" });
const button = (name) => page.getByRole("button", { name });
const LONG = { timeout: 90_000 };

try {
  await step("add a video with its transcript", async () => {
    await open("/add");
    await page.getByLabel(/^Link/).fill(VIDEO_URL);
    await page.getByRole("combobox").selectOption("file");
    await page.getByLabel(/Transcript file/).setInputFiles(TRANSCRIPT);
    await shot("add-video");
    await page.locator("form").getByRole("button", { name: "Add video" }).click();
    await page.getByLabel("Your question").waitFor(LONG);
  });
  const workspace = new URL(page.url()).pathname;

  await step("ask and get a cited answer", async () => {
    await page.getByLabel("Your question").fill(QUESTION);
    await button("Ask").click();
    const answer = page.getByRole("list", { name: "Conversation" });
    await answer.getByText("How this was found").waitFor(LONG);
    assert(await answer.getByRole("button", { name: /^Play / }).count(), "the answer has no citation");
    await shot("workspace");
  });
  await step("the answer is still there after a reload", async () => {
    await page.reload();
    await page.getByText("How this was found").waitFor();
  });
  await step("an off-topic question is declined", async () => {
    await page.getByLabel("Your question").fill("What is the best recipe for sourdough bread?");
    await button("Ask").click();
    await page.getByText("Not enough evidence", { exact: true }).waitFor(LONG);
  });
  await step("save an answer and write a note", async () => {
    await button("Save to notes").first().click();
    await button("Saved to notes").waitFor();
    await page.getByRole("tab", { name: "My notes" }).click();
    await button("Write a note").click();
    await page.getByLabel("Title").fill("Review this part");
    await button("Save note").click();
    await page.getByRole("heading", { name: "Review this part" }).waitFor();
  });
  await step("create a summary", async () => {
    await page.getByRole("tab", { name: "Summary" }).click();
    await button("Create summary").click();
    await button("Delete summary").waitFor(LONG);
  });
  await step("create study notes", async () => {
    await page.getByRole("tab", { name: "Study notes" }).click();
    await button("Create study notes").click();
    await button("Delete study notes").waitFor(LONG);
    await shot("study-notes");
  });
  await step("create and take a quiz", async () => {
    await page.getByRole("tab", { name: "Quiz" }).click();
    await page.getByLabel("Questions").selectOption("3");
    await button("Create quiz").click();
    await button("Check answers").waitFor(LONG);
    for (const group of await page.getByRole("group").all()) await group.getByRole("radio").first().check();
    await button("Check answers").click();
    await page.getByText(/You got \d of 3 right/).waitFor();
    await shot("quiz");
  });
  await step("compare several videos", async () => {
    await open("/multi");
    const boxes = page.getByRole("checkbox");
    await boxes.first().waitFor();
    if ((await boxes.count()) < 2) return console.log("    skipped: only one video in the library");
    await boxes.nth(0).check();
    await boxes.nth(1).check();
    await page.getByRole("tab", { name: "Compare" }).click();
    await button("Create comparison").click();
    await button("Delete comparison").waitFor(LONG);
    await shot("multi-video");
  });
  await step("every page loads", async () => {
    const pages = { "/": "Dashboard", "/videos": "Video library", "/chat": "AI chat", "/summaries": "Summaries",
      "/notes": "Notes", "/quizzes": "Quizzes", "/evaluation": "Evaluation", "/settings": "Settings" };
    for (const [path, title] of Object.entries(pages)) {
      await open(path);
      await page.getByRole("heading", { level: 1, name: title }).waitFor();
      await page.getByRole("status").first().waitFor({ state: "detached" }).catch(() => {});
      await shot(title.toLowerCase().replaceAll(" ", "-"));
    }
  });
  await step("nothing overflows on a phone", async () => {
    await page.setViewportSize({ width: 375, height: 740 });
    for (const path of ["/", "/videos", "/add", "/chat", "/summaries", "/notes", "/quizzes", "/multi",
      "/evaluation", "/settings", workspace]) {
      await open(path);
      await page.getByRole("heading", { level: 1 }).waitFor();
      await page.waitForTimeout(300);
      const extra = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      assert(extra <= 0, `${path} is ${extra}px too wide`);
    }
    await shot("workspace-phone");
  });
  assert.deepEqual(problems, [], "errors in the browser");
  console.log("\nAll steps passed.");
} catch (error) {
  await page.screenshot({ path: `${SHOTS ?? "."}/failure.png` });
  console.error(error, problems);
  process.exitCode = 1;
} finally {
  await browser.close();
}
