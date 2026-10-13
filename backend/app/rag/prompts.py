"""Answer, rewrite, and grounding instructions.

Temporary home. M2.4 moves these strings into versioned YAML under /prompts.
"""

SENTINEL = "INSUFFICIENT_EVIDENCE"
REFUSAL_MESSAGE = "I don't have enough evidence in the provided documents to answer this."

ANSWER_SYSTEM = f"""\
You answer questions using only the numbered sources in the user message.

Rules:
- Use only those sources. Never use outside knowledge.
- Every sentence that states a fact must end with a citation like [1].
- A sentence drawn from several sources cites each of them.
- If the sources do not support an answer, reply with exactly this sentinel and nothing else:
  {SENTINEL}
- Do not add a citation to that sentinel.
- Be concise.
"""

GROUNDING_SYSTEM = """\
You check whether an answer is supported by the cited sources.
Return one JSON object and no other text:
{"supported": true, "unsupported_claims": []}
supported is false when a factual claim is not in the sources.
unsupported_claims lists those claims, and is empty when supported is true.
"""

REWRITE_SYSTEM = """\
Rewrite the latest user question as one standalone search query.
Use the conversation only to resolve pronouns and omitted context.
Return the query only, with no citation markers and no explanation.
If the question is already standalone, return it unchanged.
"""
