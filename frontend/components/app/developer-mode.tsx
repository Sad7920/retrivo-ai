"use client";

import { createContext, useCallback, useContext, useMemo, useSyncExternalStore } from "react";

import type { RetrievalMode } from "@/lib/api";

const MODE_KEY = "retrivo.developerMode";
const SETTINGS_KEY = "retrivo.retrievalSettings";

export type RetrievalSettings = {
  mode: RetrievalMode;
  rerank: boolean;
  k: number;
};

export const DEFAULT_RETRIEVAL_SETTINGS: RetrievalSettings = {
  mode: "hybrid",
  rerank: true,
  k: 5,
};

type DeveloperContextValue = {
  enabled: boolean;
  setEnabled: (enabled: boolean) => void;
  settings: RetrievalSettings;
  setSettings: (settings: RetrievalSettings) => void;
};

const DeveloperContext = createContext<DeveloperContextValue | null>(null);

const listeners = new Set<() => void>();
let enabledSnapshot = false;
let settingsSnapshot: RetrievalSettings = DEFAULT_RETRIEVAL_SETTINGS;
let hydrated = false;

function hydrate() {
  if (hydrated || typeof window === "undefined") return;
  hydrated = true;
  enabledSnapshot = window.localStorage.getItem(MODE_KEY) === "true";
  settingsSnapshot = readSettings();
}

function emit() {
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  const onStorage = () => {
    hydrated = false;
    hydrate();
    emit();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

function readEnabled() {
  hydrate();
  return enabledSnapshot;
}

function readSettingsSnapshot() {
  hydrate();
  return settingsSnapshot;
}

export function DeveloperProvider({ children }: { children: React.ReactNode }) {
  const enabled = useSyncExternalStore(subscribe, readEnabled, () => false);
  const settings = useSyncExternalStore(
    subscribe,
    readSettingsSnapshot,
    () => DEFAULT_RETRIEVAL_SETTINGS
  );

  const setEnabled = useCallback((value: boolean) => {
    enabledSnapshot = value;
    window.localStorage.setItem(MODE_KEY, value ? "true" : "false");
    emit();
  }, []);

  const setSettings = useCallback((value: RetrievalSettings) => {
    const next = {
      mode: value.mode,
      rerank: value.rerank,
      k: clampK(value.k),
    };
    settingsSnapshot = next;
    window.localStorage.setItem(SETTINGS_KEY, JSON.stringify(next));
    emit();
  }, []);

  const context = useMemo(
    () => ({ enabled, setEnabled, settings, setSettings }),
    [enabled, setEnabled, settings, setSettings]
  );

  return <DeveloperContext.Provider value={context}>{children}</DeveloperContext.Provider>;
}

export function useDeveloperMode(): DeveloperContextValue {
  const value = useContext(DeveloperContext);
  if (!value) throw new Error("useDeveloperMode must be used within DeveloperProvider");
  return value;
}

function readSettings(): RetrievalSettings {
  try {
    const raw = window.localStorage.getItem(SETTINGS_KEY);
    if (!raw) return DEFAULT_RETRIEVAL_SETTINGS;
    const parsed = JSON.parse(raw) as Partial<RetrievalSettings>;
    const mode =
      parsed.mode === "vector" || parsed.mode === "bm25" || parsed.mode === "hybrid"
        ? parsed.mode
        : "hybrid";
    return {
      mode,
      rerank: typeof parsed.rerank === "boolean" ? parsed.rerank : true,
      k: clampK(typeof parsed.k === "number" ? parsed.k : 5),
    };
  } catch {
    return DEFAULT_RETRIEVAL_SETTINGS;
  }
}

function clampK(value: number): number {
  if (!Number.isFinite(value)) return 5;
  return Math.min(20, Math.max(1, Math.round(value)));
}
