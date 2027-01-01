import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Fragment, type ReactNode, useState } from "react";
import { api, type Material, type MaterialDetail, type MaterialKind, type Schema, type SourceRef } from "../services/api";
import { announce, useAnnounceDone } from "../services/announce";
import { Quiz } from "./Quiz";
import { Timestamp } from "./Timestamp";
import { Badge, Button, Empty, ErrorNote, Loading, Select } from "./ui";

const STYLES = [
  ["short", "Short"],
  ["detailed", "Detailed"],
  ["sections", "Section by section"],
] as const;
const DIFFICULTIES = [
  ["easy", "Easy"],
  ["medium", "Medium"],
  ["hard", "Hard"],
] as const;
const COUNTS = [
  ["3", "3"],
  ["5", "5"],
  ["10", "10"],
  ["15", "15"],
] as const;

const NOUN: Record<MaterialKind, string> = {
  summary: "summary",
  notes: "study notes",
  comparison: "comparison",
  quiz: "quiz",
};

export function describe(m: Material): string {
  if (m.kind === "summary") return `${STYLES.find(([k]) => k === m.options.style)?.[1]} summary`;
  if (m.kind === "quiz") {
    return `${DIFFICULTIES.find(([k]) => k === m.options.difficulty)?.[1]} quiz, ${m.options.count} questions`;
  }
  return m.kind === "notes" ? "Study notes" : "Comparison";
}

/** Generate material of one kind for these videos. */
export function Generator({
  kind,
  videoIds,
  onCreated,
}: {
  kind: MaterialKind;
  videoIds: number[];
  onCreated: (id: number) => void;
}) {
  const client = useQueryClient();
  const [style, setStyle] = useState<(typeof STYLES)[number][0]>("short");
  const [difficulty, setDifficulty] = useState<(typeof DIFFICULTIES)[number][0]>("medium");
  const [count, setCount] = useState<(typeof COUNTS)[number][0]>("5");
  const create = useMutation({
    mutationFn: () =>
      api.createMaterial({
        kind,
        video_ids: videoIds,
        ...(kind === "summary" && { style }),
        ...(kind === "quiz" && { difficulty, question_count: Number(count) }),
      }),
    onSuccess: (m) => {
      client.invalidateQueries({ queryKey: ["materials"] });
      onCreated(m.id);
    },
  });
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        {kind === "summary" && <Select label="Length" value={style} onChange={setStyle} options={STYLES} />}
        {kind === "quiz" && (
          <>
            <Select label="Difficulty" value={difficulty} onChange={setDifficulty} options={DIFFICULTIES} />
            <Select label="Questions" value={count} onChange={setCount} options={COUNTS} />
          </>
        )}
        <Button busy={create.isPending} disabled={!videoIds.length} onClick={() => create.mutate()}>
          Create {NOUN[kind]}
        </Button>
      </div>
      <ErrorNote error={create.error} />
    </div>
  );
}

/** Generator plus everything already made, for one kind and set of videos. */
export function StudyPanel({ kind, videoId }: { kind: MaterialKind; videoId: number }) {
  const [chosen, setChosen] = useState<number>();
  const list = useQuery({
    queryKey: ["materials", kind, videoId],
    queryFn: () => api.materials({ kind, video_id: videoId }),
  });
  const own = list.data?.filter((m) => m.videos.length === 1) ?? [];
  const current = chosen ?? own[0]?.id;
  return (
    <div className="space-y-5">
      <Generator kind={kind} videoIds={[videoId]} onCreated={setChosen} />
      <ErrorNote error={list.error} onRetry={() => list.refetch()} />
      {own.length > 1 && (
        <Select
          label="Show"
          value={String(current)}
          onChange={(v) => setChosen(Number(v))}
          options={own.map((m) => [String(m.id), `${describe(m)} · ${when(m.created_at)}`] as const)}
        />
      )}
      {current !== undefined && <MaterialView id={current} onDeleted={() => setChosen(undefined)} />}
    </div>
  );
}

export const when = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

export function MaterialView({ id, onDeleted }: { id: number; onDeleted: () => void }) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["material", id],
    queryFn: () => api.material(id),
    refetchInterval: (q) => (q.state.data?.status === "pending" ? 1000 : false),
  });
  const refresh = () => {
    client.invalidateQueries({ queryKey: ["materials"] });
    client.invalidateQueries({ queryKey: ["material", id] });
  };
  const retry = useMutation({ mutationFn: () => api.retryMaterial(id), onSuccess: refresh });
  const remove = useMutation({
    mutationFn: () => api.deleteMaterial(id),
    onSuccess: () => {
      onDeleted();
      announce("Deleted");
      client.invalidateQueries({ queryKey: ["materials"] });
    },
  });
  useAnnounceDone(
    query.data?.status === "pending",
    query.data?.status === "ready" ? `Your ${NOUN[query.data.kind]} ${query.data.kind === "notes" ? "are" : "is"} ready` : "",
  );
  if (query.isPending) return <Loading />;
  if (query.isError) return <ErrorNote error={query.error} onRetry={() => query.refetch()} />;
  const m = query.data;
  if (m.status === "pending") return <Loading label={`Reading the transcript and writing the ${NOUN[m.kind]}…`} />;
  return (
    <div className="space-y-5">
      {m.status === "failed" || !m.content ? (
        <ErrorNote error={m.error_message ?? "This could not be created."} onRetry={() => retry.mutate()} />
      ) : (
        <Content material={m} />
      )}
      <Button
        variant="danger"
        className="min-h-8 px-3 py-1"
        busy={remove.isPending}
        onClick={() => {
          if (confirm(`Delete this ${NOUN[m.kind]}?`)) remove.mutate();
        }}
      >
        Delete {NOUN[m.kind]}
      </Button>
      <ErrorNote error={retry.error ?? remove.error} />
    </div>
  );
}

function Content({ material }: { material: MaterialDetail }) {
  const content = material.content!;
  const sources = (refs: SourceRef[]) => <Sources refs={refs} material={material} />;
  const point = (p: Schema["Point"]) => (
    <>
      {p.text} {sources(p.sources)}
    </>
  );
  switch (content.kind) {
    case "quiz":
      return <Quiz material={material} questions={content.questions} />;
    case "summary":
      return (
        <div className="space-y-5">
          <p className="leading-relaxed">{point(content.overview)}</p>
          <Sections items={content.sections} point={point} />
        </div>
      );
    case "comparison":
      return (
        <div className="space-y-6">
          <p className="leading-relaxed">{point(content.overview)}</p>
          {content.aspects.map((a) => (
            <section key={a.aspect}>
              <h3 className="mb-2 font-semibold">{a.aspect}</h3>
              <dl className="divide-y divide-line border-y border-line">
                {a.views.map((v, i) => (
                  <div key={i} className="gap-4 py-3 md:flex">
                    <dt className="text-sm font-medium md:w-48 md:shrink-0">
                      {material.videos.find((x) => x.id === v.video_id)?.title ?? "Removed video"}
                    </dt>
                    <dd className="leading-relaxed">{point(v)}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ))}
        </div>
      );
    case "notes":
      return (
        <div className="space-y-6">
          <Sections items={content.topics} point={point} />
          <Group title="Definitions" items={content.definitions}>
            {(d) => (
              <>
                <strong>{d.term}:</strong> {point(d)}
              </>
            )}
          </Group>
          <Group title="Formulas" items={content.formulas}>
            {(f) => (
              <>
                <strong>{f.name}</strong>
                <code className="my-1 block w-fit max-w-full break-words rounded bg-sunk px-2 py-1 font-mono text-sm">
                  {f.expression}
                </code>
                {point(f)}
              </>
            )}
          </Group>
          <Group title="Worked examples" items={content.examples}>
            {(e) => (
              <>
                <strong>{e.title}.</strong> <span className="whitespace-pre-line">{point(e)}</span>
              </>
            )}
          </Group>
          <Group title="Applications" items={content.applications}>
            {point}
          </Group>
        </div>
      );
  }
}

function Sections({
  items,
  point,
}: {
  items: Schema["Section"][];
  point: (p: Schema["Point"]) => ReactNode;
}) {
  return items.map((s, i) => (
    <section key={i}>
      <h3 className="mb-2 font-semibold">{s.heading}</h3>
      <ul className="list-disc space-y-2 pl-5 leading-relaxed">
        {s.points.map((p, j) => (
          <li key={j}>{point(p)}</li>
        ))}
      </ul>
    </section>
  ));
}

function Group<T>({ title, items, children }: { title: string; items: T[]; children: (item: T) => ReactNode }) {
  if (!items.length) return null;
  return (
    <section>
      <h3 className="mb-2 font-semibold">{title}</h3>
      <ul className="space-y-3 leading-relaxed">
        {items.map((item, i) => (
          <li key={i}>{children(item)}</li>
        ))}
      </ul>
    </section>
  );
}

export function Sources({ refs, material }: { refs: SourceRef[]; material: MaterialDetail }) {
  return refs.map((r, i) => {
    const video = material.videos.find((v) => v.id === r.video_id);
    return (
      <Fragment key={i}>
        {video ? (
          <Timestamp
            showTitle={material.videos.length > 1}
            moment={{ videoId: video.id, youtubeId: video.youtube_id, title: video.title, start: r.start_s }}
          />
        ) : (
          <Badge>Removed video</Badge>
        )}{" "}
      </Fragment>
    );
  });
}

/** Everything of one kind across the library. */
export function MaterialList({
  items,
  selected,
  onSelect,
  empty,
}: {
  items: Material[];
  selected?: number;
  onSelect: (id: number) => void;
  empty: string;
}) {
  if (!items.length) return <Empty title={empty} />;
  return (
    <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line bg-card">
      {items.map((m) => (
        <li key={m.id}>
          <button
            type="button"
            aria-pressed={m.id === selected}
            onClick={() => onSelect(m.id)}
            className={`block w-full px-4 py-3 text-left hover:bg-sunk ${m.id === selected ? "bg-sunk" : ""}`}
          >
            <span className="line-clamp-2 font-medium">{m.title}</span>
            <span className="mt-1 flex flex-wrap items-center gap-2 text-sm text-muted">
              {describe(m)} · {when(m.created_at)}
              {m.status === "failed" && <Badge tone="bad">Failed</Badge>}
              {m.status === "pending" && <Badge tone="busy">Working</Badge>}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
