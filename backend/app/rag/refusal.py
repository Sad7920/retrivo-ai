"""Cheap-first refusal checks. No database and no model calls.

The retrieval gate and the citation check are pure. The grounding check's
JSON parser is pure; the model call stays in the ask service. A parse failure
there fails open.
"""

from __future__ import annotations

import enum
import json
import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.rag.prompts import REFUSAL_MESSAGE, SENTINEL

# Shown with a refusal so the user can inspect the passages that missed.
CLOSEST_LIMIT = 3
CLOSEST_LABEL = "related but insufficient"

# Whole-sentence lead-ins. A sentence that also states a fact is not listed,
# so "However, the rebate is 2400 dollars [1]." stays a factual sentence.
_TRANSITIONS = frozenset(
    {
        "however",
        "additionally",
        "furthermore",
        "moreover",
        "overall",
        "in summary",
        "in conclusion",
        "in short",
        "to summarize",
        "that said",
        "on the other hand",
        "note that",
        "for context",
        "here is what the documents say",
        "here is what i found",
        "the following",
    }
)

_FENCE_BLOCK = re.compile(r"```.*?```", re.DOTALL)
_HEADING = re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+\S")
_LEADING_LIST = re.compile(r"^(?:[-*+]|\d+[.)])\s+")
_MARKER = re.compile(r"\[(\d+)\]")
_CODE_PLACEHOLDER = re.compile(r"^@@CODE(\d+)@@$")
_LIST_ONLY = re.compile(r"[-*+]|\d+")

# Tokens whose period is not the end of a sentence. Compared without the
# boundary period, lowercased. Dotted degrees stay here because "Ph" is not
# a one-letter initial.
_ABBREVIATIONS = frozenset(
    {
        "mr",
        "mrs",
        "ms",
        "dr",
        "prof",
        "jr",
        "sr",
        "st",
        "inc",
        "ltd",
        "co",
        "corp",
        "jan",
        "feb",
        "mar",
        "apr",
        "jun",
        "jul",
        "aug",
        "sep",
        "sept",
        "oct",
        "nov",
        "dec",
        "etc",
        "vs",
        "vol",
        "fig",
        "no",
        "al",
        "ph",
        "b.s",
        "m.s",
        "b.a",
        "m.a",
        "b.e",
        "m.e",
        "ph.d",
        "m.b.a",
        "b.tech",
        "m.tech",
        "j.d",
        "m.d",
        "d.phil",
        "u.s",
        "u.k",
        "u.s.a",
        "e.u",
    }
)


class CitationPolicy(enum.StrEnum):
    STRIP = "strip"
    REFUSE = "refuse"


class AnswerStatus(enum.StrEnum):
    ANSWERED = "answered"
    REFUSED = "refused"


class RefusalReason(enum.StrEnum):
    NO_RELEVANT_EVIDENCE = "no_relevant_evidence"
    MODEL_DECLINED = "model_declined"
    CITATION_VIOLATION = "citation_violation"
    UNGROUNDED_CLAIMS = "ungrounded_claims"


class RankedHit(Protocol):
    rerank_score: float | None


@dataclass(frozen=True)
class ReviewedAnswer:
    """What to store after the sentinel and citation checks, before grounding."""

    answer: str
    cited_indexes: list[int]
    status: AnswerStatus
    refusal_reason: RefusalReason | None


@dataclass(frozen=True)
class CitationReview:
    factual_count: int
    uncited_count: int
    share: float
    triggered: bool
    kept: str
    cited_indexes: list[int]


class GroundingVerdict(BaseModel):
    """Grounding-check JSON. ``parse_grounding`` returns None when this shape is absent."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    supported: bool
    unsupported_claims: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class ThresholdSample:
    question: str
    answerable: bool
    score: float


def retrieval_gate_reason(hits: Sequence[RankedHit], min_score: float) -> RefusalReason | None:
    """Refuse before the answer model when nothing relevant was retrieved.

    ``min_score`` is compared to the top chunk's re-rank sigmoid. A hit list
    that was not re-ranked has no sigmoid, so only an empty list refuses.
    """
    if not hits:
        return RefusalReason.NO_RELEVANT_EVIDENCE
    score = hits[0].rerank_score
    if score is None:
        return None
    if score < min_score:
        return RefusalReason.NO_RELEVANT_EVIDENCE
    return None


def review_generation(
    text: str,
    valid: set[int],
    *,
    max_share: float,
    policy: CitationPolicy,
) -> ReviewedAnswer:
    """Apply the sentinel and the citation rule to marker-cleaned model text.

    A blank completion is ``model_declined``: the model produced no answer.
    ``policy`` applies only when the uncited share is above ``max_share``.
    Stripping that leaves no cited factual sentence refuses instead.
    """
    if not text.strip() or _is_sentinel(text):
        return refused_answer(RefusalReason.MODEL_DECLINED)
    review = assess_citations(text, valid, max_share=max_share)
    if not review.triggered:
        return ReviewedAnswer(
            answer=text.strip(),
            cited_indexes=review.cited_indexes,
            status=AnswerStatus.ANSWERED,
            refusal_reason=None,
        )
    if policy == CitationPolicy.STRIP and review.kept.strip() and review.cited_indexes:
        return ReviewedAnswer(
            answer=review.kept.strip(),
            cited_indexes=review.cited_indexes,
            status=AnswerStatus.ANSWERED,
            refusal_reason=None,
        )
    return refused_answer(RefusalReason.CITATION_VIOLATION)


def assess_citations(text: str, valid: set[int], *, max_share: float) -> CitationReview:
    """Share of factual sentences that lack a valid ``[n]``.

    Headings, transition lines, and fenced code are not factual. An answer
    with no factual sentences has share 1 and is triggered: there is nothing
    cited to keep.
    """
    factual = _factual_sentences(text)
    uncited = [sentence for sentence in factual if not _has_valid_citation(sentence, valid)]
    factual_count = len(factual)
    uncited_count = len(uncited)
    share = 1.0 if factual_count == 0 else uncited_count / factual_count
    triggered = factual_count == 0 or share > max_share
    kept = strip_uncited(text, valid) if triggered else text.strip()
    return CitationReview(
        factual_count=factual_count,
        uncited_count=uncited_count,
        share=share,
        triggered=triggered,
        kept=kept,
        cited_indexes=_cited_indexes(" ".join(_factual_sentences(kept)), valid),
    )


def strip_uncited(text: str, valid: set[int]) -> str:
    """Drop factual sentences that have no valid citation. Keep the rest."""
    masked, blocks = _mask_fences(text)
    kept_lines: list[str] = []
    for line in masked.splitlines():
        stripped = line.strip()
        if not stripped:
            kept_lines.append("")
            continue
        if _HEADING.match(line) or _CODE_PLACEHOLDER.match(stripped):
            kept_lines.append(stripped)
            continue
        body = _LEADING_LIST.sub("", stripped).strip()
        prefix = stripped[: len(stripped) - len(body)] if body and stripped.endswith(body) else ""
        kept = [
            sentence
            for sentence in _split_sentences(body)
            if _is_ignored_sentence(sentence) or _has_valid_citation(sentence, valid)
        ]
        if not kept:
            continue
        kept_lines.append(f"{prefix}{' '.join(kept)}".rstrip())
    rebuilt = "\n".join(kept_lines).strip()
    rebuilt = re.sub(r"\n{3,}", "\n\n", rebuilt)
    for index, block in enumerate(blocks):
        rebuilt = rebuilt.replace(f"@@CODE{index}@@", block)
    return rebuilt.strip()


def parse_grounding(text: str) -> GroundingVerdict | None:
    """Parse ``{supported, unsupported_claims}``. ``None`` means fail open.

    Accepts a fenced block or a JSON object with surrounding prose. ``supported``
    must be a boolean. Claim strings are optional and default to an empty list.
    """
    raw = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", raw, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        raw = fenced.group(1).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        payload = json.loads(raw[start : end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    supported = payload.get("supported")
    if not isinstance(supported, bool):
        return None
    claims = payload.get("unsupported_claims", [])
    if not isinstance(claims, list) or not all(isinstance(item, str) for item in claims):
        return None
    return GroundingVerdict(supported=supported, unsupported_claims=list(claims))


def suggest_threshold(samples: list[ThresholdSample]) -> float | None:
    """A sigmoid cutoff that separates answerable questions from the rest.

    When every answerable score is above every unanswerable score, the
    suggestion is the midpoint of that gap. Otherwise it is the cutoff with
    the best accuracy, and the higher cutoff wins a tie.
    """
    answerable = [sample.score for sample in samples if sample.answerable]
    unanswerable = [sample.score for sample in samples if not sample.answerable]
    if not answerable or not unanswerable:
        return None
    if min(answerable) > max(unanswerable):
        return (min(answerable) + max(unanswerable)) / 2
    scores = sorted({sample.score for sample in samples})
    thresholds = [0.0]
    for left, right in zip(scores, scores[1:], strict=False):
        thresholds.append((left + right) / 2)
    thresholds.append(1.0)
    best_threshold = thresholds[0]
    best_correct = -1
    for threshold in thresholds:
        correct = sum((sample.score >= threshold) == sample.answerable for sample in samples)
        if correct > best_correct or (correct == best_correct and threshold > best_threshold):
            best_correct = correct
            best_threshold = threshold
    return best_threshold


def format_threshold_report(samples: list[ThresholdSample]) -> str:
    """Distributions plus the suggested ``REFUSAL_MIN_SCORE``."""
    answerable = [sample.score for sample in samples if sample.answerable]
    unanswerable = [sample.score for sample in samples if not sample.answerable]
    lines = [
        f"questions {len(samples)}",
        f"answerable    {_distribution(answerable)}",
        f"unanswerable  {_distribution(unanswerable)}",
    ]
    suggested = suggest_threshold(samples)
    if suggested is None:
        lines.append("suggested_threshold  (need both answerable and unanswerable scores)")
    else:
        lines.append(f"suggested_threshold  {suggested:.3f}")
    lines.append(
        "A top re-rank sigmoid below the suggested threshold refuses before the model is called."
    )
    return "\n".join(lines)


def refused_answer(reason: RefusalReason) -> ReviewedAnswer:
    """The one refusal sentence, with no citations. JSON and SSE both store this."""
    return ReviewedAnswer(
        answer=REFUSAL_MESSAGE,
        cited_indexes=[],
        status=AnswerStatus.REFUSED,
        refusal_reason=reason,
    )


def _is_sentinel(text: str) -> bool:
    stripped = text.strip()
    if len(stripped) >= 2 and stripped[0] == stripped[-1] and stripped[0] in {'"', "'", "`"}:
        stripped = stripped[1:-1].strip()
    if stripped.endswith("."):
        stripped = stripped[:-1].rstrip()
    return stripped == SENTINEL


def _factual_sentences(text: str) -> list[str]:
    masked, _blocks = _mask_fences(text)
    sentences: list[str] = []
    for line in masked.splitlines():
        stripped = line.strip()
        if not stripped or _HEADING.match(line) or _CODE_PLACEHOLDER.match(stripped):
            continue
        body = _LEADING_LIST.sub("", stripped).strip()
        for sentence in _split_sentences(body):
            if _is_ignored_sentence(sentence):
                continue
            sentences.append(sentence)
    return sentences


def _split_sentences(text: str) -> list[str]:
    """Split on sentence punctuation followed by a space.

    A period stays inside the sentence when it belongs to an abbreviation, a
    one-letter initial, or a decimal, and when the next word starts with a
    lowercase letter. ``!`` and ``?`` still split.
    """
    parts: list[str] = []
    start = 0
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char in ".!?" and index + 1 < length and text[index + 1].isspace():
            nxt = index + 1
            while nxt < length and text[nxt].isspace():
                nxt += 1
            if char == "." and _period_stays(text, index, nxt):
                index += 1
                continue
            piece = text[start : index + 1].strip()
            if piece:
                parts.append(piece)
            start = nxt
            index = nxt
            continue
        index += 1
    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _period_stays(text: str, index: int, nxt: int) -> bool:
    """True when the period at ``index`` should not start a new sentence."""
    if nxt >= len(text) or not text[nxt].isupper():
        return True
    if index > 0 and text[index - 1].isdigit() and text[nxt].isdigit():
        return True
    token = _token_before(text, index)
    if token.lower() in _ABBREVIATIONS:
        return True
    parts = [part for part in token.split(".") if part]
    return bool(parts) and all(len(part) == 1 and part.isalpha() for part in parts)


def _token_before(text: str, index: int) -> str:
    start = index
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    return text[start:index]


def _is_ignored_sentence(sentence: str) -> bool:
    phrase = _normalize_phrase(sentence)
    if not phrase:
        return True
    if phrase in _TRANSITIONS:
        return True
    return _LIST_ONLY.fullmatch(phrase) is not None


def _normalize_phrase(sentence: str) -> str:
    bare = _MARKER.sub("", sentence).strip().lower()
    bare = bare.strip(" \t\"'`*_-:;,.")
    return re.sub(r"\s+", " ", bare).strip()


def _has_valid_citation(sentence: str, valid: set[int]) -> bool:
    return any(int(number) in valid for number in _MARKER.findall(sentence))


def _cited_indexes(text: str, valid: set[int]) -> list[int]:
    found: list[int] = []
    seen: set[int] = set()
    for number in _MARKER.findall(text):
        index = int(number)
        if index in valid and index not in seen:
            seen.add(index)
            found.append(index)
    return found


def _mask_fences(text: str) -> tuple[str, list[str]]:
    blocks: list[str] = []

    def hold(match: re.Match[str]) -> str:
        blocks.append(match.group(0))
        return f"\n@@CODE{len(blocks) - 1}@@\n"

    masked = _FENCE_BLOCK.sub(hold, text)
    if "```" in masked:
        start = masked.index("```")
        blocks.append(masked[start:])
        masked = f"{masked[:start]}\n@@CODE{len(blocks) - 1}@@\n"
    return masked, blocks


def _distribution(values: list[float]) -> str:
    if not values:
        return "n=0"
    ordered = sorted(values)
    return (
        f"n={len(ordered)} min={ordered[0]:.3f} "
        f"p50={statistics.median(ordered):.3f} max={ordered[-1]:.3f}"
    )
