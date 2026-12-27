"""Real Adapter regressions for accepted-writing retrieval visibility."""
import os
import tempfile

from novelforge_adapter import Adapter
from novelforge_runtime.retrieval_boundary import RetrievalScope
from novelforge_runtime.retrieval_writing_bridge import (
    materialize_writing, resolve_writing_ref,
)

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


def make_adapter():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    adapter = Adapter(path, REGISTRY)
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
    from novelforge_adapter.placement_backfill import initialize_branch_placements
    initialize_branch_placements(adapter.db, "main")
    db.commit()
    return adapter, path


def cleanup(adapter, path):
    adapter.close()
    for suffix in ("", "-wal", "-shm"):
        try:
            os.unlink(path + suffix)
        except OSError:
            pass


def build_sources(adapter):
    scene = adapter.create_draft(
        "main", "scene", "sc1", "Accepted scene manuscript.", adapter.get_state_version("main"))
    adapter.accept_draft("main", "scene", "sc1", scene["draft_uid"],
                         adapter.get_state_version("main"))
    chapter = adapter.create_draft(
        "main", "chapter", "ch1", "Accepted chapter manuscript.", adapter.get_state_version("main"))
    adapter.accept_draft("main", "chapter", "ch1", chapter["draft_uid"],
                         adapter.get_state_version("main"))
    for kind, draft in (("scene_draft", scene), ("chapter_draft", chapter)):
        policy = adapter.inspect_source_policy("main", kind, draft["draft_uid"])
        adapter.set_source_policy(
            "main", kind, draft["draft_uid"], visibility="character",
            epistemic_role="character_belief", known_by=["pov"], actor="test",
            expected_revision=0, expected_source_hash=policy["source_hash"])
    scene_summary = adapter.put_summary_projection(
        "main", "scene", "sc1", "one_line", scene["draft_uid"], scene["content_hash"],
        adapter.get_state_version("main"), "Current scene synopsis", reconcile_rollup=False)
    chapter_summary = adapter.put_summary_projection(
        "main", "chapter", "ch1", "detailed", chapter["draft_uid"], chapter["content_hash"],
        adapter.get_state_version("main"), "Current chapter synopsis", reconcile_rollup=False)
    return scene, chapter, scene_summary, chapter_summary


def test_only_current_accepted_drafts_and_summaries_materialize():
    adapter, path = make_adapter()
    try:
        scene, chapter, scene_summary, chapter_summary = build_sources(adapter)
        candidate = adapter.create_draft(
            "main", "scene", "sc1", "Unaccepted alternative.", adapter.get_state_version("main"))
        scope = RetrievalScope("main", "pov", adapter.get_state_version("main"))
        refs = [
            resolve_writing_ref(adapter, scope, "scene_draft", scene["draft_uid"]),
            resolve_writing_ref(adapter, scope, "chapter_draft", chapter["draft_uid"]),
            resolve_writing_ref(adapter, scope, "scene_summary", scene_summary["summary_uid"]),
            resolve_writing_ref(adapter, scope, "chapter_summary", chapter_summary["summary_uid"]),
        ]
        assert all(refs)
        assert resolve_writing_ref(adapter, scope, "scene_draft", candidate["draft_uid"]) is None
        result = materialize_writing(adapter, scope, [(ref, ("fts",)) for ref in refs])
        assert {item.text for item in result} == {
            "Accepted scene manuscript.", "Accepted chapter manuscript.",
            "Current scene synopsis", "Current chapter synopsis",
        }
    finally:
        cleanup(adapter, path)


def test_replaced_accepted_source_invalidates_old_draft_and_summary_refs():
    adapter, path = make_adapter()
    try:
        scene, _, scene_summary, _ = build_sources(adapter)
        scope = RetrievalScope("main", "pov", adapter.get_state_version("main"))
        old_draft = resolve_writing_ref(adapter, scope, "scene_draft", scene["draft_uid"])
        old_summary = resolve_writing_ref(adapter, scope, "scene_summary", scene_summary["summary_uid"])
        replacement = adapter.create_draft(
            "main", "scene", "sc1", "Replacement manuscript.", adapter.get_state_version("main"))
        adapter.accept_draft("main", "scene", "sc1", replacement["draft_uid"],
                             adapter.get_state_version("main"))
        fresh = RetrievalScope("main", "pov", adapter.get_state_version("main"))
        assert resolve_writing_ref(adapter, fresh, "scene_draft", scene["draft_uid"]) is None
        assert resolve_writing_ref(adapter, fresh, "scene_summary", scene_summary["summary_uid"]) is None
        assert materialize_writing(adapter, scope, [(old_draft, ("fts",)), (old_summary, ("fts",))]) == ()
    finally:
        cleanup(adapter, path)


def test_scene_archive_and_restore_recheck_draft_and_summary_visibility():
    adapter, path = make_adapter()
    try:
        scene, _, scene_summary, _ = build_sources(adapter)
        scope = RetrievalScope("main", "pov", adapter.get_state_version("main"))
        draft_ref = resolve_writing_ref(adapter, scope, "scene_draft", scene["draft_uid"])
        summary_ref = resolve_writing_ref(adapter, scope, "scene_summary", scene_summary["summary_uid"])
        adapter.archive_scene("main", "sc1", adapter.get_state_version("main"))
        archived_scope = RetrievalScope("main", "pov", adapter.get_state_version("main"))
        assert resolve_writing_ref(adapter, archived_scope, "scene_draft", scene["draft_uid"]) is None
        assert resolve_writing_ref(adapter, archived_scope, "scene_summary", scene_summary["summary_uid"]) is None
        assert materialize_writing(adapter, scope, [(draft_ref, ("fts",))]) == ()
        adapter.restore_scene("main", "sc1", adapter.get_state_version("main"))
        restored_scope = RetrievalScope("main", "pov", adapter.get_state_version("main"))
        assert resolve_writing_ref(adapter, restored_scope, "scene_draft", scene["draft_uid"]) is not None
        assert resolve_writing_ref(adapter, restored_scope, "scene_summary", scene_summary["summary_uid"]) is not None
    finally:
        cleanup(adapter, path)


def test_parent_reference_cannot_be_materialized_in_fork():
    adapter, path = make_adapter()
    try:
        scene, _, _, _ = build_sources(adapter)
        parent_scope = RetrievalScope("main", "pov", adapter.get_state_version("main"))
        parent_ref = resolve_writing_ref(adapter, parent_scope, "scene_draft", scene["draft_uid"])
        adapter.ensure_branch("child", "story", "chat-child", parent="main")
        child_scope = RetrievalScope("child", "pov", adapter.get_state_version("child"))
        assert materialize_writing(adapter, child_scope, [(parent_ref, ("fts",))]) == ()
    finally:
        cleanup(adapter, path)


def test_open_snapshot_is_stable_during_second_connection_write():
    adapter, path = make_adapter()
    other = Adapter(path, REGISTRY)
    try:
        scene, _, _, _ = build_sources(adapter)
        scope = RetrievalScope("main", "pov", adapter.get_state_version("main"))
        ref = resolve_writing_ref(adapter, scope, "scene_draft", scene["draft_uid"])
        with adapter.db.read_snapshot():
            adapter.db.query("SELECT state_version FROM branches WHERE branch_uid='main'")
            other.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid='main'")
            inside = materialize_writing(adapter, scope, [(ref, ("fts",))])
            assert len(inside) == 1 and inside[0].text == "Accepted scene manuscript."
        assert materialize_writing(adapter, scope, [(ref, ("fts",))]) == ()
    finally:
        other.close()
        cleanup(adapter, path)

if __name__ == "__main__":
    import unittest

    suite = unittest.TestSuite(
        unittest.FunctionTestCase(test, description=test.__name__)
        for test in (
            test_only_current_accepted_drafts_and_summaries_materialize,
            test_replaced_accepted_source_invalidates_old_draft_and_summary_refs,
            test_scene_archive_and_restore_recheck_draft_and_summary_visibility,
            test_parent_reference_cannot_be_materialized_in_fork,
            test_open_snapshot_is_stable_during_second_connection_write,
        )
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


def test_retrieval_bridge_fails_closed_without_current_source_policy():
    adapter, path = make_adapter()
    try:
        scene, _, _, _ = build_sources(adapter)
        scope = RetrievalScope("main", "pov", adapter.get_state_version("main"))
        adapter.db.exec(
            "DELETE FROM writing_source_policies WHERE branch_uid=? AND source_kind='scene_draft' AND source_uid=?",
            ("main", scene["draft_uid"]))
        assert resolve_writing_ref(adapter, scope, "scene_draft", scene["draft_uid"]) is None
    finally:
        cleanup(adapter, path)
