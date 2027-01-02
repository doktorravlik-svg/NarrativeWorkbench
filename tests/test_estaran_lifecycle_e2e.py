import json
import os
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

from novelforge_adapter import Adapter
from novelforge_runtime.web import create_server


REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {
        "item.owner": "mutable",
        "secret.known_by": "mutable",
        "knowledge.belief": "mutable",
    },
}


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


class EstaranLifecycleE2ETests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("main", "estaran", "chat")
        self.a.create_writing_object("main", "project", "Estaran")
        book = self.a.create_writing_object("main", "book", "Book I")
        chapter = self.a.create_writing_object("main", "chapter", "Chapter 1", book["book_uid"])
        self.scene1 = self.a.create_writing_object("main", "scene", "Harbor Oath", chapter["chapter_uid"])
        self.scene2 = self.a.create_writing_object("main", "scene", "Flashback: Old Vault", chapter["chapter_uid"])
        self.scene3 = self.a.create_writing_object("main", "scene", "Reveal at Dawn", chapter["chapter_uid"])

        # Narrative order is scene1, scene2, scene3; scene2 is a flashback (earlier story time).
        v = self.a.get_state_version("main")
        self.a.update_writing_metadata("main", "scene", self.scene1["scene_uid"],
                                       {"story_time_anchor": "Day 10 08:00", "pov_uid": "char_ari", "location_uid": "loc_harbor"}, v)
        v = self.a.get_state_version("main")
        self.a.update_writing_metadata("main", "scene", self.scene2["scene_uid"],
                                       {"story_time_anchor": "Day 2 09:00", "pov_uid": "char_ari", "location_uid": "loc_vault"}, v)
        v = self.a.get_state_version("main")
        self.a.update_writing_metadata("main", "scene", self.scene3["scene_uid"],
                                       {"story_time_anchor": "Day 11 06:00", "pov_uid": "char_ari", "location_uid": "loc_harbor"}, v)

        # Declared continuity (for deterministic lint run).
        self._set_scene_meta(self.scene1["scene_uid"], {
            "continuity_review": {
                "establishes_presence": [{"character_uid": "char_ari", "location_uid": "loc_harbor"}],
                "event_links": [{"event_id": "E1", "character_uid": "char_ari", "location_uid": "loc_harbor", "story_time": "Day 10 08:00"}],
            }
        })
        self._set_scene_meta(self.scene2["scene_uid"], {
            "continuity_review": {
                "establishes_presence": [{"character_uid": "char_ari", "location_uid": "loc_vault"}],
                "event_links": [{"event_id": "E2", "character_uid": "char_ari", "location_uid": "loc_vault", "story_time": "Day 2 09:00"}],
            }
        })
        self._set_scene_meta(self.scene3["scene_uid"], {
            "continuity_review": {
                "requires": [{"character_uid": "char_ari", "fact_id": "heir_secret"}],
                "requires_presence": [{"character_uid": "char_ari", "location_uid": "loc_harbor"}],
            }
        })

        self.server = create_server(self.a, _FakeRuntime(self.a), host="127.0.0.1", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _set_scene_meta(self, scene_uid, metadata):
        self.a.db.exec(
            "INSERT INTO writing_object_state (branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
            "VALUES (?,'scene',?,'drafting','',?,?) "
            "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET metadata=excluded.metadata",
            ("main", scene_uid, json.dumps(metadata), 1))
        self.a.db.commit()

    def _post(self, path, payload):
        req = Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_estaran_lifecycle_e2e(self):
        # 1) Draft provenance for canon proposal.
        v = self.a.get_state_version("main")
        draft = self.a.create_draft("main", "scene", self.scene1["scene_uid"], "Ariadna swears the harbor oath.", v,
                                    source_type="manual", reason="estaran fixture")
        self.assertEqual(draft["status"], "candidate")

        # 2) Event exists for reveal-rule / timeline.
        self.a.ingest_events("main", [{"seq": 1, "when": "Day 10, 08:00", "actors": "ari",
            "action": "swears oath", "outcome": "oath bound", "consequence": "secret can be revealed",
            "priority": "P1"}], "msg0")

        # 3) Proposal -> approve -> apply (public adapter methods).
        v = self.a.get_state_version("main")
        created = self.a.create_canon_proposals_from_records(
            "main", "scene", self.scene1["scene_uid"], draft["draft_uid"],
            [{"type": "secret", "id": "heir_secret", "field": "known_by", "scope": "mutable",
              "ref": "E0001", "was": "unknown", "now": "Ariadna", "cause": "oath", "when": "Day 10, 08:00",
              "certainty": "confirmed", "status": "active", "source": "oath scene",
              "known_by": ["char_ari"], "reveal_condition": "after oath event is committed"}],
            v, actor="user", rationale="Estaran fixture")
        self.assertEqual(created["count"], 1)
        proposal_uid = created["created"][0]

        v = self.a.get_state_version("main")
        approved = self.a.review_canon_proposal("main", proposal_uid, "approved", v, reason="ok", actor="reviewer")
        self.assertEqual(approved["status"], "approved")

        v = self.a.get_state_version("main")
        applied = self.a.apply_canon_proposal("main", proposal_uid, v, reason="apply", actor="reviewer")
        self.assertEqual(applied["status"], "applied")

        secret_rows = [dict(r) for r in self.a.db.query("SELECT * FROM ledger WHERE branch_uid=? AND rec_type='secret'", ("main",))]
        self.assertEqual(len(secret_rows), 1)
        secret = secret_rows[0]
        self.assertEqual(secret["now_value"], "Ariadna")

        # 4) Reveal rule false -> true (369). Rule requires event seq 2 (not present yet).
        v = self.a.get_state_version("main")
        self.a.update_project_metadata("main", {
            "reveal_rules_by_branch": {"main": {secret["record_uid"]: {"event": {"seq": 2}, "exists": True}}}
        }, v)

        ctx_a_blocked = self.a.build_context("main", "char_ari", ["char_ari"], budget=4000)
        ctx_b_blocked = self.a.build_context("main", "char_b", ["char_b"], budget=4000)
        self.assertNotIn(secret["record_uid"], {b.get("record_uid") for b in ctx_a_blocked["blocks"]})
        self.assertNotIn(secret["record_uid"], {b.get("record_uid") for b in ctx_b_blocked["blocks"]})
        dropped_a = {uid: reason for uid, reason in ctx_a_blocked["dropped"]}
        self.assertEqual(dropped_a.get(secret["record_uid"]), "reveal_condition_blocked")

        # Commit event 2 -> reveal rule becomes true.
        self.a.ingest_events("main", [{"seq": 2, "when": "Day 11, 06:00", "actors": "ari",
            "action": "reveals heir", "outcome": "revealed", "consequence": "public", "priority": "P1"}], "msg1")
        ctx_a_revealed = self.a.build_context("main", "char_ari", ["char_ari"], budget=4000)
        ctx_b_revealed = self.a.build_context("main", "char_b", ["char_b"], budget=4000)
        self.assertIn(secret["record_uid"], {b.get("record_uid") for b in ctx_a_revealed["blocks"]})
        # POV B still blocked by ACL/known_by (double barrier).
        self.assertNotIn(secret["record_uid"], {b.get("record_uid") for b in ctx_b_revealed["blocks"]})
        dropped_b = {uid: reason for uid, reason in ctx_b_revealed["dropped"]}
        self.assertEqual(dropped_b.get(secret["record_uid"]), "pov_filtered")

        # 5) author_only isolation: author_only record never enters POV context.
        # (author_only rows are blocked from normal commit path; insert as existing DB fact for isolation check)
        self.a.db.exec(
            "INSERT INTO ledger (record_uid,branch_uid,entity_uid,idempotency_key,rec_type,field_path,scope,ref_event_uid,was_value,now_value,cause,when_day,when_clock,certainty,assertion_status,lifecycle_state,known_by,links,source,reveal_condition,visibility,epistemic_role,record_version,source_message_uid,source_swipe_uid,source_revision,source_state_version,content_hash) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("rec-estaran-author", "main", None, "main|knowledge:author_note|belief|E0001|sw2",
             "knowledge", "belief", "mutable", None, "unknown", "author sees all", "author note",
             10, "08:00", "confirmed", "active", "active", json.dumps(["char_ari"]), "",
             "author", "", "author_only", "author_knowledge", 1, None, None, 1, 0, "h-estaran-author"))
        self.a.db.commit()
        ctx_a_after_author = self.a.build_context("main", "char_ari", ["char_ari"], budget=4000)
        author_rows = [b for b in ctx_a_after_author["blocks"] if b.get("record_uid") == "rec-estaran-author"]
        self.assertEqual(author_rows, [])

        # 6) Flashback: narrative order keeps scene2 after scene1, but story time is earlier.
        hierarchy = self.a.get_writing_hierarchy("main")
        scenes = [s for s in hierarchy.get("scenes", []) if s.get("chapter_uid") == self.scene1["chapter_uid"]]
        ordered = [s["scene_uid"] for s in sorted(scenes, key=lambda x: (x.get("order_index", 0), x.get("scene_uid", "")))]
        self.assertEqual(ordered, [self.scene1["scene_uid"], self.scene2["scene_uid"], self.scene3["scene_uid"]])
        anchors = {s["scene_uid"]: s.get("story_time_anchor") for s in scenes}
        self.assertEqual(anchors[self.scene2["scene_uid"]], "Day 2 09:00")
        self.assertEqual(anchors[self.scene1["scene_uid"]], "Day 10 08:00")

        # 7) Deterministic continuity lint HTTP run (read-only).
        # Control: scene1 has no structural violation.
        status_c, body_c = self._post("/api/continuity/lint", {"branch_uid": "main", "scene_uid": self.scene1["scene_uid"], "scope": "scene"})
        self.assertEqual(status_c, 200)
        self.assertTrue(body_c["ok"])
        self.assertEqual(body_c["schema_version"], "continuity_lint.v1")
        control_codes = [f["code"] for f in body_c["findings"]]
        self.assertNotIn("declared_pov_knowledge_acl_conflict", control_codes)

        # Reference violation: recognizable missing event ref (E999) in continuity metadata.
        self._set_scene_meta(self.scene3["scene_uid"], {
            "continuity_review": {
                "requires": [{"character_uid": "char_ari", "fact_id": "heir_secret"}],
                "requires_presence": [{"character_uid": "char_ari", "location_uid": "loc_harbor"}],
                "event_links": [{"event_id": "E999", "character_uid": "char_ari"}],
            }
        })
        status_v, body_v = self._post("/api/continuity/lint", {"branch_uid": "main", "scope": "branch"})
        self.assertEqual(status_v, 200)
        self.assertTrue(body_v["ok"])
        self.assertEqual(body_v["scope"], "branch_ledger_deterministic")
        self.assertFalse(body_v["natural_language_inference"])
        codes = [f["code"] for f in body_v["findings"]]
        self.assertIn("declared_event_ref_missing_in_active_events", codes)

        # Determinism: same request => same findings.
        status_v2, body_v2 = self._post("/api/continuity/lint", {"branch_uid": "main", "scope": "branch"})
        self.assertEqual(status_v2, 200)
        self.assertEqual(body_v2["findings"], body_v["findings"])
        self.assertEqual(body_v2["summary"], body_v["summary"])


if __name__ == "__main__":
    unittest.main()
