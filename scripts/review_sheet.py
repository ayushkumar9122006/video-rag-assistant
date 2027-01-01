"""Write a page for reviewing the benchmark questions, and apply the verdicts it exports.

python3 scripts/review_sheet.py OUT.html                 # open it in a browser
python3 scripts/review_sheet.py --apply review.json      # record the verdicts

The page works offline, apart from its links to YouTube. It contains no transcript text.
"""

import argparse
import json
from pathlib import Path

BENCHMARK = Path(__file__).resolve().parents[1] / "data/evaluation/benchmark.json"
VERDICTS = {"ok", "wrong", "unsure"}

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Benchmark review</title>
<style>
:root { color-scheme: light dark; --page: light-dark(#f6f5f1, #14181a); --card: light-dark(#fff, #1c2224);
  --ink: light-dark(#1b2426, #e9ecea); --muted: light-dark(#5b676a, #9fabad); --edge: light-dark(#7d888a, #768386);
  --accent: light-dark(#0f5c5c, #6cc5bd); --on: light-dark(#fff, #0d1f1f); }
* { box-sizing: border-box }
body { margin: 0 auto; max-width: 46rem; padding: 1.5rem 1rem 6rem; background: var(--page); color: var(--ink); font: 1rem/1.55 system-ui, sans-serif }
h1 { font-size: 1.5rem; margin: 0 0 .5rem } h2 { font-size: 1.1rem; margin: 0 0 .5rem; text-wrap: balance }
article { background: var(--card); border-radius: .75rem; padding: 1.25rem; margin: 1rem 0 }
.muted { color: var(--muted); font-size: .9rem } p { margin: .4rem 0 } a { color: var(--accent) }
.row { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center }
button, input, select { font: inherit; color: inherit; background: var(--card); border: 1px solid var(--edge); border-radius: .5rem; padding: .45rem .9rem; min-height: 2.5rem }
button { cursor: pointer } button[aria-pressed=true], .main { background: var(--accent); border-color: var(--accent); color: var(--on) }
input { width: 100%; margin-top: .75rem } :focus-visible { outline: 2px solid var(--accent); outline-offset: 2px }
footer { position: fixed; inset: auto 0 0; background: var(--card); border-top: 1px solid var(--edge); padding: .6rem 1rem }
footer .row { max-width: 44rem; margin: auto; justify-content: space-between }
</style></head><body>
<h1>Benchmark review</h1>
<p>For each question, open the link, listen to that part of the lecture, and check the expected answer and the time.
For a question marked as unanswerable, check that the lectures named do not answer it.</p>
<p class="muted">Your answers stay in this browser until you download them. You can stop and continue later.</p>
<label>Show <select id="show"><option value="todo">not reviewed yet</option><option value="all">all</option>
<option value="wrong">wrong or unsure</option></select></label>
<main id="list"></main>
<footer><div class="row"><span id="count" aria-live="polite"></span><button class="main" id="save">Download review</button></div></footer>
<script>
const { videos, questions, version } = __DATA__;
const KEY = "benchmark-review-" + version;
let saved = {};
try { saved = JSON.parse(localStorage.getItem(KEY)) ?? {}; } catch {}
const title = Object.fromEntries(videos.map((v) => [v.youtube_id, v.title]));
const time = (s) => Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const count = () => { document.getElementById("count").textContent =
  questions.filter((q) => saved[q.id]?.verdict).length + " of " + questions.length + " reviewed"; };
const keep = (id, change) => { saved[id] = { ...saved[id], ...change };
  try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch {} count(); };
const link = (id, text, start) => el("a", { href: "https://www.youtube.com/watch?v=" + id + (start == null ? "" : "&t=" + Math.floor(start) + "s"), target: "_blank", rel: "noopener" }, text);
function card(q) {
  const places = q.answerable
    ? q.spans.map((s) => el("p", {}, link(s.video_id, title[s.video_id] + ", " + time(s.start) + " to " + time(s.end), s.start)))
    : q.videos.map((v) => el("p", {}, link(v, title[v])));
  const buttons = [["ok", "Correct"], ["wrong", "Wrong"], ["unsure", "Not sure"]].map(([key, text]) => {
    const b = el("button", { type: "button" }, text);
    b.dataset.key = key;
    b.onclick = () => { keep(q.id, { verdict: key }); mark(); };
    return b;
  });
  const mark = () => buttons.forEach((b) => b.setAttribute("aria-pressed", saved[q.id]?.verdict === b.dataset.key));
  mark();
  const note = el("input", { placeholder: "What should change? (optional)", value: saved[q.id]?.note ?? "", oninput: (e) => keep(q.id, { note: e.target.value }) });
  note.setAttribute("aria-label", "Note on " + q.id);
  return el("article", {}, el("p", { className: "muted" }, q.id + ", " + q.category), el("h2", {}, q.question),
    el("p", {}, q.answerable ? "Expected answer: " + q.expected_answer : "Expected: the lectures do not answer this."),
    ...places, el("div", { className: "row" }, ...buttons), note);
}
const show = document.getElementById("show");
const draw = () => {
  const wanted = questions.filter((q) => { const v = saved[q.id]?.verdict;
    return show.value === "all" || (show.value === "todo" ? !v : v === "wrong" || v === "unsure"); });
  document.getElementById("list").replaceChildren(...(wanted.length ? wanted.map(card) : [el("p", {}, "Nothing to show here.")]));
  count();
};
show.onchange = draw;
document.getElementById("save").onclick = () => {
  const blob = new Blob([JSON.stringify({ version, verdicts: saved }, null, 2)], { type: "application/json" });
  const a = el("a", { href: URL.createObjectURL(blob), download: "review.json" });
  a.click();
};
draw();
</script></body></html>
"""


def write_page(out: Path) -> None:
    data = json.loads(BENCHMARK.read_text())
    keep = {k: data[k] for k in ("version", "videos", "questions")}
    out.write_text(PAGE.replace("__DATA__", json.dumps(keep).replace("<", "\\u003c")))
    print(f"Wrote {len(data['questions'])} questions to {out}")


def apply(path: Path) -> None:
    data = json.loads(BENCHMARK.read_text())
    review = json.loads(path.read_text())
    if review["version"] != data["version"]:
        raise SystemExit(f"The review is for version {review['version']}, not {data['version']}.")
    verdicts = {k: v for k, v in review["verdicts"].items() if v.get("verdict")}
    ids = {q["id"] for q in data["questions"]}
    bad = [k for k, v in verdicts.items() if k not in ids or v["verdict"] not in VERDICTS]
    if bad:
        raise SystemExit(f"Unknown questions or verdicts: {bad}")
    ok = sum(v["verdict"] == "ok" for v in verdicts.values())
    print(f"{len(verdicts)} of {len(ids)} reviewed, {ok} correct.")
    for key, v in sorted(verdicts.items()):
        if v["verdict"] != "ok":
            print(f"  {key}: {v['verdict']}. {v.get('note', '')}")
    if ok == len(ids):
        data["review_status"] = "Reviewed by a person"
        data["about"] = data["about"].replace("no person has reviewed them", "a person has reviewed them")
        BENCHMARK.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
        print("Marked the benchmark as reviewed. Run the experiments again to update the results.")
    else:
        print("Left the benchmark unchanged: every question must be correct first.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", nargs="?", type=Path)
    parser.add_argument("--apply", type=Path)
    args = parser.parse_args()
    if args.apply:
        apply(args.apply)
    elif args.out:
        write_page(args.out)
    else:
        parser.error("give an output file or --apply")
