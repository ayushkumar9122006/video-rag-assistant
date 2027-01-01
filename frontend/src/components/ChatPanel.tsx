import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { api, type Level, type Message } from "../services/api";
import { announce } from "../services/announce";
import { AnswerView } from "./Answer";
import { Button, ErrorNote, inputClass, Loading, Select } from "./ui";

export const LEVELS = [
  ["beginner", "Beginner"],
  ["intermediate", "Intermediate"],
  ["advanced", "Advanced"],
] as const;

/** A conversation about the given videos. The session is created with the first question. */
export function ChatPanel({
  videoIds,
  sessionId,
  onSession,
  suggestions = [],
}: {
  videoIds: number[];
  sessionId?: number;
  onSession: (id: number) => void;
  suggestions?: string[];
}) {
  const client = useQueryClient();
  const [text, setText] = useState("");
  const [level, setLevel] = useState<Level>("intermediate");
  const [asked, setAsked] = useState<string>();
  const end = useRef<HTMLDivElement>(null);
  const history = useQuery({
    queryKey: ["messages", sessionId],
    queryFn: () => api.messages(sessionId!),
    enabled: sessionId !== undefined,
  });
  const ask = useMutation({
    mutationFn: async (content: string) => {
      const id = sessionId ?? (await api.createSession(videoIds)).id;
      try {
        const exchange = await api.ask(id, { content, level });
        client.setQueryData<Message[]>(["messages", id], (old = []) => [...old, exchange.question, exchange.answer]);
        announce(exchange.answer.outcome === "answered" ? "Answer ready" : "Not enough evidence in the videos");
        return id;
      } catch (error) {
        if (sessionId === undefined) await api.deleteSession(id).catch(() => undefined);
        throw error;
      }
    },
    onMutate: setAsked,
    onSuccess: (id) => {
      setText("");
      client.invalidateQueries({ queryKey: ["sessions"] });
      if (id !== sessionId) onSession(id);
    },
    onSettled: () => setAsked(undefined),
  });

  const messages = history.data ?? [];
  useEffect(() => {
    // Follow a conversation in progress, but do not jump when an old one opens.
    if (asked || ask.isSuccess) end.current?.scrollIntoView?.({ block: "nearest" });
  }, [messages.length, asked, ask.isSuccess]);

  const submit = (content: string) => {
    if (content.trim() && !ask.isPending) ask.mutate(content.trim());
  };
  return (
    <div className="flex flex-col gap-4">
      {sessionId !== undefined && history.isPending && <Loading />}
      <ErrorNote error={history.error} onRetry={() => history.refetch()} />
      {!messages.length && !asked && !(sessionId && history.isPending) && (
        <div className="text-sm text-muted">
          <p>Answers use only the selected videos, and each one links to the moment it came from.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <Button key={s} variant="secondary" className="min-h-8 px-3 py-1" onClick={() => submit(s)}>
                {s}
              </Button>
            ))}
          </div>
        </div>
      )}
      <ol aria-label="Conversation" className="space-y-5">
        {messages.map((m) => (
          <li key={m.id}>
            {m.role === "user" ? <Question text={m.content} /> : <AnswerView message={m} showTitle={videoIds.length > 1} />}
          </li>
        ))}
        {asked && (
          <li>
            <Question text={asked} />
            <Loading label="Searching the videos and writing an answer…" />
          </li>
        )}
      </ol>
      <div ref={end} />
      <ErrorNote error={ask.error} />
      <form
        className="space-y-2"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          submit(text);
        }}
      >
        <textarea
          aria-label="Your question"
          className={inputClass}
          rows={2}
          maxLength={2000}
          placeholder="Ask about the video"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit(text);
            }
          }}
        />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Select label="Explain for" value={level} onChange={setLevel} options={LEVELS} />
          <Button type="submit" busy={ask.isPending} disabled={!text.trim()}>
            Ask
          </Button>
        </div>
      </form>
    </div>
  );
}

function Question({ text }: { text: string }) {
  return <p className="mb-3 ml-auto w-fit max-w-[85%] whitespace-pre-wrap rounded-xl bg-sunk px-4 py-2">{text}</p>;
}

/** The conversations about one video, newest first, with a way to start another. */
export function VideoChat({ videoId, suggestions }: { videoId: number; suggestions?: string[] }) {
  const sessions = useQuery({ queryKey: ["sessions", videoId], queryFn: () => api.sessions(videoId) });
  const [chosen, setChosen] = useState<number | "new">();
  if (sessions.isPending) return <Loading />;
  const latest = sessions.data?.[0]?.id;
  const current = chosen === "new" ? undefined : (chosen ?? latest);
  return (
    <div className="space-y-4">
      <ErrorNote error={sessions.error} onRetry={() => sessions.refetch()} />
      {!!sessions.data?.length && (
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Conversation"
            className={`${inputClass} w-auto min-w-0 flex-1`}
            value={current ?? "new"}
            onChange={(e) => setChosen(e.target.value === "new" ? "new" : Number(e.target.value))}
          >
            <option value="new">New conversation</option>
            {sessions.data.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
          <Button variant="secondary" disabled={!current} onClick={() => setChosen("new")}>
            New
          </Button>
        </div>
      )}
      <ChatPanel
        key={current ?? "new"}
        videoIds={[videoId]}
        sessionId={current}
        onSession={setChosen}
        suggestions={suggestions}
      />
    </div>
  );
}
