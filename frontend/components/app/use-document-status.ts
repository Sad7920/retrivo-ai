"use client";

import { useEffect, useRef } from "react";

import type { WorkspaceDocument } from "@/lib/api";

const POLL_MS = 2000;

function isInFlight(status: WorkspaceDocument["status"]): boolean {
  return status === "pending" || status === "parsed";
}

/**
 * Polls while any document is still pending or parsed. The interval stops on
 * unmount, when nothing is in flight, and it skips a tick if the previous
 * refresh has not finished.
 */
export function useDocumentStatusPolling(
  workspaceId: string | null,
  documents: WorkspaceDocument[],
  enabled: boolean,
  refreshDocuments: () => Promise<void>
): void {
  const inFlight = useRef(false);
  const needsPoll = enabled && documents.some((document) => isInFlight(document.status));

  useEffect(() => {
    if (!workspaceId || !needsPoll) return;

    const timer = window.setInterval(() => {
      if (inFlight.current) return;
      inFlight.current = true;
      void refreshDocuments().finally(() => {
        inFlight.current = false;
      });
    }, POLL_MS);

    return () => window.clearInterval(timer);
  }, [needsPoll, refreshDocuments, workspaceId]);
}
