import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type Citation, type Message, type Passage } from "../services/api";
import { announce } from "../services/announce";
import { Timestamp } from "./Timestamp";
import { Badge, Button, ErrorNote } from "./ui";

/** Turns [^2] into a link the renderer below replaces, before Markdown reads it as a footnote. */
const linkMarkers = (text: string) => text.replace(/\[\^(\d+)\]/g, "[$1](#cite-$1)");

const moment = (c: Citation | Passage) => ({
  videoId: c.video_id,
  youtubeId: c.youtube_id,
  title: c.title,
  start: c.start_s,
});

export function CitedText({ text, citations, showTitle }: { text: string; citations: Citation[]; showTitle: boolean }) {
  return (
    <div className="prose-md">
      <Markdown
        remarkPlugins={[remarkGfm]}
        components={{
          a({ href, children }) {
            const ordinal = Number(href?.match(/^#cite-(\d+)$/)?.[1]);
            const citation = citations.find((c) => c.ordinal === ordinal);
            if (citation) return <Timestamp moment={moment(citation)} showTitle={showTitle} />;
            // The model has no business linking anywhere.
            return <>{children}</>;
          },
          img: () => null,
        }}
      >
        {linkMarkers(text)}
      </Markdown>
    </div>
  );
}

const SCORES: Record<string, string> = { vector: "Meaning", bm25: "Keywords", rrf: "Fused", rerank: "Reranked" };

export function PassageList({ passages }: { passages: Passage[] }) {
  return (
    <ol className="space-y-3">
      {passages.map((p) => (
        <li key={p.chunk_id} className="border-l-2 border-line pl-3 text-sm">
          <Timestamp moment={moment(p)} showTitle />
          <p className="mt-1 line-clamp-4">{p.text}</p>
          <p className="mt-1 flex flex-wrap gap-x-4 text-xs text-muted">
            {Object.entries(p.scores).map(([stage, s]) => (
              <span key={stage}>
                {SCORES[stage] ?? stage} #{s.rank} ({s.score.toFixed(3)})
              </span>
            ))}
          </p>
        </li>
      ))}
    </ol>
  );
}

export function AnswerView({ message, showTitle }: { message: Message; showTitle: boolean }) {
  const { citations, trace } = message;
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: () =>
      api.createNote({
        title: (message.search_query || "Saved answer").slice(0, 200),
        body: message.content.replace(/ ?\[\^\d+\]/g, ""),
        video_id: citations[0]?.video_id ?? null,
        start_s: citations[0]?.start_s ?? null,
      }),
    onSuccess: () => {
      announce("Saved to notes");
      client.invalidateQueries({ queryKey: ["notes"] });
    },
  });
  const seconds = trace && ((trace.timings_ms.total ?? 0) + (trace.timings_ms.llm ?? 0)) / 1000;
  return (
    <div className="space-y-3">
      {message.outcome === "insufficient_evidence" ? (
        <div className="space-y-2">
          <Badge>Not enough evidence</Badge>
          <p>{message.content}</p>
          {!!trace?.passages.length && (
            <p className="text-sm text-muted">The closest passages are listed below. They may not be relevant.</p>
          )}
        </div>
      ) : (
        <CitedText text={message.content} citations={citations} showTitle={showTitle} />
      )}
      {message.not_covered && (
        <p className="rounded-lg bg-sunk px-3 py-2 text-sm">
          <span className="font-medium">Not covered:</span> {message.not_covered}
        </p>
      )}
      {citations.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted">
            {citations.length} {citations.length === 1 ? "quote" : "quotes"} from the {showTitle ? "videos" : "video"}
          </summary>
          <ul className="mt-2 space-y-2">
            {citations.map((c) => (
              <li key={c.ordinal}>
                <Timestamp moment={moment(c)} showTitle={showTitle} /> “{c.quote}”
              </li>
            ))}
          </ul>
        </details>
      )}
      {trace && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted">How this was found</summary>
          <div className="mt-2 space-y-3">
            <p className="text-muted">
              Searched for “{message.search_query}” · {STRATEGIES[trace.strategy]} · {seconds?.toFixed(1)} s ·{" "}
              {trace.input_tokens + trace.output_tokens} tokens
            </p>
            <PassageList passages={trace.passages} />
          </div>
        </details>
      )}
      {message.outcome === "answered" && (
        <Button
          variant="secondary"
          className="min-h-8 px-3 py-1"
          busy={save.isPending}
          disabled={save.isSuccess}
          onClick={() => save.mutate()}
        >
          {save.isSuccess ? "Saved to notes" : "Save to notes"}
        </Button>
      )}
      <ErrorNote error={save.error} />
    </div>
  );
}

export const STRATEGIES: Record<string, string> = {
  vector: "Meaning only",
  bm25: "Keywords only",
  hybrid: "Meaning + keywords",
  hybrid_reranked: "Meaning + keywords, reranked",
};
