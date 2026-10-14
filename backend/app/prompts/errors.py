"""Prompt catalog failures. The message is safe to show at startup."""


class PromptError(Exception):
    """A prompt file, the manifest, or a render call cannot be used."""
