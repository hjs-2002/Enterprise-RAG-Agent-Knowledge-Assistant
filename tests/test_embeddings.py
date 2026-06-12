import numpy as np

from app.config import settings
from app.rag.embeddings import OpenAICompatibleEmbeddingProvider


class _FakeResponse:
    ok = True
    status_code = 200
    text = ""

    def __init__(self, request_body):
        self.request_body = request_body

    def json(self):
        dim = self.request_body["dimensions"]
        return {
            "data": [
                {"index": index, "embedding": [float(index)] * dim}
                for index, _ in enumerate(self.request_body["input"])
            ]
        }


def test_openai_embeddings_are_batched(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    requests_seen = []

    def fake_post(url, headers, json, timeout):
        requests_seen.append(json)
        return _FakeResponse(json)

    monkeypatch.setattr("requests.post", fake_post)
    provider = OpenAICompatibleEmbeddingProvider(
        model="text-embedding-v3",
        dim=8,
        batch_size=10,
    )
    vectors = provider.embed_texts([f"text-{index}" for index in range(23)])

    assert vectors.shape == (23, 8)
    assert [len(request["input"]) for request in requests_seen] == [10, 10, 3]
    assert all(request["dimensions"] == 8 for request in requests_seen)
    assert vectors.dtype == np.float32
