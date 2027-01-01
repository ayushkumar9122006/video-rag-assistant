// Accessibility audit of the running app: axe-core (WCAG 2.2 A and AA) on every page and tab in
// light and dark mode, plus keyboard checks that axe cannot make.
//
//   BASE_URL=http://127.0.0.1:5173 node scripts/a11y.mjs
//
// It only reads. For full coverage the library needs a video with a chat, a summary, notes, and a quiz.
// Needs Playwright, and axe-core from `npm install` in frontend/.
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const axePath = require.resolve("../frontend/node_modules/axe-core/axe.min.js");
const { BASE_URL = "http://127.0.0.1:5173" } = process.env;
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const PAGES = ["/", "/videos", "/add", "/chat", "/summaries", "/notes", "/quizzes", "/multi", "/evaluation", "/settings"];

const browser = await chromium.launch();
const problems = [];
let scans = 0;

const settle = async (page) => {
  await page.getByRole("heading", { level: 1 }).waitFor();
  await page.waitForTimeout(500);
};
const scan = async (page, where) => {
  const found = await page.evaluate(
    (tags) => window.axe.run({ exclude: [["iframe"]] }, { runOnly: tags, iframes: false }),
    TAGS,
  );
  scans += 1;
  await more(page, where);
  for (const v of found.violations)
    problems.push(`${where}: [${v.impact}] ${v.id}: ${v.help}\n${v.nodes.slice(0, 3).map((n) => `      ${n.target.join(" ")}  ${n.any[0]?.message ?? ""}`).join("\n")}`);
};

const videos = await (await fetch(`${BASE_URL}/api/v1/videos`)).json();
const ready = videos.find((v) => v.status === "ready");

// axe does not check the contrast of input borders (WCAG 1.4.11) or sideways scrolling (1.4.10).
const more = async (page, where) => {
  const found = await page.evaluate(() => {
    const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    const light = (color) => {
      canvas.fillStyle = color;
      canvas.fillRect(0, 0, 1, 1);
      const [r, g, b] = [...canvas.getImageData(0, 0, 1, 1).data].map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4));
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const out = [];
    for (const e of document.querySelectorAll("textarea, select, input:not([type=radio], [type=checkbox], .sr-only)")) {
      const s = getComputedStyle(e);
      const [a, b] = [light(s.borderTopColor), light(s.backgroundColor)].sort((x, y) => y - x);
      const ratio = (a + 0.05) / (b + 0.05);
      if (ratio < 3) out.push(`border contrast is ${ratio.toFixed(2)}, below 3, on ${e.tagName}`);
    }
    const extra = document.documentElement.scrollWidth - innerWidth;
    if (extra > 0) out.push(`the page is ${extra}px too wide`);
    return [...new Set(out)];
  });
  problems.push(...found.map((f) => `${where}: ${f}`));
};

const audit = async (colorScheme, width) => {
  const context = await browser.newContext({ colorScheme, viewport: { width, height: 860 }, reducedMotion: "reduce" });
  await context.addInitScript({ path: axePath });
  const page = await context.newPage();
  const label = (name) => `${name} (${colorScheme}, ${width}px)`;
  for (const path of PAGES) {
    await page.goto(BASE_URL + path, { waitUntil: "domcontentloaded" });
    await settle(page);
    await page.evaluate(() => document.querySelectorAll("details").forEach((d) => (d.open = true)));
    await scan(page, label(path));
  }
  if (ready) {
    await page.goto(`${BASE_URL}/videos/${ready.id}`, { waitUntil: "domcontentloaded" });
    await settle(page);
    for (const tab of await page.getByRole("tab").all()) {
      await tab.click();
      await page.waitForTimeout(400);
      await page.evaluate(() => document.querySelectorAll("details").forEach((d) => (d.open = true)));
      await scan(page, label(`workspace, ${await tab.innerText()}`));
    }
  }
  await context.close();
};

// Tabs through each page: every stop needs a name and a visible focus mark, and focus must not get stuck.
const keyboard = async () => {
  const context = await browser.newContext({ viewport: { width: 1280, height: 860 } });
  const page = await context.newPage();
  for (const path of [...PAGES, ...(ready ? [`/videos/${ready.id}`] : [])]) {
    await page.goto(BASE_URL + path, { waitUntil: "domcontentloaded" });
    await settle(page);
    let first = "";
    for (let i = 0, same = 0, last = ""; i < 60; i += 1) {
      await page.keyboard.press("Tab");
      const stop = await page.evaluate(() => {
        const e = document.activeElement;
        if (!e || e === document.body) return null;
        window.__ids ??= new Map();
        if (!window.__ids.has(e)) window.__ids.set(e, String(window.__ids.size));
        const s = getComputedStyle(e);
        const around = [e, e.parentElement, e.nextElementSibling].filter(Boolean).map((x) => getComputedStyle(x));
        const marked = around.some((c) => (c.outlineStyle !== "none" && parseFloat(c.outlineWidth) > 0) || c.boxShadow !== "none");
        const r = e.getBoundingClientRect();
        return { id: window.__ids.get(e), tag: e.tagName, text: (e.innerText || e.getAttribute("aria-label") || e.id || "").slice(0, 40),
          marked, seen: r.bottom > 0 && r.top < innerHeight && s.visibility !== "hidden" };
      });
      if (!stop) break;
      if (i === 0) first = stop.text;
      if (stop.tag !== "IFRAME" && !stop.marked) problems.push(`${path}: no visible focus on ${stop.tag} "${stop.text}"`);
      if (!stop.seen) problems.push(`${path}: focus is off screen on ${stop.tag} "${stop.text}"`);
      same = stop.id === last && stop.tag !== "IFRAME" ? same + 1 : 0;
      if (same > 2) { problems.push(`${path}: focus is stuck on ${stop.tag} "${stop.text}"`); break; }
      last = stop.id;
    }
    if (!/skip/i.test(first)) problems.push(`${path}: the first stop is "${first}", not a skip link`);
  }
  // Moving between pages must change the title and bring focus to the new page.
  await page.goto(BASE_URL, { waitUntil: "domcontentloaded" });
  const titles = new Set([await page.title()]);
  const links = page.getByRole("navigation").getByRole("listitem").getByRole("link");
  for (let i = 1; i < (await links.count()); i += 1) {
    await links.nth(i).focus();
    await page.keyboard.press("Enter");
    await page.waitForTimeout(200);
    const title = await page.title();
    if (titles.has(title)) problems.push(`${page.url()}: the title "${title}" is not unique`);
    titles.add(title);
    if (!(await page.evaluate(() => document.activeElement?.id === "main"))) problems.push(`${page.url()}: focus did not move to the page`);
  }
  if (ready) {
    await page.goto(`${BASE_URL}/videos/${ready.id}`, { waitUntil: "domcontentloaded" });
    await settle(page);
    const tabs = page.getByRole("tab");
    await tabs.first().focus();
    await page.keyboard.press("ArrowRight");
    if ((await tabs.nth(1).getAttribute("aria-selected")) !== "true") problems.push("workspace: arrow keys do not move between tabs");
  }
  await context.close();
};

await Promise.all([audit("light", 1280), audit("dark", 1280), audit("light", 375), audit("light", 320), keyboard()]);
await browser.close();
console.log(`${scans} scans of ${PAGES.length} pages${ready ? " and the video workspace" : " (no video in the library: workspace not audited)"}.`);
if (problems.length) {
  console.error(`${problems.length} problems:\n  ${[...new Set(problems)].join("\n  ")}`);
  process.exitCode = 1;
} else console.log("No problems found.");
