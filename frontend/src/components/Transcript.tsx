import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Video } from "../services/api";
import { announce, useAnnounceCount } from "../services/announce";
import { isImage } from "../services/media";
import { formatTime } from "../services/time";
import { usePlayer } from "./player";
import { Timestamp } from "./Timestamp";
import { Button, ErrorNote, inputClass, Loading } from "./ui";

interface Line {
  start_s: number;
  text: string;
}

/** The whole transcript as text, whatever is filtered on screen. */
export function asText(lines: Line[], timed: boolean): string {
  return lines.map((l) => (timed ? `[${formatTime(l.start_s)}] ${l.text}` : l.text)).join("\n");
}

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `${name.replace(/[\\/:*?"<>|]+/g, " ").trim()} transcript.txt`;
  link.click();
  URL.revokeObjectURL(url);
}

export function Transcript({ video }: { video: Video }) {
  const query = useQuery({ queryKey: ["transcript", video.id], queryFn: () => api.transcript(video.id) });
  const [filter, setFilter] = useState("");
  const player = usePlayer();
  const [active, setActive] = useState(-1);
  const list = useRef<HTMLOListElement>(null);
  const segments = query.data?.segments;

  useEffect(() => {
    if (!player || !segments) return;
    const timer = setInterval(() => {
      const now = player.youtubeId === video.youtube_id ? player.currentTime() : null;
      if (now === null || now === 0) return;
      setActive(segments.findLastIndex((s) => s.start_s <= now));
    }, 500);
    return () => clearInterval(timer);
  }, [player, segments, video.youtube_id]);

  useEffect(() => {
    const box = list.current;
    const row = box?.querySelector<HTMLElement>('[aria-current="true"]');
    // Scroll the list only, never the page, and leave it alone while it is being used.
    if (box && row && !box.matches(":hover, :focus-within")) box.scrollTop = row.offsetTop - box.clientHeight / 3;
  }, [active]);

  const shown = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    return (segments ?? []).filter((s) => !needle || s.text.toLowerCase().includes(needle));
  }, [segments, filter]);
  useAnnounceCount(filter, shown.length);

  if (query.isPending) return <Loading label="Loading transcript…" />;
  if (query.isError) return <ErrorNote error={query.error} onRetry={() => query.refetch()} />;
  const timed = !isImage(video.youtube_id);
  const full = () => asText(segments!, timed);
  return (
    <div>
      {query.data.source === "ai" && (
        <p className="mb-3 text-sm text-muted">
          Written by AI from the {timed ? "video or sound" : "picture"}. It can contain mistakes
          {timed && ", and the times are approximate. In long videos they can be far off"}.
        </p>
      )}
      <div className="mb-3 flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => download(video.title, full())}>
          Download transcript
        </Button>
        <Button
          variant="secondary"
          onClick={() =>
            navigator.clipboard.writeText(full()).then(
              () => announce("Transcript copied"),
              () => announce("The transcript could not be copied"),
            )
          }
        >
          Copy
        </Button>
      </div>
      <input
        type="search"
        aria-label="Filter transcript"
        placeholder="Filter transcript"
        className={inputClass}
        value={filter}
        onChange={(e) => setFilter(e.target.value)}
      />
      <ol ref={list} className="relative mt-3 max-h-96 overflow-y-auto text-sm">
        {shown.map((s) => (
          <li
            key={s.idx}
            aria-current={s.idx === active || undefined}
            className={`flex gap-3 rounded px-2 py-1.5 ${s.idx === active ? "bg-sunk" : ""}`}
          >
            <span className="w-14 shrink-0">
              <Timestamp
                moment={{ videoId: video.id, youtubeId: video.youtube_id, title: video.title, start: s.start_s }}
              />
            </span>
            <span>{s.text}</span>
          </li>
        ))}
      </ol>
      {shown.length === 0 && <p className="py-4 text-sm text-muted">No lines contain “{filter}”.</p>}
    </div>
  );
}
