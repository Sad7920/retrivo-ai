"use client";

import { useId } from "react";

import { DocumentList } from "@/components/workspace/document-list";
import { SourcePanel } from "@/components/workspace/source-panel";
import type { Citation, WorkspaceDocument } from "@/lib/api";
import { cn } from "cn";

export type PanelTab = "sources" | "documents";

export function WorkspacePanel({
  tab,
  onTabChange,
  citations,
  activeIndex,
  onSelect,
  documents,
  documentsLoading,
  documentsError,
  onUpload,
  onDelete,
  onRetry,
}: {
  tab: PanelTab;
  onTabChange: (tab: PanelTab) => void;
  citations: Citation[];
  activeIndex: number | null;
  onSelect: (index: number) => void;
  documents: WorkspaceDocument[];
  documentsLoading: boolean;
  documentsError: string | null;
  onUpload: () => void;
  onDelete: (document: WorkspaceDocument) => void;
  onRetry: () => void;
}) {
  const baseId = useId();
  const panelId = `${baseId}-panel`;

  return (
    <div className="flex h-full min-h-0 flex-col bg-surface">
      <div role="tablist" aria-label="Workspace details" className="flex shrink-0 border-b border-border px-3 pr-12">
        <PanelTab
          id={`${baseId}-sources`}
          panelId={panelId}
          active={tab === "sources"}
          onClick={() => onTabChange("sources")}
        >
          Sources
        </PanelTab>
        <PanelTab
          id={`${baseId}-documents`}
          panelId={panelId}
          active={tab === "documents"}
          onClick={() => onTabChange("documents")}
        >
          Documents
        </PanelTab>
      </div>
      <div
        role="tabpanel"
        id={panelId}
        aria-labelledby={`${baseId}-${tab}`}
        className="min-h-0 flex-1 overflow-y-auto p-4"
      >
        {tab === "sources" ? (
          <SourcePanel citations={citations} activeIndex={activeIndex} onSelect={onSelect} />
        ) : (
          <DocumentList
            documents={documents}
            loading={documentsLoading}
            error={documentsError}
            onUpload={onUpload}
            onDelete={onDelete}
            onRetry={onRetry}
          />
        )}
      </div>
    </div>
  );
}

function PanelTab({
  id,
  panelId,
  active,
  onClick,
  children,
}: {
  id: string;
  panelId: string;
  active: boolean;
  onClick: () => void;
  children: string;
}) {
  return (
    <button
      type="button"
      role="tab"
      id={id}
      aria-selected={active}
      aria-controls={panelId}
      onClick={onClick}
      className={cn(
        "focus-ring -mb-px border-b-2 px-3 py-3 text-sm",
        active
          ? "border-primary font-medium text-link"
          : "border-transparent text-muted-foreground hover:text-foreground"
      )}
    >
      {children}
    </button>
  );
}
