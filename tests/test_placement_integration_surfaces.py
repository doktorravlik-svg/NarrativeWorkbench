"""Cross-surface integration tests for branch-local scene placements."""
import hashlib
import os
import tempfile
import unittest

from novelforge_adapter import Adapter, StorageError
from novelforge_runtime.exporter import build_markdown, render_export

REGISTRY = {"default_scope_policy":"quarantine","dynamic_path_rules":[],"fields":{}}


class PlacementSurfaceIntegrationTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.adapter = Adapter(self.path, REGISTRY)
        self.adapter.ensure_branch("main", "story-placement-surfaces", "main-chat")
        project = self.adapter.create_writing_object("main", "project", "Placement Integration")
        book = self.adapter.create_writing_object("main", "book", "Book", project["project_uid"])
        chapter = self.adapter.create_writing_object("main", "chapter", "Chapter", book["book_uid"])
        self.chapter_uid = chapter["chapter_uid"]
        self.scene_uids = [
            self.adapter.create_writing_object("main", "scene", "Scene One", self.chapter_uid)["scene_uid"],
            self.adapter.create_writing_object("main", "scene", "Scene Two", self.chapter_uid)["scene_uid"],
        ]
        self.scene_text = {
            self.scene_uids[0]: "FIRST SCENE ACCEPTED BODY.",
            self.scene_uids[1]: "SECOND SCENE ACCEPTED BODY.",
        }
        for scene_uid in self.scene_uids:
            draft = self.adapter.create_draft(
                "main", "scene", scene_uid, self.scene_text[scene_uid],
                self.adapter.get_state_version("main"), source_type="manual")
            self.adapter.accept_draft(
                "main", "scene", scene_uid, draft["draft_uid"],
                self.adapter.get_state_version("main"))
            result = self.adapter.put_summary_projection(
                "main", "scene", scene_uid, "detailed", draft["draft_uid"],
                draft["content_hash"], self.adapter.get_state_version("main"),
                "Detailed summary for " + scene_uid)
            self.assertEqual(result["status"], "ready")
        # Snapshot the accepted Drafts and Summary Projections before enabling
        # the placement projection; migration must then backfill both branches.
        self.adapter.ensure_branch("fork", "story-placement-surfaces", "fork-chat", parent="main")

    def tearDown(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def test_fork_materialization_verifies_exact_placement_snapshot(self):
        snapshot = self.adapter._capture_branch_snapshot(
            "main", self.adapter.get_state_version("main"))
        self.adapter.ensure_branch(
            "snapshot-check", "story-placement-surfaces", "snapshot-check-chat",
            parent="main")
        self.adapter._verify_materialized_snapshot("snapshot-check", snapshot)
        row = self.adapter.db.query(
            "SELECT scene_uid,updated_at FROM writing_scene_placements "
            "WHERE branch_uid='snapshot-check' ORDER BY scene_uid LIMIT 1")[0]
        self.adapter.db.exec(
            "UPDATE writing_scene_placements SET updated_at=? "
            "WHERE branch_uid='snapshot-check' AND scene_uid=?",
            (row["updated_at"] + 1, row["scene_uid"]))
        with self.assertRaisesRegex(StorageError, "placement snapshot mismatch"):
            self.adapter._verify_materialized_snapshot("snapshot-check", snapshot)

    def test_reorder_flows_through_summary_audit_compile_export_and_nested_fork(self):
        self.adapter.db.begin()
        try:
            self.adapter._mig_020()
            self.adapter.db.commit()
        except Exception:
            self.adapter.db.rollback()
            raise
        self.adapter._verify_scene_placements()

        first, second = self.scene_uids
        # Fork must materialize accepted Draft pointers using the remapped
        # child Draft UIDs before any child Summary manifest can be ready.
        fork_states = self.adapter.db.query(
            "SELECT object_uid,accepted_draft_uid,lifecycle_state FROM writing_object_state "
            "WHERE branch_uid='fork' AND object_type='scene' ORDER BY object_uid")
        self.assertEqual(
            [row["object_uid"] for row in fork_states], sorted(self.scene_uids),
            "fork snapshot did not materialize both branch-local scene states")
        for state in fork_states:
            self.assertEqual(state["lifecycle_state"], "active")
            self.assertTrue(state["accepted_draft_uid"])
            copied_draft = self.adapter.db.query(
                "SELECT status FROM writing_scene_drafts WHERE branch_uid='fork' "
                "AND scene_uid=? AND draft_uid=?",
                (state["object_uid"],state["accepted_draft_uid"]))
            self.assertEqual(len(copied_draft), 1, "fork accepted pointer does not resolve")
            self.assertEqual(copied_draft[0]["status"], "accepted")
        moved = self.adapter.move_writing_object(
            "main", "scene", second, "chapter", self.chapter_uid, 0,
            self.adapter.get_state_version("main"), "Verify placement-aware output")
        self.assertTrue(moved["moved"])

        def manifest_order(branch_uid):
            snapshot = self.adapter.build_chapter_scene_summary_rollup_manifest(
                branch_uid, self.chapter_uid,
                self.adapter.get_state_version(branch_uid), "detailed")
            return [item["scene_uid"] for item in snapshot["manifest"]["scenes"]]

        self.assertEqual(manifest_order("main"), [second, first])
        self.assertEqual(manifest_order("fork"), [first, second])

        def compile_order(branch_uid):
            model = self.adapter.compile_branch(branch_uid, mode="accepted")
            scenes = model["books"][0]["chapters"][0]["scenes"]
            return model, [item["scene_uid"] for item in scenes]

        main_model, main_order = compile_order("main")
        fork_model, fork_order = compile_order("fork")
        self.assertEqual(main_order, [second, first])
        self.assertEqual(fork_order, [first, second])
        main_markdown = build_markdown(main_model)
        fork_markdown = build_markdown(fork_model)
        self.assertLess(main_markdown.index("SECOND SCENE ACCEPTED BODY."),
                        main_markdown.index("FIRST SCENE ACCEPTED BODY."))
        self.assertLess(fork_markdown.index("FIRST SCENE ACCEPTED BODY."),
                        fork_markdown.index("SECOND SCENE ACCEPTED BODY."))
        main_payload = render_export(main_model, "md")[0].decode("utf-8")
        fork_payload = render_export(fork_model, "md")[0].decode("utf-8")
        self.assertLess(main_payload.index("SECOND SCENE ACCEPTED BODY."),
                        main_payload.index("FIRST SCENE ACCEPTED BODY."))
        self.assertLess(fork_payload.index("FIRST SCENE ACCEPTED BODY."),
                        fork_payload.index("SECOND SCENE ACCEPTED BODY."))

        # A nested fork created after the local reorder inherits the exact local order.
        self.adapter.ensure_branch("nested", "story-placement-surfaces", "nested-chat", parent="main")
        self.assertEqual(manifest_order("nested"), [second, first])
        _, nested_order = compile_order("nested")
        self.assertEqual(nested_order, [second, first])

        # Author Notes Audit sees the active scene in the moved branch only.
        note_text = "TODO: verify the moved scene's clue order."
        self.adapter.save_author_note(
            "main", "scene", second, {"text": note_text},
            self.adapter.get_state_version("main"))
        version = self.adapter.get_state_version("main")
        main_audit = self.adapter.audit_author_notes("main")
        self.assertEqual(self.adapter.get_state_version("main"), version)
        self.assertTrue(any(
            item["target_uid"] == second and item["marker"].upper() == "TODO"
            for item in main_audit["findings"]))
        for branch_uid in ("fork", "nested"):
            audit = self.adapter.audit_author_notes(branch_uid)
            self.assertFalse(any(note_text in item["excerpt"] for item in audit["findings"]))


if __name__ == "__main__":
    unittest.main()
