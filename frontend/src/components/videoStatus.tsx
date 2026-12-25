import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";
import { api, type Video } from "../services/api";
import { Badge, Button, ErrorNote } from "./ui";

export const isWorking = (v?: Video) => v?.status === "queued" || v?.status === "processing";

export function useVideos() {
  return useQuery({
    queryKey: ["videos"],
    queryFn: api.videos,
    refetchInterval: (q) => (q.state.data?.some(isWorking) ? 1500 : false),
  });
}

const LABELS: Record<Video["status"], [string, "good" | "bad" | "busy" | "neutral"]> = {
  needs_transcript: ["Needs transcript", "neutral"],
  queued: ["Queued", "busy"],
  processing: ["Processing", "busy"],
  ready: ["Ready", "good"],
  failed: ["Failed", "bad"],
};

export function VideoStatus({ video }: { video: Video }) {
  const [label, tone] = LABELS[video.status];
  return <Badge tone={tone}>{label}</Badge>;
}

const STAGES: Record<string, string> = {
  transcript: "Reading the transcript",
  chunking: "Splitting it into passages",
  embedding: "Building the search index",
  indexing: "Saving the index",
};

export function JobProgress({ video }: { video: Video }) {
  const job = useQuery({
    queryKey: ["job", video.id],
    queryFn: () => api.job(video.id),
    refetchInterval: 1000,
    enabled: isWorking(video),
  });
  const percent = Math.round((job.data?.progress ?? 0) * 100);
  return (
    <div>
      <p className="mb-2 text-sm">{STAGES[job.data?.stage ?? ""] ?? "Waiting to start"}…</p>
      <div
        role="progressbar"
        aria-label="Processing"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-2 overflow-hidden rounded-full bg-sunk"
      >
        <div className="h-full bg-accent transition-[width]" style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}

export function useInvalidateVideos() {
  const client = useQueryClient();
  return () => {
    for (const key of ["videos", "video", "transcript", "job"]) client.invalidateQueries({ queryKey: [key] });
  };
}

/** Explains why a video is not ready and offers the way forward. */
export function VideoSetup({ video }: { video: Video }) {
  const refresh = useInvalidateVideos();
  const input = useRef<HTMLInputElement>(null);
  const upload = useMutation({ mutationFn: (file: File) => api.uploadTranscript(video.id, file), onSuccess: refresh });
  const retry = useMutation({ mutationFn: () => api.reindex(video.id), onSuccess: refresh });

  if (isWorking(video)) return <JobProgress video={video} />;
  return (
    <div className="space-y-3 text-sm">
      {video.error_message && <ErrorNote error={video.error_message} />}
      <p className="text-muted">
        Upload this video’s captions as an SRT, VTT, or JSON file. Use captions you have the right to use.
      </p>
      <div className="flex flex-wrap gap-2">
        <input
          ref={input}
          type="file"
          accept=".srt,.vtt,.json"
          aria-label="Transcript file"
          className="sr-only"
          tabIndex={-1}
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) upload.mutate(file);
            e.target.value = "";
          }}
        />
        <Button busy={upload.isPending} onClick={() => input.current?.click()}>
          Upload transcript
        </Button>
        {video.status === "failed" && (
          <Button variant="secondary" busy={retry.isPending} onClick={() => retry.mutate()}>
            Process again
          </Button>
        )}
      </div>
      <ErrorNote error={upload.error ?? retry.error} />
    </div>
  );
}
