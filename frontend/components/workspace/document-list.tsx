"use client";

import { FileText, FileType, Globe, Trash2 } from "lucide-react";
import type { ComponentType } from "react";

import { StatusBadge } from "@/components/retrivo/status-badge";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { SourceType, WorkspaceDocument } from "@/lib/api";
import { formatDocumentCaption } from "@/lib/source-format";

const TYPE_ICON: Record<SourceType, ComponentType<{ className?: string; "aria-hidden"?: boolean }>> = {
  pdf: FileText,
  markdown: FileType,
  web: Globe,
};

export function DocumentList({
  documents,
  loading,
  error,
  onUpload,
  onDelete,
  onRetry,
}: {
  documents: WorkspaceDocument[];
  loading: boolean;
  error: string | null;
  onUpload: () => void;
  onDelete: (document: WorkspaceDocument) => void;
  onRetry: () => void;
}) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex justify-end">
        <Button type="button" variant="secondary" size="sm" onClick={onUpload}>
          Upload
        </Button>
      </div>

      {loading && documents.length === 0 ? (
        <DocumentSkeleton />
      ) : error && documents.length === 0 ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-error">{error}</p>
          <Button type="button" variant="secondary" size="sm" onClick={onRetry} className="self-start">
            Try again
          </Button>
        </div>
      ) : documents.length === 0 ? (
        <p className="text-sm text-muted-foreground">No documents yet.</p>
      ) : (
        <ul className="flex flex-col gap-1">
          {documents.map((document) => (
            <DocumentRow key={document.id} document={document} onDelete={onDelete} />
          ))}
        </ul>
      )}
    </div>
  );
}

function DocumentRow({
  document,
  onDelete,
}: {
  document: WorkspaceDocument;
  onDelete: (document: WorkspaceDocument) => void;
}) {
  const Icon = TYPE_ICON[document.source_type];
  const badge = <StatusBadge status={document.status} />;

  return (
    <li className="flex items-start gap-2 rounded-row px-2 py-2 hover:bg-veil">
      <Icon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="truncate text-sm text-foreground">{document.name}</span>
          {document.status === "failed" && document.error ? (
            <Tooltip>
              <TooltipTrigger asChild>
                <button type="button" className="focus-ring rounded-pill" aria-label={document.error}>
                  {badge}
                </button>
              </TooltipTrigger>
              <TooltipContent>{document.error}</TooltipContent>
            </Tooltip>
          ) : (
            badge
          )}
        </div>
        <p className="mt-1 font-mono text-xs text-subtle-foreground tabular-nums">
          {formatDocumentCaption(document)}
        </p>
      </div>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        aria-label={`Delete ${document.name}`}
        onClick={() => onDelete(document)}
      >
        <Trash2 aria-hidden />
      </Button>
    </li>
  );
}

function DocumentSkeleton() {
  return (
    <div className="flex flex-col gap-2" aria-hidden>
      {[0, 1, 2].map((index) => (
        <div key={index} className="h-12 animate-pulse rounded-row bg-veil" />
      ))}
    </div>
  );
}
