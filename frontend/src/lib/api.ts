import axios from "axios";

export const API_URL: string = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");
export const WS_URL = API_URL.replace(/^http/, "ws") + "/ws/transcribe";

export const http = axios.create({ baseURL: API_URL, timeout: 15000 });

export interface Transcription {
  id: string; title: string; content: string; language: string | null;
  duration_seconds: number; word_count: number; created_at: string; updated_at: string;
}
export interface Page { items: Transcription[]; total: number; page: number; page_size: number }
export interface Stats {
  total_transcriptions: number; total_sessions: number; total_words: number;
  total_duration_seconds: number; recent: Transcription[]; by_language: { language: string; count: number }[];
}
export interface LangCap {
  code: string; name: string; native: string; script: string; selectable: boolean;
  tier: "verified" | "limited" | "poor" | "unvalidated" | "unsupported";
  synthetic_cer: number | null; model_used: string | null; auto_detect_confused_as: string | null; auto_detect_reliable: boolean | null; native_validated: boolean;
}
export interface LangCaps {
  model: string; measured: boolean; measured_models: string[];
  modes: { code: string; name: string }[]; languages: LangCap[]; future: { code: string; name: string }[];
}
export interface Health { status: string; database: string; model: string; model_loaded: boolean; device: string | null }
export interface ListParams { q?: string; language?: string; date_from?: string; date_to?: string; sort?: "newest" | "oldest"; page?: number; page_size?: number }

export const api = {
  languages: (model: string) => http.get<LangCaps>("/api/languages", { params: { model } }).then((r) => r.data),
  health: () => http.get<Health>("/api/health").then((r) => r.data),
  stats: () => http.get<Stats>("/api/dashboard/stats").then((r) => r.data),
  list: (p: ListParams) =>
    http.get<Page>("/api/transcriptions", { params: Object.fromEntries(Object.entries(p).filter(([, v]) => v !== "" && v != null)) }).then((r) => r.data),
  get: (id: string) => http.get<Transcription>(`/api/transcriptions/${id}`).then((r) => r.data),
  create: (b: { title: string; content: string; language?: string | null; duration_seconds?: number }) =>
    http.post<Transcription>("/api/transcriptions", b).then((r) => r.data),
  update: (id: string, b: { title?: string; content?: string }) =>
    http.put<Transcription>(`/api/transcriptions/${id}`, b).then((r) => r.data),
  remove: (id: string) => http.delete(`/api/transcriptions/${id}`),
};

export function errMsg(e: unknown): string {
  if (axios.isAxiosError(e)) {
    if (!e.response) return "Cannot reach the server. Is the backend running?";
    const d = e.response.data?.detail;
    return typeof d === "string" ? d : "Request failed (" + e.response.status + ")";
  }
  return e instanceof Error ? e.message : "Something went wrong";
}
