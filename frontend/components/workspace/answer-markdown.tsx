"use client";

import {
  Children,
  cloneElement,
  createContext,
  isValidElement,
  useContext,
  type ReactNode,
} from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { CitationChip } from "@/components/retrivo/citation-chip";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { Citation } from "@/lib/api";
import { parseCitations } from "@/lib/parse-citations";
import { formatCitationHover } from "@/lib/source-format";

// Sentinels so remark does not treat [1] or [1][2] as a reference link.
const TOKEN = /⟦cite:(\d+)⟧/g;

type RenderIndex = (index: number, key: string) => ReactNode;

const RenderContext = createContext<RenderIndex | null>(null);
const InCodeBlock = createContext(false);

/**
 * Swap citation markers for tokens the markdown parser will leave alone.
 * [1][2] would otherwise be read as a reference link and disappear.
 */
export function shieldCitations(text: string): string {
  return parseCitations(text)
    .map((segment) =>
      segment.type === "text" ? segment.text : segment.indexes.map((index) => `⟦cite:${index}⟧`).join("")
    )
    .join("");
}

function useRenderIndex(): RenderIndex {
  const renderIndex = useContext(RenderContext);
  if (!renderIndex) throw new Error("Answer markdown rendered outside its provider");
  return renderIndex;
}

function withCitations(children: ReactNode, renderIndex: RenderIndex): ReactNode {
  return Children.map(children, (child) => {
    if (typeof child === "string") return chipify(child, renderIndex);
    if (!isValidElement<{ children?: ReactNode }>(child) || child.props.children == null) {
      return child;
    }
    return cloneElement(child, undefined, withCitations(child.props.children, renderIndex));
  });
}

function chipify(text: string, renderIndex: RenderIndex): ReactNode[] {
  const nodes: ReactNode[] = [];
  let cursor = 0;
  let count = 0;

  for (const match of text.matchAll(TOKEN)) {
    const start = match.index ?? 0;
    if (start > cursor) {
      nodes.push(<span key={`t-${start}`}>{text.slice(cursor, start)}</span>);
    }
    nodes.push(renderIndex(Number(match[1]), `c-${start}-${count}`));
    cursor = start + match[0].length;
    count += 1;
  }

  if (cursor < text.length) nodes.push(<span key={`t-${cursor}`}>{text.slice(cursor)}</span>);
  if (nodes.length === 0) nodes.push(text);
  return nodes;
}

function restoreMarkers(children: ReactNode): ReactNode {
  return Children.map(children, (child) => {
    if (typeof child === "string") return child.replace(TOKEN, "[$1]");
    if (!isValidElement<{ children?: ReactNode }>(child) || child.props.children == null) {
      return child;
    }
    return cloneElement(child, undefined, restoreMarkers(child.props.children));
  });
}

function Inline({ children }: { children?: ReactNode }) {
  return withCitations(children, useRenderIndex());
}

const components: Components = {
  p: ({ children }) => (
    <p>
      <Inline>{children}</Inline>
    </p>
  ),
  li: ({ children }) => (
    <li>
      <Inline>{children}</Inline>
    </li>
  ),
  strong: ({ children }) => (
    <strong className="font-medium">
      <Inline>{children}</Inline>
    </strong>
  ),
  em: ({ children }) => (
    <em>
      <Inline>{children}</Inline>
    </em>
  ),
  del: ({ children }) => (
    <del>
      <Inline>{children}</Inline>
    </del>
  ),
  a: ({ href, children }) => (
    <a
      href={href}
      className="text-link underline decoration-primary-border underline-offset-2 hover:decoration-link"
      target="_blank"
      rel="noreferrer"
    >
      <Inline>{children}</Inline>
    </a>
  ),
  h1: ({ children }) => (
    <h2 className="text-[18px] leading-snug font-medium tracking-[-0.01em]">
      <Inline>{children}</Inline>
    </h2>
  ),
  h2: ({ children }) => (
    <h2 className="text-[18px] leading-snug font-medium tracking-[-0.01em]">
      <Inline>{children}</Inline>
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="font-medium">
      <Inline>{children}</Inline>
    </h3>
  ),
  h4: ({ children }) => (
    <h4 className="font-medium">
      <Inline>{children}</Inline>
    </h4>
  ),
  h5: ({ children }) => (
    <h5 className="font-medium">
      <Inline>{children}</Inline>
    </h5>
  ),
  h6: ({ children }) => (
    <h6 className="font-medium">
      <Inline>{children}</Inline>
    </h6>
  ),
  blockquote: ({ children }) => (
    <blockquote className="border-l border-border-strong pl-3 text-muted-foreground">{children}</blockquote>
  ),
  ul: ({ children }) => <ul className="list-disc space-y-2 pl-5">{children}</ul>,
  ol: ({ children }) => <ol className="list-decimal space-y-2 pl-5">{children}</ol>,
  pre: ({ children }) => (
    <pre className="overflow-x-auto rounded-row border border-border bg-surface p-3 font-mono text-[13px] leading-relaxed">
      <InCodeBlock.Provider value={true}>{children}</InCodeBlock.Provider>
    </pre>
  ),
  code: ({ children }) => <InlineOrBlockCode>{children}</InlineOrBlockCode>,
  table: ({ children }) => (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse">{children}</table>
    </div>
  ),
  th: ({ children }) => (
    <th className="border border-border px-2 py-1 text-left font-medium">
      <Inline>{children}</Inline>
    </th>
  ),
  td: ({ children }) => (
    <td className="border border-border px-2 py-1 align-top">
      <Inline>{children}</Inline>
    </td>
  ),
  hr: () => <hr className="border-border" />,
  img: ({ alt }) => (alt ? <span className="text-muted-foreground">{alt}</span> : null),
};

function InlineOrBlockCode({ children }: { children?: ReactNode }) {
  const inBlock = useContext(InCodeBlock);
  const restored = restoreMarkers(children);
  if (inBlock) return <code>{restored}</code>;
  return <code className="rounded-md bg-veil px-1 font-mono text-[13px]">{restored}</code>;
}

export function AnswerMarkdown({
  text,
  citations,
  activeIndex = null,
  onSelect,
}: {
  text: string;
  citations: Citation[];
  activeIndex?: number | null;
  onSelect: (index: number) => void;
}) {
  const byIndex = new Map(citations.map((citation) => [citation.index, citation]));

  function renderIndex(index: number, key: string) {
    const citation = byIndex.get(index);
    const chip = (
      <CitationChip
        n={index}
        active={activeIndex === index}
        className="mx-0.5"
        onClick={() => onSelect(index)}
      />
    );
    if (!citation) return <span key={key}>{chip}</span>;
    return (
      <Tooltip key={key}>
        <TooltipTrigger asChild>{chip}</TooltipTrigger>
        <TooltipContent>{formatCitationHover(citation)}</TooltipContent>
      </Tooltip>
    );
  }

  return (
    <RenderContext.Provider value={renderIndex}>
      <div className="flex flex-col gap-3">
        <Markdown remarkPlugins={[remarkGfm]} components={components}>
          {shieldCitations(text)}
        </Markdown>
      </div>
    </RenderContext.Provider>
  );
}
