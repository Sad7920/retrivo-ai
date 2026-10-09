"use client";

import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, errorMessage, isAbortError } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { validatePageUrl, validateUpload } from "@/lib/upload-file";
import { cn } from "cn";

type UploadTab = "file" | "url";

export function UploadDialog({
  open,
  onOpenChange,
  workspaceId,
  onUploaded,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  workspaceId: string;
  onUploaded: () => void;
}) {
  const getApi = useApi();
  const fileRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  const [tab, setTab] = useState<UploadTab>("file");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [dragging, setDragging] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  function reset() {
    abortRef.current?.abort();
    abortRef.current = null;
    setFile(null);
    setUrl("");
    setProgress(null);
    setError(null);
    setPending(false);
    setDragging(false);
    if (fileRef.current) fileRef.current.value = "";
  }

  function close(next: boolean) {
    if (!next) reset();
    onOpenChange(next);
  }

  function chooseFile(next: File | null) {
    if (!next) return;
    const problem = validateUpload(next);
    setError(problem);
    setFile(problem ? null : next);
    setProgress(null);
  }

  async function submit() {
    setError(null);
    if (tab === "file") {
      if (!file) {
        setError("Choose a PDF or Markdown file.");
        return;
      }
      const problem = validateUpload(file);
      if (problem) {
        setError(problem);
        return;
      }
      const controller = new AbortController();
      abortRef.current = controller;
      setPending(true);
      setProgress(0);
      try {
        const api = await getApi();
        await api.uploadDocument(workspaceId, file, {
          signal: controller.signal,
          onProgress: setProgress,
        });
        reset();
        onOpenChange(false);
        onUploaded();
      } catch (cause) {
        if (isAbortError(cause)) return;
        setProgress(null);
        setError(uploadError(cause));
      } finally {
        setPending(false);
      }
      return;
    }

    const problem = validatePageUrl(url);
    if (problem) {
      setError(problem);
      return;
    }
    setPending(true);
    try {
      const api = await getApi();
      await api.ingestUrl(workspaceId, url.trim());
      reset();
      onOpenChange(false);
      onUploaded();
    } catch (cause) {
      setError(uploadError(cause));
    } finally {
      setPending(false);
    }
  }

  const fileReady = tab === "file" && file !== null;
  const urlReady = tab === "url" && url.trim().length > 0;

  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent showCloseButton={false} className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Add a document</DialogTitle>
          <DialogDescription>
            PDF and Markdown files stay in this workspace. A URL is fetched once and indexed.
          </DialogDescription>
        </DialogHeader>

        <div role="tablist" aria-label="How to add a document" className="flex border-b border-border">
          <PanelTab active={tab === "file"} onClick={() => setTab("file")}>
            File
          </PanelTab>
          <PanelTab active={tab === "url"} onClick={() => setTab("url")}>
            URL
          </PanelTab>
        </div>

        {tab === "file" ? (
          <div className="flex flex-col gap-3">
            <button
              type="button"
              onClick={() => fileRef.current?.click()}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                const dropped = event.dataTransfer.files;
                if (dropped.length > 1) {
                  setError("Add one file at a time.");
                  setFile(null);
                  return;
                }
                chooseFile(dropped[0] ?? null);
              }}
              className={cn(
                "focus-ring rounded-card border border-dashed border-border-strong px-4 py-8 text-center",
                dragging ? "bg-veil" : "bg-surface"
              )}
            >
              <span className="block text-sm text-foreground">Drop a PDF or Markdown file</span>
              <span className="mt-1 block text-xs text-subtle-foreground">or click to choose one, up to 20 MB</span>
            </button>
            <input
              ref={fileRef}
              type="file"
              accept=".pdf,.md,.markdown,application/pdf,text/markdown"
              className="sr-only"
              aria-label="Choose a file"
              onChange={(event) => chooseFile(event.target.files?.[0] ?? null)}
            />
            {file && <p className="truncate text-sm text-muted-foreground">{file.name}</p>}
            {progress !== null && (
              <div
                role="progressbar"
                aria-label="Upload progress"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(progress * 100)}
                className="h-1 overflow-hidden rounded-pill bg-veil"
              >
                <div className="h-full bg-primary" style={{ width: `${Math.round(progress * 100)}%` }} />
              </div>
            )}
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            <Label htmlFor="document-url">Page URL</Label>
            <Input
              id="document-url"
              type="url"
              inputMode="url"
              placeholder="https://react.dev/learn"
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              autoFocus
            />
          </div>
        )}

        {error && <p className="text-sm text-error">{error}</p>}

        <DialogFooter>
          <Button type="button" variant="secondary" onClick={() => close(false)} disabled={pending}>
            Cancel
          </Button>
          <Button type="button" onClick={() => void submit()} disabled={pending || (tab === "file" ? !fileReady : !urlReady)}>
            {pending ? "Adding…" : tab === "file" ? "Upload" : "Add page"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function PanelTab({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: string;
}) {
  return (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      onClick={onClick}
      className={cn(
        "focus-ring -mb-px border-b-2 px-3 py-2 text-sm",
        active ? "border-primary font-medium text-link" : "border-transparent text-muted-foreground hover:text-foreground"
      )}
    >
      {children}
    </button>
  );
}

function uploadError(cause: unknown): string {
  if (cause instanceof ApiError && cause.status === 409) {
    return "This document is already in the workspace.";
  }
  return errorMessage(cause, "The document could not be added. Check that the API is running.");
}
