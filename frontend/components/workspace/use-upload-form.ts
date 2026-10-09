"use client";

import { useRef, useState } from "react";

import { ApiError, errorMessage, isAbortError } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { validatePageUrl, validateUpload } from "@/lib/upload-file";

export type UploadTab = "file" | "url";

export function useUploadForm(
  workspaceId: string,
  onOpenChange: (open: boolean) => void,
  onUploaded: () => void
) {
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

  return {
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
    fileReady: tab === "file" && file !== null,
    urlReady: tab === "url" && url.trim().length > 0,
  };
}

function uploadError(cause: unknown): string {
  if (cause instanceof ApiError && cause.status === 409) {
    return "This document is already in the workspace.";
  }
  return errorMessage(cause, "The document could not be added. Check that the API is running.");
}
