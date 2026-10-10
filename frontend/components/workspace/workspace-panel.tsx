"use client";

import { useId } from "react";

import { DocumentList } from "@/components/workspace/document-list";
import { SourcePanel } from "@/components/workspace/source-panel";
import { onTabListKeyDown, UnderlineTab } from "@/components/workspace/underline-tab";
import type { Citation, WorkspaceDocument } from "@/lib/api";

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
      <div
        role="tablist"
        aria-label="Workspace details"
        className="flex shrink-0 border-b border-border px-3 pr-12"
        onKeyDown={onTabListKeyDown}
      >
        <UnderlineTab
          id={`${baseId}-sources`}
          panelId={panelId}
          density="regular"
          active={tab === "sources"}
          onClick={() => onTabChange("sources")}
        >
          Sources
        </UnderlineTab>
        <UnderlineTab
          id={`${baseId}-documents`}
          panelId={panelId}
          density="regular"
          active={tab === "documents"}
          onClick={() => onTabChange("documents")}
        >
          Documents
        </UnderlineTab>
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
