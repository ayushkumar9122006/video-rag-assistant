import type { Video } from "../services/api";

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
