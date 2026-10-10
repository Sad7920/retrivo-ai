"use client";

import { useId } from "react";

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
import { onTabListKeyDown, UnderlineTab } from "@/components/workspace/underline-tab";
import { useUploadForm } from "@/components/workspace/use-upload-form";
import { cn } from "cn";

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
  const {
    tab,
    setTab,
    file,
    setFile,
    url,
    setUrl,
    dragging,
    setDragging,
    progress,
    error,
    setError,
    pending,
    fileRef,
    close,
    chooseFile,
    submit,
    fileReady,
    urlReady,
  } = useUploadForm(workspaceId, onOpenChange, onUploaded);
  const baseId = useId();
  const panelId = `${baseId}-panel`;

  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent showCloseButton={false} className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Add a document</DialogTitle>
          <DialogDescription>
            PDF and Markdown files stay in this workspace. A URL is fetched once and indexed.
          </DialogDescription>
        </DialogHeader>

        <div
          role="tablist"
          aria-label="How to add a document"
          className="flex border-b border-border"
          onKeyDown={onTabListKeyDown}
        >
          <UnderlineTab
            id={`${baseId}-file`}
            panelId={panelId}
            density="compact"
            active={tab === "file"}
            onClick={() => setTab("file")}
          >
            File
          </UnderlineTab>
          <UnderlineTab
            id={`${baseId}-url`}
            panelId={panelId}
            density="compact"
            active={tab === "url"}
            onClick={() => setTab("url")}
          >
            URL
          </UnderlineTab>
        </div>

        {tab === "file" ? (
          <div
            role="tabpanel"
            id={panelId}
            aria-labelledby={`${baseId}-file`}
            className="flex flex-col gap-3"
          >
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
          <div
            role="tabpanel"
            id={panelId}
            aria-labelledby={`${baseId}-url`}
            className="flex flex-col gap-2"
          >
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
          <Button
            type="button"
            onClick={() => void submit()}
            disabled={pending || (tab === "file" ? !fileReady : !urlReady)}
          >
            {pending ? "Adding…" : tab === "file" ? "Upload" : "Add page"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
