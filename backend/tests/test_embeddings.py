"""Embedder encodes documents plain and queries with the BGE instruction."""

from app.core.config import get_settings
from app.rag.embeddings import Embedder


class _StubModel:
    def __init__(self) -> None:
        self.calls: list[tuple[list[str], dict[str, object]]] = []
        self.device = "cpu"

    def encode(self, texts: list[str], **kwargs: object) -> list[list[float]]:
        self.calls.append((list(texts), kwargs))
        return [[float(index + 1), 0.0] for index, _text in enumerate(texts)]


def test_documents_have_no_prefix_and_queries_do() -> None:
    prefix = get_settings().embedding_query_prefix
    stub = _StubModel()
    embedder = Embedder(model_name="stub", batch_size=4, query_prefix=prefix)
    embedder._model = stub

    documents = embedder.embed_documents(["alpha", "beta"])
    query = embedder.embed_query("rooftop solar")

    assert documents == [[1.0, 0.0], [2.0, 0.0]]
    assert query == [1.0, 0.0]
    assert stub.calls[0][0] == ["alpha", "beta"]
    assert stub.calls[1][0] == [f"{prefix}rooftop solar"]
    assert stub.calls[0][1]["normalize_embeddings"] is True
    assert stub.calls[0][1]["batch_size"] == 4
    assert stub.calls[1][1]["normalize_embeddings"] is True
