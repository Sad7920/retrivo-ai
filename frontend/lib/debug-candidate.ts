import type {
  AnswerStatus,
  AskDebug,
  Citation,
  DebugCandidate,
  RefusalReason,
  RetrievedSource,
  TokenUsage,
} from "@/lib/api";
import { defaultSortKey, sortCandidates } from "@/lib/debug-sort";
import { formatCitationMeta } from "@/lib/source-format";

export const REFUSAL_EXPLANATIONS: Record<RefusalReason, string> = {
  no_relevant_evidence:
    "The closest passages scored below the relevance threshold, so the model was not asked.",
  model_declined: "The model read the passages and declined, because they do not support an answer.",
  citation_violation: "A draft answer cited passages that did not support its claims, so it was withdrawn.",
  ungrounded_claims: "A check found claims the retrieved passages do not support, so the draft was withdrawn.",
};

const GENERIC_REFUSAL_EXPLANATION =
  "The documents do not contain enough support for an answer.";

export function refusalExplanation(reason: RefusalReason | string | null): string {
  if (reason == null) return GENERIC_REFUSAL_EXPLANATION;
  const known = (Object.keys(REFUSAL_EXPLANATIONS) as RefusalReason[]).find((key) => key === reason);
  return known == null ? GENERIC_REFUSAL_EXPLANATION : REFUSAL_EXPLANATIONS[known];
}

export type Passage = {
  id: string;
  document: string;
  locator: string;
  excerpt: string;
};

export function closestCandidates(debug: AskDebug): DebugCandidate[] {
  if (debug.candidates.length === 0) return [];
  return sortCandidates(debug.candidates, defaultSortKey(debug.candidates), "asc").slice(0, 3);
}

export function candidateToCitation(candidate: DebugCandidate, index = 1000): Citation {
  return {
    index,
    chunk_id: candidate.chunk_id,
    document_id: candidate.document_id,
    document_name: candidate.document_name,
    source_type: candidate.source_type,
    page_start: candidate.page,
    page_end: candidate.page_end,
    heading_path: candidate.heading_path,
    paragraph_start: candidate.paragraph_start,
    paragraph_end: candidate.paragraph_end,
    text: candidate.text,
    source_uri: candidate.source_uri,
    vector_score: candidate.vector_score,
    vector_rank: candidate.vector_rank,
    bm25_score: candidate.bm25_score,
    bm25_rank: candidate.bm25_rank,
    fused_score: candidate.fused_score,
    rerank_score: candidate.rerank_score,
    rerank_rank: candidate.rerank_rank,
  };
}

export function candidatePassage(candidate: DebugCandidate): Passage {
  return {
    id: candidate.chunk_id,
    document: candidate.document_name,
    locator: formatCitationMeta(candidateToCitation(candidate)),
    excerpt: candidate.snippet,
  };
}

export function sourcePassage(source: RetrievedSource): Passage {
  const excerpt = source.text.length > 280 ? `${source.text.slice(0, 280)}…` : source.text;
  return {
    id: source.chunk_id,
    document: source.document_name,
    locator: formatCitationMeta(source),
    excerpt,
  };
}

export function formatScore(value: number | null): string {
  if (value == null) return "—";
  const abs = Math.abs(value);
  if (abs !== 0 && abs < 0.001) return value.toExponential(1);
  return value.toFixed(3);
}

export function formatMilliseconds(value: number): string {
  return `${value} ms`;
}

export function formatTokenUsage(usage: TokenUsage | null): string {
  if (usage == null) return "—";
  return `${usage.prompt_tokens ?? "—"} prompt · ${usage.completion_tokens ?? "—"} completion`;
}

export function formatDebugStatus(status: AnswerStatus, reason: RefusalReason | null): string {
  if (status === "answered") return "Answered";
  return `Refused${reason ? ` · ${reason.replaceAll("_", " ")}` : ""}`;
}

export function candidateLocator(candidate: DebugCandidate): string {
  return formatCitationMeta(candidateToCitation(candidate));
}
