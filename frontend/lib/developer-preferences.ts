import type { RetrievalMode } from "@/lib/api";

/** localStorage. Off until the user turns developer mode on in this browser. */
export const DEVELOPER_MODE_KEY = "retrivo.developerMode";
export const RETRIEVAL_SETTINGS_KEY = "retrivo.retrievalSettings";

export const DEFAULT_FINAL_K = 5;
export const FINAL_K_MIN = 1;
export const FINAL_K_MAX = 20;

export const RETRIEVAL_MODE_OPTIONS = [
  { value: "hybrid", label: "Hybrid" },
  { value: "vector", label: "Vector" },
  { value: "bm25", label: "BM25" },
] as const satisfies readonly { value: RetrievalMode; label: string }[];

export type RetrievalSettings = {
  mode: RetrievalMode;
  rerank: boolean;
  k: number;
};

export const DEFAULT_RETRIEVAL_SETTINGS: RetrievalSettings = {
  mode: "hybrid",
  rerank: true,
  k: DEFAULT_FINAL_K,
};

export function clampFinalK(value: number): number {
  if (!Number.isFinite(value)) return DEFAULT_FINAL_K;
  return Math.min(FINAL_K_MAX, Math.max(FINAL_K_MIN, Math.round(value)));
}

export function parseRetrievalSettings(value: unknown): RetrievalSettings {
  if (!isRecord(value)) return DEFAULT_RETRIEVAL_SETTINGS;
  return {
    mode: isRetrievalMode(value.mode) ? value.mode : DEFAULT_RETRIEVAL_SETTINGS.mode,
    rerank: typeof value.rerank === "boolean" ? value.rerank : DEFAULT_RETRIEVAL_SETTINGS.rerank,
    k: clampFinalK(typeof value.k === "number" ? value.k : DEFAULT_FINAL_K),
  };
}

function isRetrievalMode(value: unknown): value is RetrievalMode {
  return RETRIEVAL_MODE_OPTIONS.some((option) => option.value === value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
