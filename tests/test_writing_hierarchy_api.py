"""Tests for the Adapter's public manuscript hierarchy API."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from novelforge_adapter import Adapter, StorageError
from helpers import make_load_tests

REGISTRY = {"default_scope_policy":"quarantine","dynamic_path_rules":[],"fields":{}}


def test_writing_hierarchy_api():
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False); f.close()
    a = Adapter(f.name, REGISTRY)
    try:
        a.ensure_branch("main", "story-1", "standalone")
        assert a.get_writing_hierarchy("main")["project"] is None
        project = a.create_writing_object("main", "project", "My Novel")
        series = a.create_writing_object("main", "series", "Series", project["project_uid"])
        book = a.create_writing_object("main", "book", "Book One", series["series_uid"])
        arc = a.create_writing_object("main", "arc", "First Arc", book["book_uid"])
        chapter = a.create_writing_object("main", "chapter", "Chapter One", arc["arc_uid"])
        scene = a.create_writing_object("main", "scene", "Opening Scene", chapter["chapter_uid"])
        tree = a.get_writing_hierarchy("main")
        assert tree["project"]["project_uid"] == project["project_uid"]
        assert [x["series_uid"] for x in tree["series"]] == [series["series_uid"]]
        assert [x["book_uid"] for x in tree["books"]] == [book["book_uid"]]
        assert [x["arc_uid"] for x in tree["arcs"]] == [arc["arc_uid"]]
        assert [x["chapter_uid"] for x in tree["chapters"]] == [chapter["chapter_uid"]]
        assert [x["scene_uid"] for x in tree["scenes"]] == [scene["scene_uid"]]
        assert chapter["chapter_number"] == 1 and scene["scene_number"] == 1
        # Editor metadata, outline, scene notes/beats and deterministic audit.
        v = a.get_state_version("main")
        a.save_writing_outline("main", "chapter", chapter["chapter_uid"], "Reveal the clue.", v)
        assert a.get_state_version("main") == v + 1
        v = a.get_state_version("main")
        a.update_writing_metadata("main", "chapter", chapter["chapter_uid"],
                                  {"pov_uid": "detective", "story_time_start": "Day 1"}, v)
        assert a.get_state_version("main") == v + 1
        # Scene / Sequel + Value Shift are branch-scoped planning metadata,
        # separate from accepted text and Canon.
        v = a.get_state_version("main")
        structure = {
            "scene": {"goal": "Get the ledger", "conflict": "Guard refuses entry",
                      "disaster": "The ledger is burned"},
            "sequel": {"reaction": "Shock", "dilemma": "Expose the ally or stay silent",
                       "decision": "Confront the ally"},
            "value_shift": {"from_value": "Trust", "to_value": "Betrayal",
                            "direction": "negative", "rationale": "The ally destroyed the evidence"},
        }
        saved = a.save_scene_structure("main", scene["scene_uid"], structure, v)
        assert a.get_state_version("main") == v + 1
        assert json.loads(saved["state"]["metadata"])["scene_structure"] == structure
        # A fork receives its own state row; changing the fork cannot mutate main.
        a.ensure_branch("scene-fork", "story-1", "scene-fork-chat", parent="main")
        fork_version = a.get_state_version("scene-fork")
        fork_structure = {"scene": {"goal": "Protect the witness"}}
        a.save_scene_structure("scene-fork", scene["scene_uid"], fork_structure, fork_version)
        assert json.loads(a.get_writing_target("main", "scene", scene["scene_uid"])["state"]["metadata"])["scene_structure"] == structure
        assert json.loads(a.get_writing_target("scene-fork", "scene", scene["scene_uid"])["state"]["metadata"])["scene_structure"] == fork_structure
        # Invalid field names/types fail closed; explicit None clears only this branch.
        v = a.get_state_version("main")
        for bad in ({"scene": {"goal": 7}}, {"scene": {"unknown": "x"}},
                    {"value_shift": {"direction": "sideways"}},
                    {"value_shift": {"direction": "x" * 2001}}):
            try:
                a.save_scene_structure("main", scene["scene_uid"], bad, v)
                raise AssertionError("invalid scene structure accepted")
            except StorageError:
                pass
        a.save_scene_structure("main", scene["scene_uid"], None, v)
        assert "scene_structure" not in json.loads(a.get_writing_target("main", "scene", scene["scene_uid"])["state"]["metadata"])
        v = a.get_state_version("main")
        note = a.add_scene_note("main", scene["scene_uid"], "continuity", "The key is in her coat.", v)
        assert a.get_state_version("main") == v + 1
        v = a.get_state_version("main")
        beat = a.add_scene_beat("main", scene["scene_uid"], "reversal", "The witness changes their story.", v)
        assert a.get_state_version("main") == v + 1
        details = a.get_writing_target("main", "scene", scene["scene_uid"])
        assert details["notes"][0]["note_uid"] == note["note_uid"]
        assert details["beats"][0]["beat_uid"] == beat["beat_uid"]
        assert a.get_writing_target("main", "chapter", chapter["chapter_uid"])["state"]["outline_text"] == "Reveal the clue."
        audit = a.audit_writing_target("main", "scene", scene["scene_uid"])
        assert audit["scope"] == "deterministic_integrity_plus_author_declared_continuity"
        assert audit["declared_continuity_reviewed"] is True
        assert audit["semantic_continuity_checked"] is False
        assert audit["semantic_continuity_checked"] is False
        assert "candidate_parent_chain" in audit["checks"]
        assert set(audit["counts"]) == {"error", "warning", "suggestion", "info"}
        # Deterministic chronology check: scene order must not move backwards in time.
        scene2 = a.create_writing_object("main", "scene", "Later Scene", chapter["chapter_uid"])
        timeline = a.get_scene_timeline("main", chapter["chapter_uid"])
        assert timeline["scene_count"] == 2
        assert [x["scene_uid"] for x in timeline["scenes"]] == [scene["scene_uid"], scene2["scene_uid"]]
        assert timeline["scenes"][0]["note_count"] == 1
        assert timeline["scenes"][0]["beat_count"] == 1
        assert timeline["scenes"][0]["branch_status"]
        v = a.get_state_version("main")
        a.update_writing_metadata("main", "scene", scene["scene_uid"],
                                  {"story_time_anchor": "2026-01-02T12:00:00"}, v)
        v = a.get_state_version("main")
        a.update_writing_metadata("main", "scene", scene2["scene_uid"],
                                  {"story_time_anchor": "2026-01-01T12:00:00"}, v)
        chapter_audit = a.audit_writing_target("main", "chapter", chapter["chapter_uid"])
        assert any(x["code"] == "chapter_scene_time_order_conflict"
                   for x in chapter_audit["findings"])
        v = a.get_state_version("main")
        a.archive_scene_item("main", scene["scene_uid"], "note", note["note_uid"], v)
        assert a.get_state_version("main") == v + 1
        assert not a.get_writing_target("main", "scene", scene["scene_uid"])["notes"]
        failed_version = a.get_state_version("main")
        try:
            a.archive_scene_item("main", scene["scene_uid"], "note", "missing-note", failed_version)
        except StorageError as exc:
            assert "active scene item not found" in str(exc)
        else:
            raise AssertionError("archiving a missing scene note must surface StorageError")
        assert a.get_state_version("main") == failed_version
        # Optional levels: standalone Book and Chapter without Arc.
        standalone = a.create_writing_object("main", "book", "Standalone Book", project["project_uid"])
        ch2 = a.create_writing_object("main", "chapter", "Chapter without Arc", standalone["book_uid"])
        a.create_writing_object("main", "scene", "Scene two", ch2["chapter_uid"])
        # Structure is shared by all branches of the same story.
        a.ensure_branch("fork", "story-1", "fork-chat", parent="main")
        assert len(a.get_writing_hierarchy("fork")["books"]) == 2
        # Cross-story parent and duplicate project must be rejected.
        a.ensure_branch("other", "story-2", "other-chat")
        try:
            a.create_writing_object("other", "scene", "Wrong", chapter["chapter_uid"])
            raise AssertionError("cross-story hierarchy reference accepted")
        except StorageError:
            pass
        try:
            a.create_writing_object("main", "project", "Duplicate")
            raise AssertionError("duplicate project accepted")
        except StorageError:
            pass
        print("Writing hierarchy API tests passed")
    finally:
        a.close()
        for suffix in ("","-wal","-shm"):
            try: os.unlink(f.name+suffix)
            except OSError: pass


def test_branch_local_scene_and_chapter_archive_restore_with_stale_preview_guard():
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False); f.close()
    a = Adapter(f.name, REGISTRY)
    try:
        a.ensure_branch("main", "story-archive", "chat-main")
        project = a.create_writing_object("main", "project", "Archive Story")
        book = a.create_writing_object("main", "book", "Book", project["project_uid"])
        chapter = a.create_writing_object("main", "chapter", "Chapter", book["book_uid"])
        scene = a.create_writing_object("main", "scene", "Scene A", chapter["chapter_uid"])
        scene2 = a.create_writing_object("main", "scene", "Scene B", chapter["chapter_uid"])
        a.ensure_branch("fork", "story-archive", "chat-fork", parent="main")

        # Scene archive is branch-local; the fork still sees the shared structure.
        preview = a.preview_writing_lifecycle("main", "scene", scene["scene_uid"], "archive")
        assert preview["branch_local_only"] and preview["hard_delete_allowed"] is False
        assert preview["affected_scene_count"] == 1
        archived = a.set_writing_lifecycle(
            "main", "scene", scene["scene_uid"], "archive",
            preview["expected_version"], preview["preview_digest"], "Remove from this branch")
        assert archived["lifecycle_state"] == "tombstoned"
        assert a.get_state_version("main") == preview["expected_version"] + 1
        assert [x["scene_uid"] for x in a.get_writing_hierarchy("main")["scenes"]] == [scene2["scene_uid"]]
        assert {x["scene_uid"] for x in a.get_writing_hierarchy("fork")["scenes"]} == {
            scene["scene_uid"], scene2["scene_uid"]}
        assert any(x["object_type"] == "scene" and x["scene_uid"] == scene["scene_uid"]
                   for x in a.get_writing_hierarchy("main")["archived"])
        assert a.db.query("SELECT COUNT(*) AS n FROM writing_scenes WHERE scene_uid=?",
                          (scene["scene_uid"],))[0]["n"] == 1

        restore_preview = a.preview_writing_lifecycle("main", "scene", scene["scene_uid"], "restore")
        restored = a.set_writing_lifecycle(
            "main", "scene", scene["scene_uid"], "restore",
            restore_preview["expected_version"], restore_preview["preview_digest"], "Bring scene back")
        assert restored["lifecycle_state"] == "active"
        assert {x["scene_uid"] for x in a.get_writing_hierarchy("main")["scenes"]} == {
            scene["scene_uid"], scene2["scene_uid"]}

        # A chapter tombstone hides all child scenes from this branch's tree and
        # continuity index, while the fork retains its own active view.
        version = a.get_state_version("main")
        a.save_continuity_metadata("main", scene2["scene_uid"], {
            "establishes": [{"character_uid": "char_archive_test", "fact_id": "archive_fact"}]
        }, version)
        assert any(item["id"] == "char_archive_test" for item in a.get_continuity_index("main")["characters"])
        chapter_preview = a.preview_writing_lifecycle("main", "chapter", chapter["chapter_uid"], "archive")
        assert chapter_preview["affected_scene_count"] == 2
        a.set_writing_lifecycle(
            "main", "chapter", chapter["chapter_uid"], "archive",
            chapter_preview["expected_version"], chapter_preview["preview_digest"], "Archive chapter")
        assert a.get_writing_hierarchy("main")["chapters"] == []
        assert a.get_writing_hierarchy("main")["scenes"] == []
        assert len(a.get_writing_hierarchy("main")["archived"]) == 1
        assert len(a.get_writing_hierarchy("fork")["chapters"]) == 1
        assert len(a.get_writing_hierarchy("fork")["scenes"]) == 2
        # A fork created after archiving must inherit the tombstones rather than
        # accidentally resurrecting shared Scene rows.
        a.ensure_branch("fork-after-archive", "story-archive", "chat-fork-after", parent="main")
        assert a.get_writing_hierarchy("fork-after-archive")["chapters"] == []
        assert a.get_writing_hierarchy("fork-after-archive")["scenes"] == []
        assert a.get_continuity_index("main")["characters"] == []

        # Any intervening branch mutation invalidates the previously issued preview.
        restore_preview = a.preview_writing_lifecycle("main", "chapter", chapter["chapter_uid"], "restore")
        a.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid='main'")
        a.db.commit()
        try:
            a.set_writing_lifecycle(
                "main", "chapter", chapter["chapter_uid"], "restore",
                restore_preview["expected_version"], restore_preview["preview_digest"], "Stale restore")
        except Exception as exc:
            assert "changed" in str(exc).lower() or "stale" in str(exc).lower()
        else:
            raise AssertionError("stale archive preview must not be accepted")

        restore_preview = a.preview_writing_lifecycle("main", "chapter", chapter["chapter_uid"], "restore")
        a.set_writing_lifecycle(
            "main", "chapter", chapter["chapter_uid"], "restore",
            restore_preview["expected_version"], restore_preview["preview_digest"], "Restore chapter")
        assert [x["chapter_uid"] for x in a.get_writing_hierarchy("main")["chapters"]] == [chapter["chapter_uid"]]
        assert {x["scene_uid"] for x in a.get_writing_hierarchy("main")["scenes"]} == {
            scene["scene_uid"], scene2["scene_uid"]}
        assert a.get_writing_hierarchy("fork-after-archive")["chapters"] == []
        assert a.get_writing_hierarchy("fork-after-archive")["scenes"] == []
    finally:
        a.close()
        for suffix in ("", "-wal", "-shm"):
            try: os.unlink(f.name + suffix)
            except OSError: pass


def test_cross_parent_move_rolls_back_when_rollup_reconciliation_fails():
    from unittest.mock import patch
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False); f.close()
    a = Adapter(f.name, REGISTRY)
    try:
        a.ensure_branch("main", "story-move-rollback", "chat")
        p = a.create_writing_object("main", "project", "Project")
        b = a.create_writing_object("main", "book", "Book", p["project_uid"])
        c1 = a.create_writing_object("main", "chapter", "A", b["book_uid"])
        c2 = a.create_writing_object("main", "chapter", "B", b["book_uid"])
        s1 = a.create_writing_object("main", "scene", "One", c1["chapter_uid"])
        s2 = a.create_writing_object("main", "scene", "Two", c2["chapter_uid"])
        a.ensure_branch("fork", "story-move-rollback", "fork-chat", parent="main")
        v = a.get_state_version("main")
        def durable():
            return ([tuple(row) for row in a.db.query(
                "SELECT scene_uid,chapter_uid,scene_number,order_index FROM writing_scenes ORDER BY scene_uid")],
                [tuple(row) for row in a.db.query(
                "SELECT branch_uid,state_version FROM branches ORDER BY branch_uid")],
                a.db.query("SELECT COUNT(*) AS n FROM writing_audit")[0]["n"])
        before = durable()
        calls = []
        def fail_second(*args):
            calls.append(args)
            if len(calls) == 2:
                raise RuntimeError("injected rollup failure")
            return {"status": "waiting_for_sources"}
        with patch.object(a, "_schedule_chapter_rollup_in_transaction", side_effect=fail_second):
            try:
                a.move_writing_object("main", "scene", s1["scene_uid"],
                                      "chapter", c2["chapter_uid"], 1, v, "rollback test")
            except RuntimeError as exc:
                assert str(exc) == "injected rollup failure"
            else:
                raise AssertionError("injected failure did not abort move")
        assert len(calls) == 2
        assert durable() == before, "move, branch version or audit survived rollback"
        assert [x["scene_uid"] for x in a.get_writing_hierarchy("fork")["scenes"]] == [
            s1["scene_uid"], s2["scene_uid"]]
    finally:
        a.close()
        for suffix in ("", "-wal", "-shm"):
            try: os.unlink(f.name + suffix)
            except OSError: pass


def test_branch_local_scene_placements_end_to_end():
    from novelforge_adapter.placement_backfill import prepare_placement_table
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False); f.close()
    a = Adapter(f.name, REGISTRY)
    try:
        a.ensure_branch("main", "story-placement", "main-chat")
        project = a.create_writing_object("main", "project", "Placement Story")
        book = a.create_writing_object("main", "book", "Book", project["project_uid"])
        c1 = a.create_writing_object("main", "chapter", "Chapter One", book["book_uid"])
        c2 = a.create_writing_object("main", "chapter", "Chapter Two", book["book_uid"])
        s1 = a.create_writing_object("main", "scene", "Scene One", c1["chapter_uid"])
        s2 = a.create_writing_object("main", "scene", "Scene Two", c1["chapter_uid"])
        a.ensure_branch("fork", "story-placement", "fork-chat", parent="main")

        a.db.begin()
        try:
            self_count = prepare_placement_table(a.db)
            assert self_count == 4
            a.db.commit()
        except Exception:
            a.db.rollback()
            raise

        legacy_before = tuple(a.db.query(
            "SELECT chapter_uid,order_index,scene_number FROM writing_scenes WHERE scene_uid=?",
            (s2["scene_uid"],))[0])
        version = a.get_state_version("main")
        moved = a.move_writing_object(
            "main","scene",s2["scene_uid"],"chapter",c2["chapter_uid"],0,
            version,"Move only in the parent branch")
        assert moved["moved"] is True
        assert tuple(a.db.query(
            "SELECT chapter_uid,order_index,scene_number FROM writing_scenes WHERE scene_uid=?",
            (s2["scene_uid"],))[0]) == legacy_before

        parent_tree = a.get_writing_hierarchy("main")
        fork_tree = a.get_writing_hierarchy("fork")
        parent_scene_chapters = {row["scene_uid"]:row["chapter_uid"] for row in parent_tree["scenes"]}
        fork_scene_chapters = {row["scene_uid"]:row["chapter_uid"] for row in fork_tree["scenes"]}
        assert parent_scene_chapters[s2["scene_uid"]] == c2["chapter_uid"]
        assert fork_scene_chapters[s2["scene_uid"]] == c1["chapter_uid"]
        assert [row["scene_uid"] for row in a.get_scene_timeline("main",c1["chapter_uid"])["scenes"]] == [s1["scene_uid"]]
        assert [row["scene_uid"] for row in a.get_scene_timeline("main",c2["chapter_uid"])["scenes"]] == [s2["scene_uid"]]
        assert [row["scene_uid"] for row in a.get_scene_timeline("fork",c1["chapter_uid"])["scenes"]] == [
            s1["scene_uid"],s2["scene_uid"]]

        preview = a.preview_writing_lifecycle("main","scene",s2["scene_uid"],"archive")
        a.set_writing_lifecycle("main","scene",s2["scene_uid"],"archive",
            preview["expected_version"],preview["preview_digest"],"Archive in parent only")
        assert all(row["scene_uid"]!=s2["scene_uid"] for row in a.get_writing_hierarchy("main")["scenes"])
        assert any(row["scene_uid"]==s2["scene_uid"] for row in a.get_writing_hierarchy("fork")["scenes"])
        restored = a.preview_writing_lifecycle("main","scene",s2["scene_uid"],"restore")
        a.set_writing_lifecycle("main","scene",s2["scene_uid"],"restore",
            restored["expected_version"],restored["preview_digest"],"Restore in parent")
        assert {row["scene_uid"] for row in a.get_writing_hierarchy("main")["scenes"]} == {
            s1["scene_uid"],s2["scene_uid"]}

        # Chapter lifecycle cascades only through the owning branch placements;
        # the fork keeps its own chapter tree and active scenes.
        chapter_preview = a.preview_writing_lifecycle(
            "main","chapter",c1["chapter_uid"],"archive")
        a.set_writing_lifecycle(
            "main","chapter",c1["chapter_uid"],"archive",
            chapter_preview["expected_version"],chapter_preview["preview_digest"],
            "Archive chapter in parent only")
        assert all(row["scene_uid"] != s1["scene_uid"]
                   for row in a.get_writing_hierarchy("main")["scenes"])
        assert {row["scene_uid"] for row in a.get_writing_hierarchy("fork")["scenes"]} == {
            s1["scene_uid"],s2["scene_uid"]}
        chapter_restore = a.preview_writing_lifecycle(
            "main","chapter",c1["chapter_uid"],"restore")
        a.set_writing_lifecycle(
            "main","chapter",c1["chapter_uid"],"restore",
            chapter_restore["expected_version"],chapter_restore["preview_digest"],
            "Restore chapter in parent")
        assert {row["scene_uid"] for row in a.get_writing_hierarchy("main")["scenes"]} == {
            s1["scene_uid"],s2["scene_uid"]}

        a.ensure_branch("child-after-move","story-placement","child-chat",parent="main")
        child_chapters = {row["scene_uid"]:row["chapter_uid"]
                          for row in a.get_writing_hierarchy("child-after-move")["scenes"]}
        assert child_chapters[s2["scene_uid"]] == c2["chapter_uid"]

        s3 = a.create_writing_object("main","scene","Scene Three",c1["chapter_uid"])
        for branch in ("main","fork","child-after-move"):
            assert s3["scene_uid"] in {
                row["scene_uid"] for row in a.get_writing_hierarchy(branch)["scenes"]}
        a.ensure_branch("root-after-placement","story-placement","root-chat")
        assert {row["scene_uid"] for row in a.get_writing_hierarchy("root-after-placement")["scenes"]} == {
            s1["scene_uid"],s2["scene_uid"],s3["scene_uid"]}
    finally:
        a.close()
        for suffix in ("","-wal","-shm"):
            try: os.unlink(f.name+suffix)
            except OSError: pass


if __name__ == "__main__":
    test_writing_hierarchy_api()


load_tests = make_load_tests()
