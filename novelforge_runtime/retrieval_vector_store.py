"""Local optional embedding provider + rebuildable sidecar vector index.

This module is intentionally *not* an authorization provider. The sidecar index
never stores source text: only content/policy hashes and normalized float32
vectors. Vector search only narrows candidates; the caller must re-authorize
and materialize canonical text through ``retrieval_boundary``. The optional
``model2vec`` dependency is imported lazily and the feature degrades explicitly
when the local model or the index is unavailable.

Memory context layers and writing retrieval are distinct:
- L1 scene_state, L2 POV-filtered events, L3 INIT/Canon: structural context.
- L4 Ledger knowledge/secret/clue/belief/rumor: vector candidates after ACL.
- L5 summaries: deterministic summary context, not indexed here.
- W5 accepted writing sources/notes: supplementary writing retrieval after Source Policy.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

DEFAULT_MODEL_NAME = "blink-int8"
BLINK_REPO = "minishlab/blink-multilingual-64M-int8"

# Writing sources are supplemental W5 retrieval, not memory layer L5.
# L5 remains the deterministic accepted-summary layer in context.py.
RETRIEVAL_LAYER_MAP: dict[str, str] = {
    "scene_draft": "W5",
    "chapter_draft": "W5",
    "freeform_draft": "W5",
    "scene_note": "W5",
}

# Layers that remain deterministic/structural and are never vector candidates.
STRUCTURED_ONLY_LAYERS: tuple[str, ...] = ("L1", "L2", "L3")

# Maximum characters used to build an embedding for one source document.
EMBED_CHAR_LIMIT = 4000


def retrieval_layer_for(source_kind: str, rec_type: Any = None,
                        epistemic_role: Any = None) -> str | None:
    """Resolve the destination context layer for a canonical retrieval source.

    Ledger rows are split exactly as in ContextMixin: knowledge/secret/clue
    and character_belief/rumor belong to L4; other Canon state belongs to L3.
    L3 remains structural and is deliberately not a retrieval candidate.
    Accepted writing text and notes enter the supplemental W5 lane; they are
    not mislabeled as memory-layer L5 summaries.
    """
    if not isinstance(source_kind, str):
        return None
    if source_kind == "ledger":
        if rec_type is None:
            return None
        if rec_type in ("secret", "knowledge", "clue") or epistemic_role in ("character_belief", "rumor"):
            return "L4"
        return "L3"
    return RETRIEVAL_LAYER_MAP.get(source_kind)


def resolve_models_dir() -> Path:
    env_models = os.environ.get("NOVELFORGE_MODELS_DIR", "").strip()
    if env_models:
        return Path(env_models).expanduser()
    env_data = os.environ.get("NOVELFORGE_DATA_DIR", "").strip()
    if env_data:
        return Path(env_data).expanduser() / "models"
    repo_root = Path(__file__).resolve().parent.parent
    if (repo_root / "pyproject.toml").is_file():
        return repo_root / "models"
    return Path.home() / ".novelforge" / "models"


def resolve_vector_index_path() -> Path:
    env_index = os.environ.get("NOVELFORGE_VECTOR_INDEX", "").strip()
    if env_index:
        return Path(env_index).expanduser()
    env_data = os.environ.get("NOVELFORGE_DATA_DIR", "").strip()
    if env_data:
        return Path(env_data).expanduser() / "retrieval_vectors.sqlite"
    repo_root = Path(__file__).resolve().parent.parent
    if (repo_root / "pyproject.toml").is_file():
        return repo_root / "data" / "retrieval_vectors.sqlite"
    return Path.home() / ".novelforge" / "retrieval_vectors.sqlite"


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def policy_digest(policy: Mapping[str, Any]) -> str:
    payload = json.dumps(dict(policy), sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class EmbeddingUnavailable(RuntimeError):
    """Raised when the optional local embedding model is not usable.

    The message is a stable reason code, never raw provider/traceback text.
    """


class LocalEmbeddingProvider:
    """Lazy wrapper around a verified local model2vec StaticModel."""

    def __init__(self, models_dir: Path | str | None = None,
                 model_name: str = DEFAULT_MODEL_NAME):
        self.models_dir = Path(models_dir).expanduser() if models_dir else resolve_models_dir()
        self.model_name = model_name
        self._model = None
        self._revision: str | None = None
        self._model_id: str | None = None

    def _load(self):
        if self._model is not None:
            return self._model
        if self.model_name != DEFAULT_MODEL_NAME:
            raise EmbeddingUnavailable("embedding_model_unsupported")
        try:
            from model2vec import StaticModel  # optional dependency
            from .retrieval_model_verify import verify_model
        except Exception as exc:  # pragma: no cover - import environment dependent
            raise EmbeddingUnavailable("embedding_backend_unavailable") from exc
        path = self.models_dir / self.model_name
        if not path.is_dir():
            raise EmbeddingUnavailable("embedding_model_missing")
        try:
            verified = verify_model(path, BLINK_REPO)
        except Exception as exc:
            raise EmbeddingUnavailable("embedding_model_unverified") from exc
        try:
            self._model = StaticModel.from_pretrained(str(path))
        except Exception as exc:
            raise EmbeddingUnavailable("embedding_model_load_failed") from exc
        self._revision = str(verified.get("revision") or "")
        self._model_id = f"{self.model_name}@{self._revision}"
        return self._model

    @property
    def model_id(self) -> str:
        self._load()
        return self._model_id or self.model_name

    def encode(self, texts: list[str]):
        """Return an L2-normalized float32 matrix (rows = texts)."""
        import numpy as np

        model = self._load()
        items = [str(t)[:EMBED_CHAR_LIMIT] for t in texts]
        if not items:
            raise EmbeddingUnavailable("embedding_empty_batch")
        try:
            vectors = np.asarray(model.encode(items), dtype=np.float32)
        except Exception as exc:
            raise EmbeddingUnavailable("embedding_encode_failed") from exc
        if vectors.ndim != 2 or vectors.shape[0] != len(items):
            raise EmbeddingUnavailable("embedding_invalid_shape")
        if not np.isfinite(vectors).all():
            raise EmbeddingUnavailable("embedding_nonfinite")
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(norms > 0, norms, 1.0)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS retrieval_vectors (
    branch_uid TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    source_uid TEXT NOT NULL,
    layer TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    policy_digest TEXT NOT NULL,
    model_id TEXT NOT NULL,
    dim INTEGER NOT NULL,
    vector BLOB NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (branch_uid, source_kind, source_uid, model_id)
);
CREATE INDEX IF NOT EXISTS idx_retrieval_vectors_branch_model
    ON retrieval_vectors(branch_uid, model_id);
CREATE TABLE IF NOT EXISTS retrieval_vector_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class VectorIndex:
    """SQLite sidecar index (rebuildable derived state, stores no source text)."""

    def __init__(self, path: Path | str):
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA)
            conn.commit()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.path), timeout=5)
        conn.execute("PRAGMA busy_timeout=5000")
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def stored_state(self, branch_uid: str, model_id: str) -> dict[tuple[str, str], tuple[str, str, str]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT source_kind, source_uid, content_hash, policy_digest, layer "
                "FROM retrieval_vectors WHERE branch_uid=? AND model_id=?",
                (branch_uid, model_id)).fetchall()
        return {(r["source_kind"], r["source_uid"]): (r["content_hash"], r["policy_digest"], r["layer"])
                for r in rows}

    def sync(self, branch_uid: str, model_id: str, docs: list[dict[str, Any]],
             provider: LocalEmbeddingProvider, *, max_encode: int | None = None) -> dict[str, int]:
        """Upsert changed vectors and prune stale/unauthorized rows.

        Stale guard: re-embed only when content hash or policy digest changed
        for a given (branch, source, uid, model_id). Docs not in the current
        authorized set are removed so an ACL/policy change cannot leave a
        usable vector behind.
        """
        import numpy as np

        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise ValueError("branch_uid is required")
        if max_encode is not None and (isinstance(max_encode, bool)
                or not isinstance(max_encode, int) or max_encode < 0):
            raise ValueError("max_encode must be a non-negative integer or None")
        existing = self.stored_state(branch_uid, model_id)
        wanted: dict[tuple[str, str], dict[str, Any]] = {}
        for doc in docs:
            key = (str(doc["source_kind"]), str(doc["source_uid"]))
            wanted[key] = doc
        to_encode: list[dict[str, Any]] = []
        relabel: list[dict[str, Any]] = []
        unchanged = 0
        for key, doc in wanted.items():
            prior = existing.get(key)
            if prior is not None and prior[:2] == (doc["content_hash"], doc["policy_digest"]):
                if prior[2] != doc["layer"]:
                    relabel.append(doc)
                else:
                    unchanged += 1
                continue
            to_encode.append(doc)
        # A bounded request may encode only a prefix. Keep the complete
        # wanted set for stale-row pruning and eligibility; later requests can
        # encode the remaining changed docs without deleting their metadata.
        deferred = 0
        if max_encode is not None and len(to_encode) > max_encode:
            deferred = len(to_encode) - max_encode
            to_encode = to_encode[:max_encode]
        vectors = None
        if to_encode:
            vectors = provider.encode([d["text"] for d in to_encode])
        removed = [key for key in existing if key not in wanted]
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            try:
                for key in removed:
                    conn.execute(
                        "DELETE FROM retrieval_vectors WHERE branch_uid=? AND model_id=? "
                        "AND source_kind=? AND source_uid=?",
                        (branch_uid, model_id, key[0], key[1]))
                for doc in relabel:
                    conn.execute(
                        "UPDATE retrieval_vectors SET layer=? WHERE branch_uid=? AND model_id=? "
                        "AND source_kind=? AND source_uid=?",
                        (doc["layer"], branch_uid, model_id, doc["source_kind"], doc["source_uid"]))
                if to_encode and vectors is not None:
                    for idx, doc in enumerate(to_encode):
                        vec = np.asarray(vectors[idx], dtype=np.float32)
                        conn.execute(
                            "INSERT INTO retrieval_vectors(branch_uid,source_kind,source_uid,"
                            "layer,content_hash,policy_digest,model_id,dim,vector,updated_at) "
                            "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(branch_uid,source_kind,"
                            "source_uid,model_id) DO UPDATE SET layer=excluded.layer,"
                            "content_hash=excluded.content_hash,policy_digest=excluded.policy_digest,"
                            "dim=excluded.dim,vector=excluded.vector,updated_at=excluded.updated_at",
                            (branch_uid, doc["source_kind"], doc["source_uid"],
                             doc["layer"], doc["content_hash"], doc["policy_digest"],
                             model_id, int(vec.shape[0]), vec.tobytes(), now))
                conn.execute(
                    "INSERT INTO retrieval_vector_meta(key,value) VALUES(?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (f"model_updated:{model_id}", now))
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        return {"indexed": len(wanted), "encoded": len(to_encode),
                "deferred": deferred, "relabelled": len(relabel),
                "unchanged": unchanged, "removed": len(removed)}

    def search(self, branch_uid: str, model_id: str, query_vector,
               *, eligible: Mapping[tuple[str, str], tuple[str, str]],
               limit: int = 10) -> list[dict[str, Any]]:
        """Rank only eligible keys whose stored hash matches the current one."""
        import numpy as np

        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be a positive integer")
        if not eligible:
            return []
        q = np.asarray(query_vector, dtype=np.float32).ravel()
        qn = float(np.linalg.norm(q))
        if not np.isfinite(qn):
            raise ValueError("nonfinite query vector")
        if qn > 0:
            q = q / qn
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT source_kind, source_uid, layer, content_hash, policy_digest, dim, vector "
                "FROM retrieval_vectors WHERE branch_uid=? AND model_id=?",
                (branch_uid, model_id)).fetchall()
        valid_vectors = []
        valid_rows = []
        for row in rows:
            key = (row["source_kind"], row["source_uid"])
            expected = eligible.get(key)
            if expected is None:
                continue
            if str(row["content_hash"]) != expected[0] or str(row["policy_digest"]) != expected[1]:
                continue
            if int(row["dim"]) != int(q.shape[0]):
                continue
            vec = np.frombuffer(row["vector"], dtype=np.float32)
            if vec.shape[0] != q.shape[0] or not np.isfinite(vec).all():
                continue
            valid_vectors.append(vec)
            valid_rows.append(row)
        scored: list[tuple[float, str, str, str]] = []
        if valid_vectors:
            matrix = np.vstack(valid_vectors)
            scores = matrix @ q if qn > 0 else np.zeros(len(valid_rows), dtype=np.float32)
            for score, row in zip(scores, valid_rows):
                value = float(score)
                if np.isfinite(value):
                    scored.append((value, row["source_kind"], row["source_uid"], row["layer"]))
        scored.sort(key=lambda item: (-item[0], item[1], item[2]))
        return [{"source_kind": kind, "source_uid": uid, "layer": layer, "score": score}
                for score, kind, uid, layer in scored[:limit]]

    def stats(self, branch_uid: str | None = None) -> dict[str, Any]:
        with self._connect() as conn:
            if branch_uid:
                rows = conn.execute(
                    "SELECT layer, COUNT(*) AS n FROM retrieval_vectors WHERE branch_uid=? "
                    "GROUP BY layer", (branch_uid,)).fetchall()
            else:
                rows = conn.execute(
                    "SELECT layer, COUNT(*) AS n FROM retrieval_vectors GROUP BY layer").fetchall()
        return {"by_layer": {r["layer"]: int(r["n"]) for r in rows},
                "total": sum(int(r["n"]) for r in rows)}

    def clear_branch(self, branch_uid: str) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM retrieval_vectors WHERE branch_uid=?", (branch_uid,))
            conn.commit()
            return int(cur.rowcount or 0)
