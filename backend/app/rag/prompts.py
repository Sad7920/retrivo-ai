"""Fixed refusal copy.

The answer prompt in /prompts tells the model to emit SENTINEL. Refusal checks
compare against this same word, and store REFUSAL_MESSAGE instead.
"""

SENTINEL = "INSUFFICIENT_EVIDENCE"
REFUSAL_MESSAGE = "I don't have enough evidence in the provided documents to answer this."
