import type { components } from "../types/api";
import { request } from "./http";

export type Schema = components["schemas"];
export type Video = Schema["VideoOut"];
export type Segment = Schema["SegmentOut"];

const get = <T>(path: string) => request<T>("GET", path);
const post = <T>(path: string, body?: unknown) => request<T>("POST", path, body);

export const api = {
  health: () => get<Schema["Ready"]>("/health/ready"),

  videos: () => get<Video[]>("/videos"),
  video: (id: number) => get<Video>(`/videos/${id}`),
  addVideo: (body: Schema["VideoCreate"]) => post<Video>("/videos", body),
  deleteVideo: (id: number) => request<void>("DELETE", `/videos/${id}`),
  reindex: (id: number) => post<Schema["JobOut"]>(`/videos/${id}/reindex`),
  job: (id: number) => get<Schema["JobOut"]>(`/videos/${id}/job`),
  transcript: (id: number) => get<Schema["TranscriptOut"]>(`/videos/${id}/transcript`),
  uploadTranscript: (id: number, file: File) => {
    const form = new FormData();
    form.set("file", file);
    return request<Schema["JobOut"]>("PUT", `/videos/${id}/transcript`, form);
  },
};
