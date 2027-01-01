import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { DotPlot } from "../components/DotPlot";
import { Badge, Card, Empty, ErrorNote, Loading, PageHeader, ScrollArea, Select } from "../components/ui";
import { api, type Experiment } from "../services/api";

const NAMES: Record<string, string> = {
  span_recall: "Labelled moments found",
  precision: "Precision",
  recall: "Recall",
  ndcg: "NDCG",
  mrr: "MRR",
  hit: "Hit rate",
  context_tokens: "Context tokens",
  latency_p95_ms: "Retrieval time, 95th percentile (ms)",
  total_latency_p95_ms: "Total time, 95th percentile (ms)",
  latency_ms: "Retrieval time (ms)",
  total_latency_ms: "Total time (ms)",
  faithfulness: "Faithfulness",
  correctness: "Agreement with the expected answer",
  answer_relevance: "Answer relevance",
  evidence_support: "Evidence support",
  timestamp_accuracy: "Timestamp accuracy",
  declined_unanswerable: "Unanswerable questions declined",
  answered_answerable: "Answerable questions answered",
  input_tokens: "Input tokens",
  output_tokens: "Output tokens",
  cost_usd: "Estimated cost (USD)",
};

export function metricName(key: string): string {
  const [base = key, k] = key.split("@");
  return (NAMES[base] ?? base) + (k ? ` @ ${k}` : "");
}

export function formatMetric(key: string, value: number): string {
  if (key.startsWith("cost")) return `$${value.toFixed(5)}`;
  if (/latency|tokens/.test(key)) return value >= 100 ? Math.round(value).toLocaleString() : value.toFixed(1);
  return value.toFixed(2);
}

export function Evaluation() {
  const query = useQuery({ queryKey: ["experiments"], queryFn: api.experiments });
  return (
    <>
      <PageHeader title="Evaluation" intro="Measured results of experiments on a fixed set of questions." />
      {query.isPending && <Loading />}
      <ErrorNote error={query.error} onRetry={() => query.refetch()} />
      {query.data?.length === 0 && (
        <Empty title="No experiments recorded">Run one with the commands in EXPERIMENTS.md.</Empty>
      )}
      <div className="space-y-6">{query.data?.map((e) => <ExperimentCard key={e.id} experiment={e} />)}</div>
    </>
  );
}

function Value({ metric, estimate: e }: { metric: string; estimate?: Experiment["variants"][number]["metrics"][string] }) {
  if (!e) return "–";
  return (
    <>
      {formatMetric(metric, e.mean)}
      {e.low != null && e.high != null && (
        <span className="block text-xs text-muted">
          {formatMetric(metric, e.low)} to {formatMetric(metric, e.high)}
        </span>
      )}
    </>
  );
}

function ExperimentCard({ experiment: e }: { experiment: Experiment }) {
  const [metric, setMetric] = useState(e.primary_metric);
  const metrics = [...new Set(e.variants.flatMap((v) => Object.keys(v.metrics)))];
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2>{e.title}</h2>
          <p className="text-muted">{e.question}</p>
        </div>
        <Badge>{e.dataset.review_status}</Badge>
      </div>
      <Select
        className="my-4"
        label="Metric"
        value={metric}
        onChange={setMetric}
        options={metrics.map((m) => [m, metricName(m)] as const)}
      />
      <DotPlot variants={e.variants} metric={metric} label={metricName(metric)} format={(n) => formatMetric(metric, n)} />
      <details className="mt-4 text-sm">
        <summary className="cursor-pointer text-muted">All values</summary>
        <ScrollArea label={`All values: ${e.title}`} className="mt-2">
          <table className="w-full border-collapse whitespace-nowrap text-right tabular-nums">
            <thead>
              <tr className="border-b border-line text-muted">
                <th scope="col" className="py-2 pr-4 text-left font-medium">Variant</th>
                {metrics.map((m) => (
                  <th key={m} scope="col" className="px-3 py-2 font-medium">
                    {metricName(m)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {e.variants.map((v) => (
                <tr key={v.name} className="border-b border-line">
                  <th scope="row" className="py-2 pr-4 text-left font-medium">{v.name}</th>
                  {metrics.map((m) => (
                    <td key={m} className="px-3 py-2">
                      <Value metric={m} estimate={v.metrics[m]} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollArea>
      </details>
      {!!e.notes?.length && (
        <ul className="mt-4 list-disc space-y-1 pl-5 text-sm">
          {e.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
      <p className="mt-4 text-sm text-muted">
        {e.dataset.questions} questions on {e.dataset.videos} videos ({e.dataset.split} split of {e.dataset.name}{" "}
        {e.dataset.version}) · {new Date(e.created_at).toLocaleDateString()} · commit {e.git_commit.slice(0, 7)} ·{" "}
        {Object.values(e.models).join(", ")}
      </p>
    </Card>
  );
}
