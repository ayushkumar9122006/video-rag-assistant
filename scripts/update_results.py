#!/usr/bin/env python3
"""Write the result tables in EXPERIMENTS.md from the files in experiments/."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = {
    "span_recall": "Moments found",
    "mrr": "MRR",
    "ndcg": "NDCG",
    "precision": "Precision",
    "recall": "Recall",
    "context_tokens": "Context tokens",
    "latency_ms": "Mean ms",
    "latency_p95_ms": "p95 ms",
    "faithfulness": "Faithful",
    "correctness": "Agrees with expected",
    "answer_relevance": "Relevance",
    "evidence_support": "Quotes real",
    "timestamp_accuracy": "Timestamps",
    "answered_answerable": "Answered",
    "declined_unanswerable": "Declined",
    "total_latency_ms": "Mean ms",
    "input_tokens": "Tokens in",
    "output_tokens": "Tokens out",
    "cost_usd": "USD",
}


def show(metric: str, value: float) -> str:
    if metric == "cost_usd":
        return f"{value:.4f}"
    if metric.startswith("latency"):
        return f"{value:.1f}" if value < 10 else f"{value:.0f}"
    if re.search("latency|tokens", metric):
        return f"{value:.0f}"
    return f"{value:.3f}"


def section(path: Path) -> str:
    record = json.loads(path.read_text())
    metrics = {m.split("@")[0]: m for v in record["variants"] for m in v["metrics"]}
    columns = [c for c in COLUMNS if c in metrics]
    main = record["primary_metric"]
    lines = [
        f"### {record['id']}: {record['title']}",
        "",
        f"{record['question']} {record['dataset']['questions']} questions, "
        f"commit `{record['git_commit'][:7]}`.",
        "",
        "| Variant | " + " | ".join(COLUMNS[c] for c in columns) + " |",
        "|---" * (len(columns) + 1) + "|",
    ]
    for v in record["variants"]:
        cells = [
            show(c, v["metrics"][metrics[c]]["mean"]) if metrics[c] in v["metrics"] else "–"
            for c in columns
        ]
        lines.append(f"| {v['name']} | " + " | ".join(cells) + " |")
    lines.append("")
    for c in record["comparisons"]:
        if c["metric"] == "context_tokens" or (c["metric"] == "mrr" and main != "mrr"):
            continue
        name = COLUMNS[c["metric"].split("@")[0]].lower()
        verdict = "" if c["conclusive"] else " (inconclusive)"
        lines.append(
            f"- {c['variant']} − {c['baseline']}, {name}: **{c['difference']:+.3f}**, "
            f"95% interval {c['low']:+.3f} to {c['high']:+.3f}{verdict}"
        )
    return "\n".join(lines)


def main() -> None:
    files = sorted((ROOT / "experiments").glob("E*.json"))
    body = "\n\n".join(section(p) for p in files)
    path = ROOT / "EXPERIMENTS.md"
    text = path.read_text()
    start, end = "<!-- results:start -->", "<!-- results:end -->"
    before, rest = text.split(start)
    path.write_text(f"{before}{start}\n{body}\n{end}{rest.split(end)[1]}")


if __name__ == "__main__":
    main()
