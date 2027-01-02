"""Vector channel, memory-vs-writing layer mapping and ACL fail-closed tests."""
import hashlib
import os
import tempfile
import unittest

from novelforge_adapter import Adapter
from novelforge_adapter.placement_backfill import initialize_branch_placements
from novelforge_runtime.retrieval_orchestrator import preview_retrieval
from novelforge_runtime.retrieval_vector_store import (
    EmbeddingUnavailable,
    STRUCTURED_ONLY_LAYERS,
    VectorIndex,
    retrieval_layer_for,
)

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}
DIM = 64


class FakeProvider:
    """Deterministic bag-of-words encoder (tests only, no model2vec needed)."""

    model_id = "fake-embed@test"

    def encode(self, texts):
        import numpy as np
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        for i, text in enumerate(texts):
            for token in str(text).casefold().split():
                token = token.strip(".,!?;:()[]{}\"'")
                if not token:
                    continue
                idx = int(hashlib.sha256(token.encode("utf-8")).hexdigest(), 16) % DIM
                out[i, idx] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms > 0, norms, 1.0)


class UnavailableProvider:
    model_id = "missing@none"

    def encode(self, texts):
        raise EmbeddingUnavailable("embedding_model_missing")


def _seed_branch(adapter):
    adapter.ensure_branch("b1", "story-1", "chat-1")
    adapter.db.conn.execute(
        "INSERT INTO ledger (record_uid,branch_uid,rec_type,field_path,scope,"
        "assertion_status,lifecycle_state,now_value,known_by,visibility,epistemic_role,"
        "record_version,idempotency_key,cause,certainty,content_hash) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("r1", "b1", "fact", "f1", "mutable", "active", "active",
         "lantern in the fog", "hero", "character", "character_belief", 1,
         "r1", "test", "certain", "hash-1"),
    )
    adapter.db.conn.commit()


class VectorLayerMappingTests(unittest.TestCase):
    def test_layer_mapping(self):
        # Ledger is ambiguous without its record classification: Canon is L3,
        # while knowledge/secret/clue/belief/rumor records are L4.
        self.assertIsNone(retrieval_layer_for("ledger"))
        self.assertEqual(retrieval_layer_for("ledger", "secret", "unspecified"), "L4")
        self.assertEqual(retrieval_layer_for("ledger", "fact", "character_belief"), "L4")
        self.assertEqual(retrieval_layer_for("ledger", "character", "unspecified"), "L3")
        # L5 is the summary layer; retrieved writing sources use the separate W5 lane.
        for kind in ("scene_draft", "chapter_draft", "freeform_draft", "scene_note"):
            self.assertEqual(retrieval_layer_for(kind), "W5")
        self.assertIsNone(retrieval_layer_for("scene_state"))
        self.assertEqual(set(STRUCTURED_ONLY_LAYERS), {"L1", "L2", "L3"})


class VectorChannelTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.index = VectorIndex(os.path.join(self._tmp.name, "vectors.sqlite"))
        self.a = Adapter(":memory:", REGISTRY)
        _seed_branch(self.a)

    def tearDown(self):
        self.a.close()
        self._tmp.cleanup()

    def test_semantic_channel_indexes_authorized_ledger_with_layer(self):
        r = preview_retrieval(
            self.a, branch_uid="b1", query="lantern fog", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertEqual(r["effective_mode"], "semantic")
        self.assertFalse(r["degraded"])
        self.assertEqual(len(r["results"]), 1)
        item = r["results"][0]
        self.assertEqual(item["source_kind"], "ledger")
        self.assertEqual(item["layer"], "L4")
        self.assertEqual(item["channels"], ["vector"])
        self.assertGreaterEqual(self.index.stats("b1")["total"], 1)

    def test_canon_ledger_rows_are_not_vectorized_or_returned_as_l4(self):
        self.a.db.conn.execute(
            "INSERT INTO ledger (record_uid,branch_uid,rec_type,field_path,scope,"
            "assertion_status,lifecycle_state,now_value,known_by,visibility,epistemic_role,"
            "record_version,idempotency_key,cause,certainty,content_hash) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("canon1", "b1", "character", "hero.description", "mutable", "active", "active",
             "obsidian crown in the citadel", "hero", "character", "unspecified", 1,
             "canon1", "test", "certain", "canon-hash"),
        )
        self.a.db.conn.commit()
        lexical = preview_retrieval(
            self.a, branch_uid="b1", query="obsidian crown", mode="lexical", pov_char="hero")
        self.assertFalse(any(x["source_uid"] == "canon1" for x in lexical["results"]))
        semantic = preview_retrieval(
            self.a, branch_uid="b1", query="obsidian crown", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertFalse(any(x["source_uid"] == "canon1" for x in semantic["results"]))
        with self.index._connect() as conn:
            indexed = conn.execute(
                "SELECT source_uid FROM retrieval_vectors").fetchall()
        self.assertFalse(any(row["source_uid"] == "canon1" for row in indexed))

    def test_index_stores_no_source_text(self):
        preview_retrieval(
            self.a, branch_uid="b1", query="lantern fog", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        with open(self.index.path, "rb") as fh:
            raw = fh.read()
        self.assertNotIn(b"lantern in the fog", raw)

    def test_pov_revocation_removes_vector_result(self):
        first = preview_retrieval(
            self.a, branch_uid="b1", query="lantern fog", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertEqual(len(first["results"]), 1)
        # Revoke hero's visibility: the vector row still exists on disk until
        # the next sync, but retrieval must return nothing for the new scope.
        self.a.db.conn.execute(
            "UPDATE ledger SET known_by=? WHERE record_uid='r1'", ("someone_else",))
        self.a.db.conn.commit()
        second = preview_retrieval(
            self.a, branch_uid="b1", query="lantern fog", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertEqual(second["results"], [])
        self.assertEqual(self.index.stats("b1")["total"], 0)

    def test_unavailable_provider_degrades_explicitly(self):
        r = preview_retrieval(
            self.a, branch_uid="b1", query="lantern", mode="hybrid",
            pov_char="hero", vector_provider=UnavailableProvider(), vector_index=self.index)
        self.assertTrue(r["degraded"])
        self.assertEqual(r["degraded_reason"], "vector_store_unavailable")
        self.assertEqual(r["effective_mode"], "lexical_degraded")
        self.assertTrue(r["results"])

    def test_search_batches_valid_vectors_into_one_matrix(self):
        import numpy as np
        from unittest.mock import patch
        provider = FakeProvider()
        docs = [
            {"source_kind": "ledger", "source_uid": "a", "layer": "L4",
             "text": "lantern fog", "content_hash": "hash-a", "policy_digest": "policy-a"},
            {"source_kind": "ledger", "source_uid": "b", "layer": "L4",
             "text": "silver key", "content_hash": "hash-b", "policy_digest": "policy-b"},
        ]
        self.index.sync("b1", provider.model_id, docs, provider)
        eligible = {
            ("ledger", "a"): ("hash-a", "policy-a"),
            ("ledger", "b"): ("hash-b", "policy-b"),
        }
        with patch("numpy.vstack", wraps=np.vstack) as stack:
            hits = self.index.search("b1", provider.model_id,
                provider.encode(["lantern fog"])[0], eligible=eligible, limit=5)
        self.assertEqual(len(hits), 2)
        self.assertEqual(hits[0]["source_uid"], "a")
        self.assertEqual(stack.call_count, 1)

    def test_search_rejects_tampered_content_hash(self):
        preview_retrieval(
            self.a, branch_uid="b1", query="lantern fog", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        with self.index._connect() as conn:
            conn.execute("UPDATE retrieval_vectors SET content_hash='tampered'")
            conn.commit()
        eligible = {("ledger", "r1"): ("x", "y")}
        hits = self.index.search(
            "b1", FakeProvider.model_id,
            FakeProvider().encode(["lantern"])[0], eligible=eligible, limit=5)
        self.assertEqual(hits, [])


    def test_sidecar_uses_wal_and_busy_timeout(self):
        with self.index._connect() as conn:
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0].lower(), "wal")
            self.assertEqual(conn.execute("PRAGMA busy_timeout").fetchone()[0], 5000)

    def test_sync_bounds_embedding_work_without_pruning_deferred_eligible_docs(self):
        class CountingProvider(FakeProvider):
            def __init__(self):
                self.calls = []

            def encode(self, texts):
                self.calls.append(list(texts))
                return super().encode(texts)

        provider = CountingProvider()
        docs = [{
            "source_kind": "ledger", "source_uid": f"r{i}", "layer": "L4",
            "text": f"secret fragment {i}", "content_hash": f"hash-{i}",
            "policy_digest": f"policy-{i}",
        } for i in range(41)]
        first = self.index.sync("b1", provider.model_id, docs, provider, max_encode=16)
        self.assertEqual(first["encoded"], 16)
        self.assertEqual(first["deferred"], 25)
        self.assertEqual(len(provider.calls[0]), 16)
        self.assertEqual(self.index.stats("b1")["total"], 16)

        # A later request advances to the next changed prefix. The full wanted
        # set is retained, so earlier vectors are not deleted as "not wanted".
        second = self.index.sync("b1", provider.model_id, docs, provider, max_encode=16)
        self.assertEqual(second["encoded"], 16)
        self.assertEqual(second["deferred"], 9)
        self.assertEqual(self.index.stats("b1")["total"], 32)

        third = self.index.sync("b1", provider.model_id, docs, provider, max_encode=16)
        self.assertEqual(third["encoded"], 9)
        self.assertEqual(third["deferred"], 0)
        self.assertEqual(self.index.stats("b1")["total"], 41)

    def test_partial_sync_still_prunes_sources_outside_current_eligible_set(self):
        provider = FakeProvider()
        old = [{
            "source_kind": "ledger", "source_uid": "revoked", "layer": "L4",
            "text": "old restricted fragment", "content_hash": "old-hash",
            "policy_digest": "old-policy",
        }]
        self.index.sync("b1", provider.model_id, old, provider)
        current = [{
            "source_kind": "ledger", "source_uid": f"r{i}", "layer": "L4",
            "text": f"eligible fragment {i}", "content_hash": f"hash-{i}",
            "policy_digest": f"policy-{i}",
        } for i in range(20)]
        result = self.index.sync("b1", provider.model_id, current, provider, max_encode=4)
        self.assertEqual(result["removed"], 1)
        with self.index._connect() as conn:
            rows = conn.execute("SELECT source_uid FROM retrieval_vectors").fetchall()
        self.assertNotIn("revoked", {row["source_uid"] for row in rows})
        self.assertEqual(len(rows), 4)


class VectorWritingPolicyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.index = VectorIndex(os.path.join(self._tmp.name, "vectors.sqlite"))
        self.a = Adapter(":memory:", REGISTRY)
        adapter = self.a
        adapter.ensure_branch("main", "story", "chat-main")
        db = adapter.db.conn
        db.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                   ("p1", "story", "Project", "", "{}", 1, 1))
        db.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                   ("b1", "p1", None, "Book", 0, "planned", "{}", 1, 1))
        db.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("ch1", "b1", None, 1, 0, "Chapter", "planned",
                    None, None, None, "{}", 1, 1))
        db.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("sc1", "ch1", 1, 0, "Scene", "planned",
                    None, None, None, "{}", 1, 1))
        initialize_branch_placements(adapter.db, "main")
        db.commit()
        scene = adapter.create_draft(
            "main", "scene", "sc1", "Accepted silver key scene.",
            adapter.get_state_version("main"))
        adapter.accept_draft("main", "scene", "sc1", scene["draft_uid"],
                             adapter.get_state_version("main"))
        self.draft_uid = scene["draft_uid"]
        policy = adapter.inspect_source_policy("main", "scene_draft", self.draft_uid)
        adapter.set_source_policy(
            "main", "scene_draft", self.draft_uid, visibility="character",
            epistemic_role="character_belief", known_by=["hero"], actor="test",
            expected_revision=0, expected_source_hash=policy["source_hash"])

    def tearDown(self):
        self.a.close()
        self._tmp.cleanup()

    def test_accepted_draft_indexed_in_w5_not_memory_l5(self):
        r = preview_retrieval(
            self.a, branch_uid="main", query="silver key", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertFalse(r["degraded"])
        kinds = [(x["source_kind"], x["layer"]) for x in r["results"]]
        self.assertIn(("scene_draft", "W5"), kinds)

    def test_existing_vector_layer_metadata_is_relabelled_without_reembedding(self):
        first = preview_retrieval(
            self.a, branch_uid="main", query="silver key", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertTrue(any(x["layer"] == "W5" for x in first["results"]))
        with self.index._connect() as conn:
            conn.execute("UPDATE retrieval_vectors SET layer='L5'")
            conn.commit()
        second = preview_retrieval(
            self.a, branch_uid="main", query="silver key", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertTrue(any(x["layer"] == "W5" for x in second["results"]))
        with self.index._connect() as conn:
            layers = [row["layer"] for row in conn.execute(
                "SELECT layer FROM retrieval_vectors").fetchall()]
        self.assertTrue(layers)
        self.assertEqual(set(layers), {"W5"})

    def test_vector_sidecar_layer_label_is_not_authoritative(self):
        from unittest.mock import patch
        with patch.object(self.index, "search", return_value=[{
            "source_kind": "scene_draft", "source_uid": self.draft_uid,
            "layer": "L5", "score": 0.9,
        }]):
            result = preview_retrieval(
                self.a, branch_uid="main", query="silver key", mode="semantic",
                pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertTrue(result["results"])
        self.assertEqual(result["results"][0]["layer"], "W5")

    def test_source_policy_author_only_blocks_retrieval_despite_vector(self):
        first = preview_retrieval(
            self.a, branch_uid="main", query="silver key", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertTrue(any(x["source_kind"] == "scene_draft" for x in first["results"]))
        policy = self.a.inspect_source_policy("main", "scene_draft", self.draft_uid)
        self.a.set_source_policy(
            "main", "scene_draft", self.draft_uid, visibility="author_only",
            epistemic_role="author_knowledge", known_by=[], actor="test",
            expected_revision=policy["policy_revision"],
            expected_source_hash=policy["source_hash"])
        second = preview_retrieval(
            self.a, branch_uid="main", query="silver key", mode="semantic",
            pov_char="hero", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertFalse(any(x["source_kind"] == "scene_draft" for x in second["results"]))
        self.assertEqual(self.index.stats("main")["total"], 0)

    def test_wrong_pov_gets_no_writing_vector_result(self):
        r = preview_retrieval(
            self.a, branch_uid="main", query="silver key", mode="semantic",
            pov_char="stranger", vector_provider=FakeProvider(), vector_index=self.index)
        self.assertFalse(any(x["source_kind"] == "scene_draft" for x in r["results"]))


if __name__ == "__main__":
    unittest.main()
