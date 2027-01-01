import type { components } from "../types/api";
import { request } from "./http";

export type Schema = components["schemas"];
export type Video = Schema["VideoOut"];
export type Segment = Schema["SegmentOut"];
export type Message = Schema["MessageOut"];
export type Citation = Schema["CitationOut"];
export type Passage = Schema["PassageOut"];
export type Session = Schema["SessionOut"];
export type Level = Schema["MessageCreate"]["level"];
export type Strategy = Schema["SearchResponse"]["strategy"];
export type Material = Schema["MaterialOut"];
export type MaterialDetail = Schema["MaterialDetail"];
export type MaterialKind = Material["kind"];
export type SourceRef = Schema["SourceRef"];
export type Collection = Schema["CollectionOut"];
export type Note = Schema["NoteOut"];
export type NoteWrite = Schema["NoteWrite"];
export type Settings = Schema["SettingsOut"];
export type Experiment = Schema["Experiment"];

const get = <T>(path: string) => request<T>("GET", path);
const post = <T>(path: string, body?: unknown) => request<T>("POST", path, body);

export type Task = Schema["TranscribeRequest"]["task"];

export const api = {
  health: () => get<Schema["Ready"]>("/health/ready"),

  videos: () => get<Video[]>("/videos"),
  video: (id: number) => get<Video>(`/videos/${id}`),
  addVideo: (body: Schema["VideoCreate"]) => post<Video>("/videos", body),
  addLink: (body: Schema["LinkCreate"]) => post<Video>("/videos/link", body),
  addRecording: (file: File, task: Task) => {
    const form = new FormData();
    form.set("file", file);
    form.set("task", task);
    return request<Video>("POST", "/videos/upload", form);
  },
  transcribe: (id: number, task: Task) => post<Schema["JobOut"]>(`/videos/${id}/transcribe`, { task }),
  deleteVideo: (id: number) => request<void>("DELETE", `/videos/${id}`),
  reindex: (id: number) => post<Schema["JobOut"]>(`/videos/${id}/reindex`),
  job: (id: number) => get<Schema["JobOut"]>(`/videos/${id}/job`),
  transcript: (id: number) => get<Schema["TranscriptOut"]>(`/videos/${id}/transcript`),
  uploadTranscript: (id: number, file: File) => {
    const form = new FormData();
    form.set("file", file);
    return request<Schema["JobOut"]>("PUT", `/videos/${id}/transcript`, form);
  },

  sessions: (videoId?: number) => get<Session[]>(`/sessions${videoId ? `?video_id=${videoId}` : ""}`),
  createSession: (video_ids: number[]) => post<Session>("/sessions", { video_ids }),
  deleteSession: (id: number) => request<void>("DELETE", `/sessions/${id}`),
  messages: (id: number) => get<Message[]>(`/sessions/${id}/messages`),
  ask: (id: number, body: { content: string; level: Level }) =>
    post<Schema["Exchange"]>(`/sessions/${id}/messages`, body),
  search: (body: Schema["SearchRequest"]) => post<Schema["SearchResponse"]>("/search", body),

  materials: (params: { kind?: MaterialKind; video_id?: number } = {}) => {
    const query = new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)]));
    return get<Material[]>(`/materials${query.size ? `?${query}` : ""}`);
  },
  material: (id: number) => get<MaterialDetail>(`/materials/${id}`),
  createMaterial: (body: Partial<Schema["MaterialCreate"]> & Pick<Schema["MaterialCreate"], "kind" | "video_ids">) =>
    post<Material>("/materials", body),
  retryMaterial: (id: number) => post<void>(`/materials/${id}/retry`),
  deleteMaterial: (id: number) => request<void>("DELETE", `/materials/${id}`),
  attempts: (id: number) => get<Schema["AttemptSummary"][]>(`/materials/${id}/attempts`),
  submitAttempt: (id: number, answers: (number | null)[]) =>
    post<Schema["AttemptOut"]>(`/materials/${id}/attempts`, { answers }),

  collections: () => get<Collection[]>("/collections"),
  createCollection: (body: Schema["CollectionWrite"]) => post<Collection>("/collections", body),
  updateCollection: (id: number, body: Schema["CollectionWrite"]) =>
    request<Collection>("PUT", `/collections/${id}`, body),
  deleteCollection: (id: number) => request<void>("DELETE", `/collections/${id}`),

  notes: (videoId?: number) => get<Note[]>(`/notes${videoId ? `?video_id=${videoId}` : ""}`),
  createNote: (body: NoteWrite) => post<Note>("/notes", body),
  updateNote: (id: number, body: NoteWrite) => request<Note>("PUT", `/notes/${id}`, body),
  deleteNote: (id: number) => request<void>("DELETE", `/notes/${id}`),

  settings: () => get<Settings>("/settings"),
  updateSettings: (body: Schema["SettingsPatch"]) => request<Settings>("PATCH", "/settings", body),

  experiments: () => get<Experiment[]>("/evaluation/experiments"),
};
