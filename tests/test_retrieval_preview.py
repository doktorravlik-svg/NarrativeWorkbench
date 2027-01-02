import json
import os
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from novelforge_adapter import Adapter
from novelforge_adapter.placement_backfill import initialize_branch_placements
from novelforge_runtime.retrieval_orchestrator import (
    preview_retrieval, build_generation_retrieval_context, _approved_vector_documents,
)
from novelforge_runtime.web import create_server

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {}}


class _FakeRuntime:
    def __init__(self, adapter):
        self.adapter = adapter
        self.client = None
        self.model = "mock-model"
        self.profile = {}
        self.profile_name = "default"
        self.system_prompt_lang = "en"
        self.role_provider_factory = None

    def cancel_generation(self, request_uid):
        return False


def _seed(adapter):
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


class RetrievalPreviewTests(unittest.TestCase):
    def setUp(self):
        # Force the optional embedding provider to be unavailable so degraded
        # fallback behavior is deterministic regardless of local models/.
        self._env = dict(os.environ)
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["NOVELFORGE_MODELS_DIR"] = os.path.join(self._tmp.name, "missing-models")
        os.environ["NOVELFORGE_VECTOR_INDEX"] = os.path.join(self._tmp.name, "vectors.sqlite")
        self.a = Adapter(":memory:", REGISTRY)
        _seed(self.a)

    def tearDown(self):
        self.a.close()
        os.environ.clear()
        os.environ.update(self._env)
        self._tmp.cleanup()

    def test_off_and_empty_query(self):
        r = preview_retrieval(self.a, branch_uid="b1", query="lantern", mode="off")
        self.assertEqual(r["effective_mode"], "off")
        self.assertEqual(r["results"], [])
        r2 = preview_retrieval(self.a, branch_uid="b1", query=" ", mode="auto")
        self.assertEqual(r2["results"], [])

    def test_auto_returns_lexical_results(self):
        r = preview_retrieval(self.a, branch_uid="b1", query="lantern", mode="auto")
        self.assertEqual(r["effective_mode"], "lexical")
        self.assertFalse(r["degraded"])
        self.assertTrue(r["results"])
        first = r["results"][0]
        self.assertEqual(first["source_kind"], "ledger")
        self.assertIn("morphology", first["channels"])

    def test_semantic_degrades_explicitly(self):
        r = preview_retrieval(self.a, branch_uid="b1", query="lantern", mode="semantic")
        self.assertTrue(r["degraded"])
        self.assertEqual(r["degraded_reason"], "vector_store_unavailable")
        self.assertEqual(r["effective_mode"], "lexical_degraded")
        self.assertTrue(r["results"])

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            preview_retrieval(self.a, branch_uid="b1", query="x", mode="bogus")


class ApprovedVectorDocumentsBatchTests(unittest.TestCase):
    def test_ledger_sources_are_loaded_in_one_bounded_batch_and_acl_checked_per_row(self):
        class ACL:
            def __init__(self):
                self.checked = []

            def can_inject(self, record, pov_char, participants):
                self.checked.append(record["record_uid"])
                return True, "allowed"

            def can_narrate(self, record, pov_char):
                return True

        class DB:
            def __init__(self):
                self.statements = []

            def query(self, sql, params):
                self.statements.append((sql, params))
                return [
                    {"record_uid": uid, "rec_type": "secret", "epistemic_role": "world_fact",
                     "lifecycle_state": "active", "assertion_status": "active",
                     "now_value": "Secret " + uid, "visibility": "character",
                     "known_by": "[]", "record_version": 1}
                    for uid in params[1:]
                ]

        class FakeAdapter:
            def __init__(self):
                self.db = DB()
                self.acl = ACL()

            def _canonical_fts_rows(self, branch_uid):
                return [{"source_kind": "ledger", "source_uid": f"r{i}",
                         "parent_uid": "hero", "title": "secret"}
                        for i in range(25)]

        adapter = FakeAdapter()
        docs = _approved_vector_documents(adapter, "b1", "hero", ["hero"])
        self.assertEqual(len(docs), 25)
        self.assertEqual(len(adapter.db.statements), 1)
        sql, params = adapter.db.statements[0]
        self.assertIn("record_uid IN (", sql)
        self.assertEqual(len(params), 26)
        self.assertEqual(len(adapter.acl.checked), 25)
        self.assertEqual({doc["layer"] for doc in docs}, {"L4"})

    def test_ledger_vector_loading_is_chunked_at_400_uids(self):
        class ACL:
            def can_inject(self, record, pov_char, participants):
                return True, "allowed"

            def can_narrate(self, record, pov_char):
                return True

        class DB:
            def __init__(self):
                self.batch_sizes = []

            def query(self, sql, params):
                self.batch_sizes.append(len(params) - 1)
                return [
                    {"record_uid": uid, "rec_type": "secret", "epistemic_role": "world_fact",
                     "lifecycle_state": "active", "assertion_status": "active",
                     "now_value": "Secret " + uid, "visibility": "character",
                     "known_by": "[]", "record_version": 1}
                    for uid in params[1:]
                ]

        class FakeAdapter:
            def __init__(self):
                self.db = DB()
                self.acl = ACL()

            def _canonical_fts_rows(self, branch_uid):
                return [{"source_kind": "ledger", "source_uid": f"r{i}"}
                        for i in range(405)]

        adapter = FakeAdapter()
        docs = _approved_vector_documents(adapter, "b1", "hero", ["hero"])
        self.assertEqual(len(docs), 405)
        self.assertEqual(adapter.db.batch_sizes, [400, 5])

    def test_ledger_batch_query_failure_fails_closed_without_acl_or_text(self):
        class ACL:
            def can_inject(self, *args):
                raise AssertionError("ACL must not run without canonical rows")

            def can_narrate(self, *args):
                raise AssertionError("ACL must not run without canonical rows")

        class DB:
            def query(self, sql, params):
                raise RuntimeError("database unavailable")

        class FakeAdapter:
            db = DB()
            acl = ACL()

            def _canonical_fts_rows(self, branch_uid):
                return [{"source_kind": "ledger", "source_uid": "r1"}]

        self.assertEqual(_approved_vector_documents(FakeAdapter(), "b1", "hero", []), [])


    def test_w5_policy_metadata_is_prefetched_and_passed_to_canonical_validator(self):
        class ACL:
            def __init__(self):
                self.checked = []

            def can_inject(self, record, pov_char, participants):
                self.checked.append(record["source_uid"])
                return True, "allowed"

            def can_narrate(self, record, pov_char):
                return True

        class DB:
            def __init__(self):
                self.calls = []

            def query(self, sql, params):
                self.calls.append((sql, params))
                self.assertion = None
                if "writing_source_policies" in sql:
                    return [{
                        "source_kind": params[1], "source_uid": uid,
                        "visibility": "character", "epistemic_role": "world_fact",
                        "known_by": "[]", "source_hash": "a" * 64, "policy_revision": 2,
                    } for uid in params[2:]]
                raise AssertionError("No per-source policy/body SELECT expected here")

        class FakeAdapter:
            def __init__(self):
                self.db = DB()
                self.acl = ACL()
                self.validated = []

            def _canonical_fts_rows(self, branch_uid):
                return [{"source_kind": "scene_draft", "source_uid": f"d{i}",
                         "parent_uid": "scene", "title": "Draft"} for i in range(25)]

            def _authorized_writing_source(self, branch_uid, kind, uid, pov_char,
                                           participants, policy_override=None):
                self.validated.append((kind, uid, policy_override))
                return {"body": "Accepted prose " + uid}

        adapter = FakeAdapter()
        docs = _approved_vector_documents(adapter, "b1", "hero", ["hero"])
        self.assertEqual(len(docs), 25)
        self.assertEqual(len(adapter.db.calls), 1)
        self.assertIn("source_uid IN (", adapter.db.calls[0][0])
        self.assertEqual(len(adapter.db.calls[0][1]), 27)
        self.assertEqual(len(adapter.acl.checked), 25)
        self.assertEqual(len(adapter.validated), 25)
        self.assertTrue(all(item[2]["policy_revision"] == 2 for item in adapter.validated))

    def test_w5_policy_prefilter_denial_skips_canonical_body_read(self):
        class ACL:
            def can_inject(self, record, pov_char, participants):
                return False, "not-known"

            def can_narrate(self, record, pov_char):
                return False

        class DB:
            def query(self, sql, params):
                return [{
                    "source_kind": "scene_draft", "source_uid": "d1",
                    "visibility": "character", "epistemic_role": "character_belief",
                    "known_by": "[]", "source_hash": "a" * 64, "policy_revision": 1,
                }]

        class FakeAdapter:
            db = DB()
            acl = ACL()
            canonical_reads = 0

            def _canonical_fts_rows(self, branch_uid):
                return [{"source_kind": "scene_draft", "source_uid": "d1"}]

            def _authorized_writing_source(self, *args, **kwargs):
                self.canonical_reads += 1
                raise AssertionError("body must not be read after ACL prefilter denial")

        adapter = FakeAdapter()
        self.assertEqual(_approved_vector_documents(adapter, "b1", "hero", []), [])
        self.assertEqual(adapter.canonical_reads, 0)

    def test_w5_policy_batch_query_failure_fails_closed(self):
        class ACL:
            def can_inject(self, *args):
                raise AssertionError("ACL must not run after policy query failure")

            def can_narrate(self, *args):
                raise AssertionError("ACL must not run after policy query failure")

        class DB:
            def query(self, sql, params):
                raise RuntimeError("policy store unavailable")

        class FakeAdapter:
            db = DB()
            acl = ACL()

            def _canonical_fts_rows(self, branch_uid):
                return [{"source_kind": "scene_draft", "source_uid": "d1"}]

            def _authorized_writing_source(self, *args, **kwargs):
                raise AssertionError("canonical source must not be read")

        self.assertEqual(_approved_vector_documents(FakeAdapter(), "b1", "hero", []), [])


class RetrievalPreviewHttpTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        _seed(self.a)
        self.server = create_server(self.a, _FakeRuntime(self.a), host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.a.close()

    def _post(self, path, payload):
        req = Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_preview_endpoint(self):
        status, body = self._post("/api/retrieval/preview", {
            "branch_uid": "b1", "query": "lantern", "mode": "auto",
        })
        self.assertEqual(status, 200)
        preview = body.get("preview") or {}
        self.assertEqual(preview.get("effective_mode"), "lexical")
        self.assertTrue(preview.get("results"))

    def test_preview_rejects_bad_mode(self):
        status, body = self._post("/api/retrieval/preview", {
            "branch_uid": "b1", "query": "x", "mode": "bogus",
        })
        self.assertEqual(status, 400)



    def test_preview_endpoint_accepts_strict_pov_and_budget(self):
        status, body = self._post("/api/retrieval/preview", {
            "branch_uid": "b1", "query": "lantern", "mode": "auto",
            "strict_pov": True, "budget_tokens": 1200, "limit": 10,
        })
        self.assertEqual(status, 200)
        preview = body.get("preview") or {}
        self.assertEqual(preview.get("effective_mode"), "lexical")
        self.assertTrue(preview.get("strict_pov") is True)
        self.assertEqual(preview.get("budget_tokens"), 1200)
        self.assertIn("drop_reason_counts", preview)
        self.assertIn("dropped", preview)

    def test_preview_endpoint_rejects_bad_strict_pov(self):
        status, _ = self._post("/api/retrieval/preview", {
            "branch_uid": "b1", "query": "lantern", "mode": "auto",
            "strict_pov": "yes",
        })
        self.assertEqual(status, 400)

    def test_retrieval_module_is_served(self):
        from urllib.request import urlopen
        with urlopen(f"http://127.0.0.1:{self.port}/modules/retrieval.js", timeout=10) as r:
            body = r.read().decode("utf-8")
            self.assertEqual(r.status, 200)
            self.assertIn("createRetrievalFeature", body)


class RetrievalGenerationContextTests(unittest.TestCase):
    def setUp(self):
        self.a = Adapter(":memory:", REGISTRY)
        _seed(self.a)
        self.a.db.conn.execute(
            "INSERT OR IGNORE INTO writing_projects VALUES(?,?,?,?,?,?,?)",
            ("p1", "story-1", "Project", "", "{}", 1, 1),
        )
        self.a.db.conn.commit()

    def tearDown(self):
        self.a.close()

    def _set_meta(self, meta):
        self.a.db.conn.execute(
            "UPDATE writing_projects SET metadata=? WHERE project_uid='p1'",
            (json.dumps(meta),),
        )
        self.a.db.conn.commit()

    def _seed_accepted_scene_draft(self):
        db = self.a.db.conn
        db.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?)",
                   ("book1", "p1", None, "Book", 0, "planned", "{}", 1, 1))
        db.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("chapter1", "book1", None, 1, 0, "Chapter", "planned",
                    None, None, None, "{}", 1, 1))
        db.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("scene1", "chapter1", 1, 0, "Scene", "planned",
                    None, None, None, "{}", 1, 1))
        initialize_branch_placements(self.a.db, "b1")
        db.commit()
        draft = self.a.create_draft(
            "b1", "scene", "scene1", "Accepted silver key glimmers in the archive.",
            self.a.get_state_version("b1"))
        self.a.accept_draft(
            "b1", "scene", "scene1", draft["draft_uid"],
            self.a.get_state_version("b1"))
        policy = self.a.inspect_source_policy("b1", "scene_draft", draft["draft_uid"])
        self.a.set_source_policy(
            "b1", "scene_draft", draft["draft_uid"], visibility="character",
            epistemic_role="character_belief", known_by=["hero"], actor="test",
            expected_revision=0, expected_source_hash=policy["source_hash"])
        return draft["draft_uid"]

    def test_default_off_returns_none(self):
        text, meta = build_generation_retrieval_context(
            self.a, branch_uid="b1", query="lantern", generation_mode="Novel",
        )
        self.assertIsNone(text)
        self.assertFalse(meta.get("injected"))

    def test_configured_auto_injects_retrieval_context(self):
        self._set_meta({
            "retrieval_mode": "auto",
            "retrieval_strict_pov": True,
            "retrieval_budget_tokens": 1200,
            "retrieval_limit": 10,
        })
        text, meta = build_generation_retrieval_context(
            self.a, branch_uid="b1", query="lantern", generation_mode="Novel",
        )
        self.assertIsInstance(text, str)
        self.assertIn("[Retrieval Context]", text)
        self.assertTrue(meta.get("injected"))
        self.assertGreater(meta.get("results_count", 0), 0)

    def test_generation_retrieval_rechecks_writing_source_policy_after_preview(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        draft_uid = self._seed_accepted_scene_draft()
        self._set_meta({"retrieval_mode": "auto", "retrieval_strict_pov": True})
        original = orchestrator.preview_retrieval

        def preview_then_revoke_policy(*args, **kwargs):
            preview = original(*args, **kwargs)
            self.assertTrue(any(x.get("source_uid") == draft_uid for x in preview["results"]))
            policy = self.a.inspect_source_policy("b1", "scene_draft", draft_uid)
            self.a.set_source_policy(
                "b1", "scene_draft", draft_uid, visibility="author_only",
                epistemic_role="author_knowledge", known_by=[], actor="test",
                expected_revision=policy["policy_revision"],
                expected_source_hash=policy["source_hash"])
            return preview

        with patch.object(orchestrator, "preview_retrieval", side_effect=preview_then_revoke_policy):
            text, meta = orchestrator.build_generation_retrieval_context(
                self.a, branch_uid="b1", query="silver key", generation_mode="Novel",
                pov_char="hero")
        self.assertIsNone(text)
        self.assertEqual(meta.get("final_materialization"), "no_current_authorized_sources")
        self.assertFalse(meta.get("injected"))

    def test_generation_retrieval_rechecks_scene_placement_after_preview(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        draft_uid = self._seed_accepted_scene_draft()
        self._set_meta({"retrieval_mode": "auto", "retrieval_strict_pov": True})
        original = orchestrator.preview_retrieval

        def preview_then_tombstone_placement(*args, **kwargs):
            preview = original(*args, **kwargs)
            self.assertTrue(any(x.get("source_uid") == draft_uid for x in preview["results"]))
            revision = preview["source_state_version"]
            self.a.db.conn.execute(
                "UPDATE writing_scene_placements SET visibility_state='tombstoned' "
                "WHERE branch_uid='b1' AND scene_uid='scene1'")
            # Isolate the explicit placement fence from the broader revision guard.
            self.a.db.conn.execute(
                "UPDATE branches SET state_version=? WHERE branch_uid='b1'", (revision,))
            self.a.db.conn.commit()
            return preview

        with patch.object(orchestrator, "preview_retrieval", side_effect=preview_then_tombstone_placement):
            text, meta = orchestrator.build_generation_retrieval_context(
                self.a, branch_uid="b1", query="silver key", generation_mode="Novel",
                pov_char="hero")
        self.assertIsNone(text)
        self.assertEqual(meta.get("final_materialization"), "no_current_authorized_sources")
        self.assertFalse(meta.get("injected"))

    def test_generation_retrieval_rechecks_scene_parent_lifecycle_after_preview(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        draft_uid = self._seed_accepted_scene_draft()
        self._set_meta({"retrieval_mode": "auto", "retrieval_strict_pov": True})
        original = orchestrator.preview_retrieval

        def preview_then_archive_parent(*args, **kwargs):
            preview = original(*args, **kwargs)
            self.assertTrue(any(x.get("source_uid") == draft_uid for x in preview["results"]))
            revision = preview["source_state_version"]
            self.a.db.conn.execute(
                "UPDATE writing_object_state SET lifecycle_state='archived' "
                "WHERE branch_uid='b1' AND object_type='scene' AND object_uid='scene1'")
            self.a.db.conn.execute(
                "UPDATE branches SET state_version=? WHERE branch_uid='b1'", (revision,))
            self.a.db.conn.commit()
            return preview

        with patch.object(orchestrator, "preview_retrieval", side_effect=preview_then_archive_parent):
            text, meta = orchestrator.build_generation_retrieval_context(
                self.a, branch_uid="b1", query="silver key", generation_mode="Novel",
                pov_char="hero")
        self.assertIsNone(text)
        self.assertEqual(meta.get("final_materialization"), "no_current_authorized_sources")
        self.assertFalse(meta.get("injected"))

    def test_generation_retrieval_rechecks_chapter_accepted_pointer_after_preview(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        self._seed_accepted_scene_draft()
        chapter = self.a.create_draft(
            "b1", "chapter", "chapter1",
            "Chapter-only cobalt cipher is hidden beneath the observatory.",
            self.a.get_state_version("b1"))
        self.a.accept_draft(
            "b1", "chapter", "chapter1", chapter["draft_uid"],
            self.a.get_state_version("b1"))
        policy = self.a.inspect_source_policy("b1", "chapter_draft", chapter["draft_uid"])
        self.a.set_source_policy(
            "b1", "chapter_draft", chapter["draft_uid"], visibility="character",
            epistemic_role="character_belief", known_by=["hero"], actor="test",
            expected_revision=0, expected_source_hash=policy["source_hash"])
        self._set_meta({"retrieval_mode": "auto", "retrieval_strict_pov": True})
        original = orchestrator.preview_retrieval

        def preview_then_clear_chapter_pointer(*args, **kwargs):
            preview = original(*args, **kwargs)
            self.assertTrue(any(x.get("source_uid") == chapter["draft_uid"] for x in preview["results"]))
            revision = preview["source_state_version"]
            self.a.db.conn.execute(
                "UPDATE writing_object_state SET accepted_draft_uid=NULL "
                "WHERE branch_uid='b1' AND object_type='chapter' AND object_uid='chapter1'")
            self.a.db.conn.execute(
                "UPDATE branches SET state_version=? WHERE branch_uid='b1'", (revision,))
            self.a.db.conn.commit()
            return preview

        with patch.object(orchestrator, "preview_retrieval", side_effect=preview_then_clear_chapter_pointer):
            text, meta = orchestrator.build_generation_retrieval_context(
                self.a, branch_uid="b1", query="cobalt cipher", generation_mode="Novel",
                pov_char="hero")
        self.assertIsNone(text)
        self.assertEqual(meta.get("final_materialization"), "no_current_authorized_sources")
        self.assertFalse(meta.get("injected"))

    def test_generation_retrieval_rechecks_freeform_accepted_pointer_after_preview(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        doc = self.a.create_freeform_document("b1", title="Research notes", document_uid="freeform1")
        draft = self.a.create_freeform_draft(
            "b1", "freeform1",
            "Freeform-only obsidian compass is stored in the northern archive.",
            self.a.get_state_version("b1"))
        self.a.accept_freeform_draft(
            "b1", "freeform1", draft["draft_uid"], self.a.get_state_version("b1"))
        policy = self.a.inspect_source_policy("b1", "freeform_draft", draft["draft_uid"])
        self.a.set_source_policy(
            "b1", "freeform_draft", draft["draft_uid"], visibility="character",
            epistemic_role="character_belief", known_by=["hero"], actor="test",
            expected_revision=0, expected_source_hash=policy["source_hash"])
        self._set_meta({"retrieval_mode": "auto", "retrieval_strict_pov": True})
        original = orchestrator.preview_retrieval

        def preview_then_clear_freeform_pointer(*args, **kwargs):
            preview = original(*args, **kwargs)
            self.assertTrue(any(x.get("source_uid") == draft["draft_uid"] for x in preview["results"]))
            revision = preview["source_state_version"]
            self.a.db.conn.execute(
                "UPDATE writing_freeform_state SET accepted_draft_uid=NULL "
                "WHERE branch_uid='b1' AND document_uid='freeform1'")
            self.a.db.conn.execute(
                "UPDATE branches SET state_version=? WHERE branch_uid='b1'", (revision,))
            self.a.db.conn.commit()
            return preview

        with patch.object(orchestrator, "preview_retrieval", side_effect=preview_then_clear_freeform_pointer):
            text, meta = orchestrator.build_generation_retrieval_context(
                self.a, branch_uid="b1", query="obsidian compass", generation_mode="Novel",
                pov_char="hero")
        self.assertIsNone(text)
        self.assertEqual(meta.get("final_materialization"), "no_current_authorized_sources")
        self.assertFalse(meta.get("injected"))

    def test_generation_retrieval_fences_cross_connection_branch_change(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        db_path = handle.name
        handle.close()
        first = Adapter(db_path, REGISTRY)
        second = None
        try:
            _seed(first)
            first.db.conn.execute(
                "INSERT OR IGNORE INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                ("p1", "story-1", "Project", "", "{}", 1, 1))
            first.db.conn.commit()
            second = Adapter(db_path, REGISTRY)
            first.db.conn.execute(
                "UPDATE writing_projects SET metadata=? WHERE project_uid='p1'",
                (json.dumps({"retrieval_mode": "auto", "retrieval_strict_pov": True}),))
            first.db.conn.commit()
            original = orchestrator.preview_retrieval

            def preview_then_mutate_from_second_connection(*args, **kwargs):
                preview = original(*args, **kwargs)
                second.db.conn.execute(
                    "UPDATE branches SET state_version=state_version+1 WHERE branch_uid='b1'")
                second.db.conn.commit()
                return preview

            with patch.object(orchestrator, "preview_retrieval", side_effect=preview_then_mutate_from_second_connection):
                text, meta = orchestrator.build_generation_retrieval_context(
                    first, branch_uid="b1", query="lantern", generation_mode="Novel")
            self.assertIsNone(text)
            self.assertEqual(meta.get("final_materialization"), "stale_branch_revision")
            self.assertFalse(meta.get("injected"))
        finally:
            if second is not None:
                second.close()
            first.close()
            try:
                os.unlink(db_path)
            except OSError:
                pass

    def test_generation_retrieval_rechecks_scene_accepted_pointer_after_preview(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        draft_uid = self._seed_accepted_scene_draft()
        self._set_meta({"retrieval_mode": "auto", "retrieval_strict_pov": True})
        original = orchestrator.preview_retrieval

        def preview_then_change_accepted_pointer(*args, **kwargs):
            preview = original(*args, **kwargs)
            self.assertTrue(any(x.get("source_uid") == draft_uid for x in preview["results"]))
            revision = preview["source_state_version"]
            self.a.db.conn.execute(
                "UPDATE writing_object_state SET accepted_draft_uid=NULL "
                "WHERE branch_uid='b1' AND object_type='scene' AND object_uid='scene1'")
            self.a.db.conn.execute(
                "UPDATE branches SET state_version=? WHERE branch_uid='b1'", (revision,))
            self.a.db.conn.commit()
            return preview

        with patch.object(orchestrator, "preview_retrieval", side_effect=preview_then_change_accepted_pointer):
            text, meta = orchestrator.build_generation_retrieval_context(
                self.a, branch_uid="b1", query="silver key", generation_mode="Novel",
                pov_char="hero")
        self.assertIsNone(text)
        self.assertEqual(meta.get("final_materialization"), "no_current_authorized_sources")
        self.assertFalse(meta.get("injected"))

    def test_generation_retrieval_re_reads_canonical_source_after_preview(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        self._set_meta({"retrieval_mode": "auto", "retrieval_strict_pov": True})
        original = orchestrator.preview_retrieval

        def preview_then_change_cached_candidate(*args, **kwargs):
            preview = original(*args, **kwargs)
            preview["results"][0]["snippet"] = "stale cached preview content"
            return preview

        with patch.object(orchestrator, "preview_retrieval", side_effect=preview_then_change_cached_candidate):
            text, meta = orchestrator.build_generation_retrieval_context(
                self.a, branch_uid="b1", query="lantern", generation_mode="Novel",
            )
        self.assertIn("lantern in the fog", text)
        self.assertNotIn("stale cached preview content", text)
        self.assertEqual(meta.get("final_materialization"), "revalidated")
        self.assertTrue(meta.get("injected"))

    def test_generation_retrieval_drops_all_sources_when_branch_revision_changes_after_preview(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        self._set_meta({"retrieval_mode": "auto", "retrieval_strict_pov": True})
        original = orchestrator.preview_retrieval

        def preview_then_advance_branch(*args, **kwargs):
            preview = original(*args, **kwargs)
            self.a.db.conn.execute(
                "UPDATE branches SET state_version=state_version+1 WHERE branch_uid=?",
                ("b1",),
            )
            self.a.db.conn.commit()
            return preview

        with patch.object(orchestrator, "preview_retrieval", side_effect=preview_then_advance_branch):
            text, meta = orchestrator.build_generation_retrieval_context(
                self.a, branch_uid="b1", query="lantern", generation_mode="Novel",
            )
        self.assertIsNone(text)
        self.assertFalse(meta.get("injected"))
        self.assertEqual(meta.get("final_materialization"), "stale_branch_revision")
        self.assertEqual(meta.get("results_count"), 0)


    def test_generation_retrieval_rechecks_acl_after_preview(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        self._set_meta({"retrieval_mode": "auto", "retrieval_strict_pov": True})
        original = orchestrator.preview_retrieval

        def preview_then_revoke_acl(*args, **kwargs):
            preview = original(*args, **kwargs)
            self.a.acl.can_inject = lambda *a, **k: (False, "revoked in test")
            return preview

        with patch.object(orchestrator, "preview_retrieval", side_effect=preview_then_revoke_acl):
            text, meta = orchestrator.build_generation_retrieval_context(
                self.a, branch_uid="b1", query="lantern", generation_mode="Novel",
            )
        self.assertIsNone(text)
        self.assertFalse(meta.get("injected"))
        self.assertEqual(meta.get("final_materialization"), "no_current_authorized_sources")
        self.assertEqual(meta.get("results_count"), 0)


    def test_generation_retrieval_rechecks_source_policy_revocation_from_second_connection(self):
        from unittest.mock import patch
        import novelforge_runtime.retrieval_orchestrator as orchestrator

        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        db_path = handle.name
        handle.close()
        first = Adapter(db_path, REGISTRY)
        second = None
        try:
            _seed(first)
            first.db.conn.execute(
                "INSERT OR IGNORE INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                ("p1", "story-1", "Project", "", "{}", 1, 1))
            first.db.conn.commit()
            second = Adapter(db_path, REGISTRY)

            # Seed the accepted writing source and classify it for the POV.
            original_adapter = self.a
            self.a = first
            try:
                draft_uid = self._seed_accepted_scene_draft()
                self._set_meta({"retrieval_mode": "auto", "retrieval_strict_pov": True})
            finally:
                self.a = original_adapter

            original_preview = orchestrator.preview_retrieval

            def preview_then_revoke_from_second_connection(*args, **kwargs):
                preview = original_preview(*args, **kwargs)
                self.assertTrue(any(x.get("source_uid") == draft_uid for x in preview["results"]))
                policy = second.inspect_source_policy("b1", "scene_draft", draft_uid)
                second.set_source_policy(
                    "b1", "scene_draft", draft_uid, visibility="author_only",
                    epistemic_role="author_knowledge", known_by=[], actor="second-connection-test",
                    expected_revision=policy["policy_revision"],
                    expected_source_hash=policy["source_hash"])
                return preview

            with patch.object(orchestrator, "preview_retrieval",
                              side_effect=preview_then_revoke_from_second_connection):
                text, meta = orchestrator.build_generation_retrieval_context(
                    first, branch_uid="b1", query="silver key", generation_mode="Novel",
                    pov_char="hero")
            self.assertIsNone(text)
            self.assertFalse(meta.get("injected"))
            self.assertEqual(meta.get("final_materialization"), "no_current_authorized_sources")
            self.assertEqual(meta.get("results_count"), 0)
        finally:
            if second is not None:
                second.close()
            first.close()
            try:
                os.unlink(db_path)
            except OSError:
                pass

if __name__ == "__main__":
    unittest.main()
