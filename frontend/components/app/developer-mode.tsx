"use client";

import { createContext, useCallback, useContext, useMemo, useSyncExternalStore } from "react";

import {
  DEFAULT_RETRIEVAL_SETTINGS,
  DEVELOPER_MODE_KEY,
  RETRIEVAL_SETTINGS_KEY,
  clampFinalK,
  parseRetrievalSettings,
  type RetrievalSettings,
} from "@/lib/developer-preferences";

export type { RetrievalSettings };
export { DEFAULT_RETRIEVAL_SETTINGS };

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
  enabledSnapshot = readStorage(DEVELOPER_MODE_KEY) === "true";
  settingsSnapshot = readStoredSettings();
}

function readStoredSettings(): RetrievalSettings {
  const raw = readStorage(RETRIEVAL_SETTINGS_KEY);
  if (!raw) return DEFAULT_RETRIEVAL_SETTINGS;
  try {
    const parsed: unknown = JSON.parse(raw);
    return parseRetrievalSettings(parsed);
  } catch {
    return DEFAULT_RETRIEVAL_SETTINGS;
  }
}

function readStorage(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key: string, value: string) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // Private mode and blocked storage keep the in-memory snapshot for this tab.
  }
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
    writeStorage(DEVELOPER_MODE_KEY, value ? "true" : "false");
    emit();
  }, []);

  const setSettings = useCallback((value: RetrievalSettings) => {
    const next = {
      mode: value.mode,
      rerank: value.rerank,
      k: clampFinalK(value.k),
    };
    settingsSnapshot = next;
    writeStorage(RETRIEVAL_SETTINGS_KEY, JSON.stringify(next));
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
