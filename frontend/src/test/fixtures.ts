import type { Message, Video } from "../services/api";

export const video: Video = {
  id: 1,
  youtube_id: "aircAruvnKk",
  title: "Neural networks",
  channel: "3Blue1Brown",
  duration_s: 1120,
  thumbnail_url: null,
  status: "ready",
  error_code: null,
  error_message: null,
  created_at: "2026-01-01T00:00:00Z",
};

export const transcript = {
  source: "upload",
  language: "en",
  is_generated: null,
  segments: [
    { idx: 0, text: "This is a 3.", start_s: 4.2, duration_s: 1 },
    { idx: 1, text: "Neurons hold a number.", start_s: 75.9, duration_s: 2 },
  ],
};

/** Stands in for YouTube's player and records what it was told to do. */
export function fakeYouTube() {
  const log: unknown[][] = [];
  const record =
    (name: string) =>
    (...args: unknown[]) =>
      void log.push([name, ...args]);
  window.YT = {
    Player: class {
      constructor(_: HTMLElement, options: { videoId: string; events?: { onReady?: () => void } }) {
        log.push(["create", options.videoId]);
        queueMicrotask(() => options.events?.onReady?.());
      }
      seekTo = record("seekTo");
      playVideo = record("playVideo");
      cueVideoById = record("cueVideoById");
      loadVideoById = record("loadVideoById");
      destroy = record("destroy");
      getCurrentTime = () => 0;
    },
  };
  return log;
}

const passage = {
  chunk_id: 7,
  video_id: 1,
  youtube_id: "aircAruvnKk",
  title: "Neural networks",
  text: "Neurons hold a number.",
  start_s: 75.9,
  end_s: 77.9,
  scores: { rerank: { rank: 1, score: 2.5 } },
};

export const question: Message = {
  id: 1,
  role: "user",
  content: "What is a neuron?",
  outcome: null,
  not_covered: null,
  search_query: null,
  citations: [],
  trace: null,
  created_at: "2026-01-01T00:00:00Z",
};

export const answer: Message = {
  id: 2,
  role: "assistant",
  content: "A neuron **holds** a number. [^1] See [this](https://evil.example).",
  outcome: "answered",
  not_covered: null,
  search_query: "What is a neuron?",
  citations: [
    {
      ordinal: 1,
      video_id: 1,
      youtube_id: "aircAruvnKk",
      title: "Neural networks",
      quote: "Neurons hold a number.",
      start_s: 75.9,
      end_s: 77.9,
    },
  ],
  trace: {
    strategy: "hybrid_reranked",
    passages: [passage],
    timings_ms: { total: 500, llm: 1500 },
    reason: null,
    level: "intermediate",
    llm_model: "m",
    input_tokens: 100,
    output_tokens: 20,
  },
  created_at: "2026-01-01T00:00:01Z",
};
