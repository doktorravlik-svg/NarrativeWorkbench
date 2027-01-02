"""Offline, experimental dense/sparse ranking. Never an authorization provider."""
from collections.abc import Mapping
from pathlib import Path
from time import perf_counter

BLINK_REPO = "minishlab/blink-multilingual-64M-int8"
SHIMMER_REPO = "minishlab/shimmer-multilingual"


def rank_scores(scores: Mapping[str, float], eligible_ids: set[str], *, limit: int) -> list[str]:
    """Filter before truncation; ties use stable document identity."""
    import math
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise ValueError("limit must be a nonnegative integer")
    visible = []
    for uid in sorted(set(scores) & eligible_ids):
        score = float(scores[uid])
        if not math.isfinite(score):
            raise ValueError("nonfinite retrieval score")
        visible.append((uid, score))
    return [uid for uid, _ in sorted(visible, key=lambda item: (-item[1], item[0]))[:limit]]


class OfflineModelRanker:
    """Synthetic/offline experiment only. Host must reauthorize at materialization."""

    def __init__(self, documents: Mapping[str, str], dense, sparse):
        import numpy as np
        self.ids = sorted(documents)
        if not self.ids:
            raise ValueError("empty corpus")
        self.dense, self.sparse = dense, sparse
        texts = [documents[uid] for uid in self.ids]
        vectors = np.asarray(dense.encode(texts), dtype=np.float32)
        if vectors.ndim != 2 or vectors.shape[0] != len(self.ids) or not np.isfinite(vectors).all():
            raise ValueError("invalid dense document embeddings")
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        self.vectors = vectors / np.where(norms > 0, norms, 1)
        self.sparse_docs = sparse.encode_document(texts)
        if self.sparse_docs.shape[0] != len(self.ids) or not np.isfinite(self.sparse_docs.data).all():
            raise ValueError("invalid sparse document embeddings")

    @classmethod
    def from_verified(cls, documents, root: Path):
        from novelforge_runtime.retrieval_model_verify import verify_model
        from model2vec import StaticModel
        from model2vec.sparse import SparseStaticModel
        dense_path, sparse_path = root / "blink-int8", root / "shimmer"
        verify_model(dense_path, BLINK_REPO)
        verify_model(sparse_path, SHIMMER_REPO)
        return cls(documents, StaticModel.from_pretrained(str(dense_path)),
                   SparseStaticModel.from_pretrained(str(sparse_path)))

    def search(self, text: str, eligible_ids: set[str], *, limit: int) -> dict[str, list[str]]:
        return self.search_timed(text, eligible_ids, limit=limit)[0]

    def search_timed(self, text: str, eligible_ids: set[str], *, limit: int):
        import numpy as np
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ValueError("invalid limit")
        if not isinstance(text, str):
            raise ValueError("query must be text")
        indices = [i for i, uid in enumerate(self.ids) if uid in eligible_ids]
        if not indices or not text.strip() or not limit:
            return {"blink": [], "shimmer": []}, {"blink": 0.0, "shimmer": 0.0}
        started = perf_counter()
        q = np.asarray(self.dense.encode([text]), dtype=np.float32)
        if q.shape != (1, self.vectors.shape[1]) or not np.isfinite(q).all():
            raise ValueError("invalid dense query embedding")
        norm = float(np.linalg.norm(q))
        dense_scores = self.vectors[indices] @ (q[0] / (norm or 1))
        dense_ms = (perf_counter() - started) * 1000
        started = perf_counter()
        sparse_q = self.sparse.encode_query([text])
        if sparse_q.shape != (1, self.sparse_docs.shape[1]) or not np.isfinite(sparse_q.data).all():
            raise ValueError("invalid sparse query embedding")
        sparse_scores = (sparse_q @ self.sparse_docs[indices].T).toarray().ravel()
        # Zero-score sparse documents are not matches; dense zero scores remain
        # valid for cosine ranking and are deterministic.
        dense_map = {self.ids[i]: float(s) for i, s in zip(indices, dense_scores)} if norm else {}
        sparse_map = {self.ids[i]: float(s) for i, s in zip(indices, sparse_scores) if s > 0}
        result = {"blink": rank_scores(dense_map, eligible_ids, limit=limit),
                  "shimmer": rank_scores(sparse_map, eligible_ids, limit=limit)}
        return result, {"blink": dense_ms, "shimmer": (perf_counter() - started) * 1000}
