import { useQuery } from "@tanstack/react-query";
import { api } from "../services/api";
import { Badge, Card, ErrorNote, Loading } from "./ui";

export function SystemStatus() {
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 15_000 });
  return (
    <Card>
      <h2>System</h2>
      {health.isPending && <Loading label="Checking…" />}
      {health.isError && (
        <div className="mt-3">
          <ErrorNote error={health.error} onRetry={() => health.refetch()} />
        </div>
      )}
      {health.data && (
        <ul className="mt-3 divide-y divide-line text-sm">
          <Row name="Database" ok={health.data.database} off="Unavailable" />
          <Row name="Index storage" ok={health.data.index_storage} off="Not writable" />
          <Row name="Video processing" ok={health.data.worker} off="Worker not running" />
          <Row name="Language model" ok={health.data.llm_configured} on="Key set" off="No API key" />
        </ul>
      )}
    </Card>
  );
}

function Row({ name, ok, on = "Ready", off }: { name: string; ok: boolean; on?: string; off: string }) {
  return (
    <li className="flex items-center justify-between gap-3 py-2.5">
      {name}
      <Badge tone={ok ? "good" : "bad"}>{ok ? on : off}</Badge>
    </li>
  );
}
