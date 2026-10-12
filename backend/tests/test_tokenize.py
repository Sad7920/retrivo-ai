"""Tokenizer cases from the M2.1 decision."""

from app.rag.retrieval.tokenize import tokenize


def test_identifier_is_kept_and_split() -> None:
    assert tokenize("useEffect") == ["useeffect", "use", "effect"]
    assert tokenize("getServerSideProps") == [
        "getserversideprops",
        "get",
        "server",
        "side",
        "props",
    ]
    assert tokenize("next.config.js") == ["next.config.js", "next", "config", "js"]
    assert tokenize("--watch") == ["--watch", "watch"]
    assert tokenize("get_server_side_props") == [
        "get_server_side_props",
        "get",
        "server",
        "side",
        "props",
    ]
    assert tokenize("foo-bar") == ["foo-bar", "foo", "bar"]
    assert tokenize("HTTPServer") == ["httpserver", "http", "server"]


def test_stopwords_are_removed_and_text_is_lowercased() -> None:
    assert tokenize("The useEffect Hook") == ["useeffect", "use", "effect", "hook"]
    assert tokenize("toString") == ["tostring", "string"]
    assert tokenize("") == []
    assert tokenize("the and of") == []
