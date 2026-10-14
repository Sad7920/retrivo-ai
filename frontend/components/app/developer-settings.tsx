"use client";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { useDeveloperMode, type RetrievalSettings } from "@/components/app/developer-mode";
import type { RetrievalMode } from "@/lib/api";

const MODES: { value: RetrievalMode; label: string }[] = [
  { value: "hybrid", label: "Hybrid" },
  { value: "vector", label: "Vector" },
  { value: "bm25", label: "BM25" },
];

export function DeveloperSettings({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const { enabled, setEnabled, settings, setSettings } = useDeveloperMode();
  const hybrid = settings.mode === "hybrid";

  function update(patch: Partial<RetrievalSettings>) {
    setSettings({ ...settings, ...patch });
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full bg-surface sm:max-w-sm">
        <SheetHeader>
          <SheetTitle>Settings</SheetTitle>
          <SheetDescription>Developer tools stay in this browser.</SheetDescription>
        </SheetHeader>
        <div className="flex flex-col gap-5 px-4 pb-4">
          <label className="flex items-center justify-between gap-3 text-sm text-foreground">
            <span>
              Developer mode
              <span className="mt-1 block text-xs text-muted-foreground">
                Show retrieval internals on each answer.
              </span>
            </span>
            <input
              type="checkbox"
              checked={enabled}
              onChange={(event) => setEnabled(event.target.checked)}
              className="focus-ring size-4 accent-primary"
            />
          </label>

          {enabled && (
            <fieldset className="flex flex-col gap-4 border-t border-border pt-4">
              <legend className="text-label text-subtle-foreground">Next question</legend>
              <div className="flex flex-col gap-2">
                <span className="text-sm text-foreground" id="retrieval-mode-label">
                  Retrieval mode
                </span>
                <div role="radiogroup" aria-labelledby="retrieval-mode-label" className="flex flex-col gap-1.5">
                  {MODES.map((mode) => (
                    <label key={mode.value} className="flex items-center gap-2 text-sm text-foreground">
                      <input
                        type="radio"
                        name="retrieval-mode"
                        value={mode.value}
                        checked={settings.mode === mode.value}
                        onChange={() => update({ mode: mode.value })}
                        className="focus-ring size-4 accent-primary"
                      />
                      {mode.label}
                    </label>
                  ))}
                </div>
              </div>

              <label className="flex items-center justify-between gap-3 text-sm text-foreground">
                <span>
                  Re-rank
                  <span className="mt-1 block text-xs text-muted-foreground">
                    {hybrid ? "Re-order the fused list before answering." : "Re-rank runs on hybrid search."}
                  </span>
                </span>
                <input
                  type="checkbox"
                  checked={settings.rerank}
                  disabled={!hybrid}
                  onChange={(event) => update({ rerank: event.target.checked })}
                  className="focus-ring size-4 accent-primary disabled:opacity-50"
                />
              </label>

              <div className="flex flex-col gap-1.5">
                <Label htmlFor="final-k">Passages to keep</Label>
                <Input
                  id="final-k"
                  type="number"
                  min={1}
                  max={20}
                  inputMode="numeric"
                  value={settings.k}
                  onChange={(event) => {
                    const parsed = Number(event.target.value);
                    if (Number.isInteger(parsed)) update({ k: parsed });
                  }}
                />
                <p className="text-xs text-muted-foreground">From 1 to 20. This is the final depth.</p>
              </div>
            </fieldset>
          )}
        </div>
      </SheetContent>
    </Sheet>
  );
}
