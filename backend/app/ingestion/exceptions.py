"""Errors raised by parsers and the URL fetcher."""


class ParseError(Exception):
    """The source could not be turned into citation-ready blocks.

    The message is stored on the document and shown to the user, so it must be
    readable without a stack trace.
    """


class UnsafeURLError(Exception):
    """The URL is not safe to fetch (scheme, credentials, or private IP)."""
