import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { STRATEGIES } from "../components/Answer";
import { SystemStatus } from "../components/SystemStatus";
import { Button, Card, ErrorNote, Field, inputClass, Loading, PageHeader } from "../components/ui";
import { useInvalidateVideos, useVideos } from "../components/videoStatus";
import { announce } from "../services/announce";
import { api, type Settings } from "../services/api";

export function SettingsPage() {
  const query = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  return (
    <>
      <PageHeader title="Settings" />
      {query.isPending && <Loading />}
      <ErrorNote error={query.error} onRetry={() => query.refetch()} />
      {query.data && (
        <div className="grid items-start gap-6 lg:grid-cols-2">
          <Form initial={query.data} />
          <div className="space-y-6">
            <SystemStatus />
            <Card>
              <h2 className="mb-3">Models</h2>
              <dl className="space-y-3 text-sm">
                <Item name="Language model" value={query.data.llm_model} />
                <Item name="Embeddings" value={query.data.embedding_model} />
                <Item name="Reranker" value={query.data.reranker_model} />
                <Item
                  name="Automatic transcripts"
                  value={query.data.transcript_autofetch_enabled ? "On" : "Off. Upload captions instead."}
                />
              </dl>
              <p className="mt-4 text-sm text-muted">
                Models and the API key are set in the server’s <code>.env</code> file. The key is never shown here.
              </p>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}

const Item = ({ name, value }: { name: string; value: string }) => (
  <div>
    <dt className="text-muted">{name}</dt>
    <dd className="break-words">{value}</dd>
  </div>
);

function Form({ initial }: { initial: Settings }) {
  const client = useQueryClient();
  const [retrieval, setRetrieval] = useState(initial.retrieval);
  const [chunking, setChunking] = useState(initial.chunking);
  const save = useMutation({
    mutationFn: () => api.updateSettings({ retrieval, chunking }),
    onSuccess: (data) => {
      client.setQueryData(["settings"], data);
      announce("Settings saved");
    },
  });
  const number = (value: number, set: (n: number) => void, min: number, max: number) => (
    <input
      type="number"
      required
      min={min}
      max={max}
      className={inputClass}
      value={Number.isNaN(value) ? "" : value}
      onChange={(e) => {
        save.reset();
        set(e.target.valueAsNumber);
      }}
    />
  );
  const chunkingSaved = JSON.stringify(chunking) === JSON.stringify(initial.chunking);
  return (
    <Card>
      <form
        className="space-y-5"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <h2>Search</h2>
        <Field label="Method" hint="Reranking is much slower, and was not more accurate in this project’s tests.">
          <select
            className={inputClass}
            value={retrieval.strategy}
            onChange={(e) => {
              save.reset();
              setRetrieval({ ...retrieval, strategy: e.target.value as typeof retrieval.strategy });
            }}
          >
            {Object.entries(STRATEGIES).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Passages used per answer">
            {number(retrieval.top_k, (n) => setRetrieval({ ...retrieval, top_k: n }), 1, 30)}
          </Field>
          <Field label="Candidates per search">
            {number(retrieval.candidate_k, (n) => setRetrieval({ ...retrieval, candidate_k: n }), 1, 200)}
          </Field>
          <Field label="Candidates to rerank">
            {number(retrieval.rerank_k, (n) => setRetrieval({ ...retrieval, rerank_k: n }), 1, 100)}
          </Field>
          <Field label="Fusion constant (k₀)">
            {number(retrieval.rrf_k0, (n) => setRetrieval({ ...retrieval, rrf_k0: n }), 1, 1000)}
          </Field>
          <Field label="Context limit (tokens)">
            {number(retrieval.context_tokens, (n) => setRetrieval({ ...retrieval, context_tokens: n }), 200, 16000)}
          </Field>
        </div>
        <h2>Splitting transcripts</h2>
        <Field label="Method">
          <select
            className={inputClass}
            value={chunking.strategy}
            onChange={(e) => {
              save.reset();
              setChunking({ ...chunking, strategy: e.target.value as typeof chunking.strategy });
            }}
          >
            <option value="fixed">Fixed size</option>
            <option value="sentence">Whole sentences</option>
            <option value="semantic">Where the topic changes</option>
          </select>
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Passage size (tokens)">
            {number(chunking.size, (n) => setChunking({ ...chunking, size: n }), 20, 2000)}
          </Field>
          <Field label="Overlap (tokens)">
            {number(chunking.overlap, (n) => setChunking({ ...chunking, overlap: n }), 0, 1000)}
          </Field>
        </div>
        <ErrorNote error={save.error} />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" busy={save.isPending}>
            Save settings
          </Button>
          {save.isSuccess && (
            <span className="text-sm text-good">
              Saved
            </span>
          )}
        </div>
      </form>
      <Reprocess unsaved={!chunkingSaved && !save.isSuccess} />
    </Card>
  );
}

function Reprocess({ unsaved }: { unsaved: boolean }) {
  const refresh = useInvalidateVideos();
  const ready = useVideos().data?.filter((v) => v.status === "ready") ?? [];
  const run = useMutation({
    mutationFn: async () => {
      for (const v of ready) await api.reindex(v.id);
    },
    onSettled: refresh,
  });
  if (!ready.length) return null;
  return (
    <div className="mt-6 space-y-3 border-t border-line pt-5 text-sm">
      <p className="text-muted">New splitting settings apply when a video is processed again.</p>
      <Button variant="secondary" busy={run.isPending} disabled={unsaved} onClick={() => run.mutate()}>
        Process all videos again
      </Button>
      {unsaved && <p className="text-muted">Save your changes first.</p>}
      <ErrorNote error={run.error} />
    </div>
  );
}
