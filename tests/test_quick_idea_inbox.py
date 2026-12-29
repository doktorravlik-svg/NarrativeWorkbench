"""Quick Idea Inbox tests: Candidate-backed, branch scoped, explicit promotion."""
import os
import tempfile
import hashlib

from novelforge_adapter import Adapter, StorageError, VersionConflict, SCHEMA_VERSION

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


def setup():
    handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    handle.close()
    adapter = Adapter(handle.name, REGISTRY)
    adapter.ensure_branch("branch-a", "story-a", "chat-a")
    db = adapter.db.conn
    db.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
               ("p1", "story-a", "Project", "", "{}", 1, 1))
    db.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
               ("b1", "p1", None, "Book", 0, "planned", "{}", 1, 1))
    db.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
               ("ch1", "b1", None, 1, 0, "Chapter", "planned", None, None, None, "{}", 1, 1))
    db.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
               ("sc1", "ch1", 1, 0, "Scene", "planned", "char-a", None, None, "{}", 1, 1))
    db.commit()
    # The fixture uses direct SQL for the shared hierarchy; initialize the
    # required branch-local projection before a second Adapter verifies schema.
    from novelforge_adapter.placement_backfill import initialize_branch_placements
    initialize_branch_placements(adapter.db, "branch-a")
    adapter.db.commit()
    return adapter, handle.name


def cleanup(adapter, path):
    adapter.close()
    for suffix in ("", "-wal", "-shm"):
        try:
            os.unlink(path + suffix)
        except OSError:
            pass


def test_quick_idea_capture_list_and_explicit_idempotent_scene_promotion():
    adapter, path = setup()
    try:
        captured = adapter.capture_quick_idea(
            "branch-a", "A hidden letter", "The letter reveals a false alliance.",
            category="plot", target_type="scene", target_uid="sc1",
            expected_version=adapter.get_state_version("branch-a"))
        draft_uid = captured["draft"]["draft_uid"]
        items = adapter.list_quick_ideas("branch-a")
        assert len(items) == 1 and items[0]["draft_uid"] == draft_uid
        assert items[0]["draft_metadata"]["category"] == "plot"
        assert items[0]["draft_metadata"]["linked_target_type"] == "scene"
        assert items[0]["draft_metadata"]["linked_target_uid"] == "sc1"
        assert adapter.db.query("SELECT COUNT(*) AS n FROM ledger")[0]["n"] == 0
        promoted = adapter.promote_quick_idea_to_scene_note(
            "branch-a", draft_uid, "sc1", adapter.get_state_version("branch-a"))
        assert promoted["promoted"] and not promoted["duplicate"]
        again = adapter.promote_quick_idea_to_scene_note(
            "branch-a", draft_uid, "sc1", adapter.get_state_version("branch-a"))
        assert again["promoted"] and again["duplicate"]
        assert adapter.db.query(
            "SELECT COUNT(*) AS n FROM writing_scene_notes WHERE branch_uid='branch-a' "
            "AND scene_uid='sc1' AND note_type='quick_idea'") [0]["n"] == 1
        # Promotion copies to a Scene Note; the immutable inbox Candidate remains.
        assert adapter.db.query("SELECT status FROM writing_freeform_drafts WHERE draft_uid=?",
                                (draft_uid,))[0]["status"] == "candidate"
        assert len(adapter.list_quick_ideas("branch-a")) == 1
    finally:
        cleanup(adapter, path)


def test_quick_idea_validation_and_branch_isolation():
    adapter, path = setup()
    try:
        try:
            adapter.capture_quick_idea("branch-a", "", "content")
            raise AssertionError("empty title must fail")
        except StorageError:
            pass
        try:
            adapter.capture_quick_idea("branch-a", "Foreign link", "Must reject.",
                                       target_type="scene", target_uid="missing")
            raise AssertionError("unknown linked target must fail")
        except StorageError:
            pass
        adapter.capture_quick_idea("branch-a", "A clue", "A clue appears.", category="research")
        adapter.ensure_branch("other", "story-other", "chat-other")
        assert adapter.list_quick_ideas("other") == []
    finally:
        cleanup(adapter, path)


def test_quick_idea_archive_restore_is_audited_idempotent_and_version_locked():
    adapter, path = setup()
    try:
        captured = adapter.capture_quick_idea(
            "branch-a", "An old signal", "A signal returns after many years.",
            category="plot", expected_version=adapter.get_state_version("branch-a"))
        draft_uid = captured["draft"]["draft_uid"]
        before = adapter.db.query(
            "SELECT content,content_hash FROM writing_freeform_drafts WHERE draft_uid=?",
            (draft_uid,))[0]
        version = adapter.get_state_version("branch-a")
        archived = adapter.archive_quick_idea("branch-a", draft_uid, version)
        assert archived["archived"] and not archived["duplicate"]
        assert archived["draft"]["status"] == "archived"
        assert archived["state_version"] == version + 1
        after_archive_version = adapter.get_state_version("branch-a")
        duplicate_archive = adapter.archive_quick_idea("branch-a", draft_uid, after_archive_version)
        assert duplicate_archive["duplicate"]
        assert adapter.get_state_version("branch-a") == after_archive_version
        assert adapter.list_quick_ideas("branch-a")[0]["status"] == "archived"
        unchanged = adapter.db.query(
            "SELECT content,content_hash FROM writing_freeform_drafts WHERE draft_uid=?",
            (draft_uid,))[0]
        assert dict(unchanged) == dict(before), "archive must not mutate immutable Candidate content"
        actions = [row["action"] for row in adapter.db.query(
            "SELECT action FROM writing_freeform_audit WHERE draft_uid=? ORDER BY created_at,audit_uid",
            (draft_uid,))]
        assert actions[-1] == "archived"
        restored = adapter.restore_quick_idea("branch-a", draft_uid, after_archive_version)
        assert restored["restored"] and not restored["duplicate"]
        assert restored["draft"]["status"] == "candidate"
        restored_version = adapter.get_state_version("branch-a")
        duplicate_restore = adapter.restore_quick_idea("branch-a", draft_uid, restored_version)
        assert duplicate_restore["duplicate"]
        assert adapter.get_state_version("branch-a") == restored_version
        assert adapter.list_quick_ideas("branch-a")[0]["status"] == "candidate"
        actions = [row["action"] for row in adapter.db.query(
            "SELECT action FROM writing_freeform_audit WHERE draft_uid=? ORDER BY created_at,audit_uid",
            (draft_uid,))]
        assert actions[-2:] == ["archived", "restored"]
        assert adapter.db.query(
            "SELECT COUNT(*) AS n FROM fts_narrative WHERE source_kind='freeform_draft' AND source_uid=?",
            (draft_uid,))[0]["n"] == 0
        try:
            adapter.archive_quick_idea("branch-a", draft_uid, restored_version - 1)
            raise AssertionError("stale branch version must fail")
        except VersionConflict:
            pass
        try:
            adapter.db.exec("UPDATE writing_freeform_audit SET reason='tampered' WHERE draft_uid=?", (draft_uid,))
            raise AssertionError("append-only audit must reject updates")
        except Exception as exc:
            assert "append-only" in str(exc).lower()
    finally:
        cleanup(adapter, path)


def test_quick_idea_archive_cannot_archive_accepted_pointer():
    adapter, path = setup()
    try:
        captured = adapter.capture_quick_idea(
            "branch-a", "Accepted thought", "This is an accepted draft.",
            expected_version=adapter.get_state_version("branch-a"))
        draft_uid = captured["draft"]["draft_uid"]
        document_uid = captured["document"]["document_uid"]
        accepted = adapter.accept_freeform_draft(
            "branch-a", document_uid, draft_uid, adapter.get_state_version("branch-a"))
        assert accepted["status"] == "accepted"
        pointer = adapter.db.query(
            "SELECT accepted_draft_uid FROM writing_freeform_state WHERE branch_uid='branch-a' AND document_uid=?",
            (document_uid,))[0]["accepted_draft_uid"]
        try:
            adapter.archive_quick_idea("branch-a", draft_uid, adapter.get_state_version("branch-a"))
            raise AssertionError("accepted Quick Idea pointer must not be archived")
        except StorageError:
            pass
        assert adapter.db.query(
            "SELECT accepted_draft_uid FROM writing_freeform_state WHERE branch_uid='branch-a' AND document_uid=?",
            (document_uid,))[0]["accepted_draft_uid"] == pointer == draft_uid
        assert adapter.db.query(
            "SELECT status FROM writing_freeform_drafts WHERE draft_uid=?", (draft_uid,))[0]["status"] == "accepted"
    finally:
        cleanup(adapter, path)


def test_schema_0119_migrates_existing_freeform_audit_rows():
    adapter, path = setup()
    try:
        captured = adapter.capture_quick_idea(
            "branch-a", "Migration marker", "Keep the historical audit rows.",
            expected_version=adapter.get_state_version("branch-a"))
        draft_uid = captured["draft"]["draft_uid"]
        old_count = adapter.db.query(
            "SELECT COUNT(*) AS n FROM writing_freeform_audit")[0]["n"]
        # Recreate the pre-0.1.19 audit CHECK exactly, then let Adapter startup
        # perform the real forward migration against an existing database.
        adapter.db.exec("DROP INDEX IF EXISTS idx_freeform_audit_branch_document")
        adapter.db.exec("DROP TRIGGER IF EXISTS trg_freeform_audit_immutable_update")
        adapter.db.exec("DROP TRIGGER IF EXISTS trg_freeform_audit_immutable_delete")
        adapter.db.exec("DROP TRIGGER IF EXISTS trg_freeform_draft_status_transition")
        adapter.db.exec(
            "CREATE TABLE writing_freeform_audit_legacy ("
            "audit_uid TEXT PRIMARY KEY,branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,"
            "document_uid TEXT NOT NULL REFERENCES writing_freeform_documents(document_uid) ON DELETE RESTRICT,"
            "draft_uid TEXT,action TEXT NOT NULL CHECK(action IN "
            "('document_created','candidate_created','patch_created','reviewed','rejected','accepted','fork_baseline')),"
            "before_hash TEXT,after_hash TEXT,reason TEXT NOT NULL DEFAULT '',actor TEXT NOT NULL DEFAULT 'user',"
            "source_message_uid TEXT,source_swipe_uid TEXT,source_revision INTEGER,"
            "is_baseline INTEGER NOT NULL DEFAULT 0 CHECK(is_baseline IN (0,1)),created_at INTEGER NOT NULL,"
            "FOREIGN KEY(branch_uid,document_uid,draft_uid) REFERENCES "
            "writing_freeform_drafts(branch_uid,document_uid,draft_uid) ON DELETE RESTRICT)")
        adapter.db.exec(
            "INSERT INTO writing_freeform_audit_legacy SELECT * FROM writing_freeform_audit")
        adapter.db.exec("DROP TABLE writing_freeform_audit")
        adapter.db.exec("ALTER TABLE writing_freeform_audit_legacy RENAME TO writing_freeform_audit")
        # Simulate a genuine 0.1.18 schema: placement table, migration-owned
        # sync/owner/identity triggers and projection index did not exist yet.
        for trigger in (
            "trg_writing_scene_placement_state_ai",
            "trg_writing_scene_placement_state_au",
            "trg_writing_scene_placement_owner_insert",
            "trg_writing_scene_placement_owner_update",
            "trg_writing_scene_placement_identity_immutable",
        ):
            adapter.db.exec("DROP TRIGGER IF EXISTS " + trigger)
        adapter.db.exec("DROP INDEX IF EXISTS idx_writing_scene_placements_branch_chapter_order")
        adapter.db.exec("DROP TABLE writing_scene_placements")
        adapter.db.exec("DROP TABLE chapter_rollup_sources")
        adapter.db.exec("DROP TABLE chapter_rollup_projections")
        adapter.db.exec("UPDATE meta SET value='0.1.18' WHERE key='schema_version'")
        adapter.close()
        adapter = Adapter(path, REGISTRY)
        assert adapter.db.query(
            "SELECT value FROM meta WHERE key='schema_version'")[0]["value"] == SCHEMA_VERSION
        assert adapter.db.query(
            "SELECT COUNT(*) AS n FROM writing_freeform_audit")[0]["n"] == old_count
        assert adapter.db.query(
            "SELECT COUNT(*) AS n FROM writing_freeform_audit WHERE draft_uid=? AND action='candidate_created'",
            (draft_uid,))[0]["n"] == 1
        migrated = adapter.archive_quick_idea(
            "branch-a", draft_uid, adapter.get_state_version("branch-a"))
        assert migrated["archived"] and migrated["draft"]["status"] == "archived"
        assert not adapter.db.query("PRAGMA foreign_key_check")
    finally:
        cleanup(adapter, path)


def test_quick_idea_capture_serializes_across_independent_adapter_connections():
    """Two SQLiteStore instances must not both consume the same branch version."""
    import threading

    adapter_a, path = setup()
    adapter_b = Adapter(path, REGISTRY)
    barrier = threading.Barrier(2)
    outcomes = []
    expected = adapter_a.get_state_version("branch-a")

    def capture(adapter, title):
        barrier.wait(timeout=5)
        try:
            result = adapter.capture_quick_idea(
                "branch-a", title, "Concurrent capture must be version serialized.",
                expected_version=expected)
            outcomes.append(("created", result["draft"]["draft_uid"]))
        except VersionConflict:
            outcomes.append(("conflict", None))

    threads = [
        threading.Thread(target=capture, args=(adapter_a, "Concurrent idea A")),
        threading.Thread(target=capture, args=(adapter_b, "Concurrent idea B")),
    ]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
        assert all(not thread.is_alive() for thread in threads), "capture threads did not finish"
        assert sorted(kind for kind, _ in outcomes) == ["conflict", "created"]
        assert len(adapter_a.list_quick_ideas("branch-a")) == 1
        assert adapter_a.get_state_version("branch-a") == expected + 1
    finally:
        adapter_b.close()
        cleanup(adapter_a, path)




def _accepted_summary(adapter, branch_uid, target_type, target_uid, draft_uid):
    if target_type == "scene" and not adapter.db.query(
            "SELECT 1 FROM writing_scene_placements WHERE branch_uid=? AND scene_uid=?",
            (branch_uid,target_uid)):
        # Some legacy lineage tests add shared scenes through direct SQL.
        # Bring every branch in that story up to the placement invariant before
        # the normal Draft acceptance path exercises the canonical reader.
        from novelforge_adapter.common import now_ts
        from novelforge_adapter.placement_backfill import insert_scene_placements_all_branches
        physical = adapter.db.query(
            "SELECT chapter_uid FROM writing_scenes WHERE scene_uid=?", (target_uid,))
        if len(physical) != 1:
            raise AssertionError("scene fixture is missing or ambiguous")
        adapter.db.begin()
        try:
            insert_scene_placements_all_branches(
                adapter.db,target_uid,physical[0]["chapter_uid"],updated_at=now_ts())
            adapter.db.commit()
        except Exception:
            adapter.db.rollback()
            raise
    content = "Accepted source for " + draft_uid
    draft = adapter.create_draft(
        branch_uid, target_type, target_uid, content,
        adapter.get_state_version(branch_uid),
        reason="create accepted summary source")
    accepted = adapter.accept_draft(
        branch_uid, target_type, target_uid, draft["draft_uid"],
        adapter.get_state_version(branch_uid),
        reason="accept summary source")
    result = adapter.put_summary_projection(
        branch_uid, target_type, target_uid, "one_line", accepted["draft"]["draft_uid"],
        accepted["draft"]["content_hash"], adapter.get_state_version(branch_uid),
        "Summary for " + draft_uid)
    return result["summary_uid"]


def test_summary_lineage_rejects_cross_branch_link():
    adapter, path = setup()
    try:
        adapter.ensure_branch("branch-b", "story-b", "chat-b")
        parent = _accepted_summary(adapter, "branch-a", "chapter", "ch1", "chapter-a")
        adapter.db.exec("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                        ("p2", "story-b", "Other Project", "", "{}", 1, 1))
        adapter.db.exec("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                        ("b2", "p2", None, "Other Book", 0, "planned", "{}", 1, 1))
        adapter.db.exec("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        ("ch-b", "b2", None, 1, 0, "Other Chapter", "planned", None, None, None, "{}", 1, 1))
        adapter.db.exec("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        ("sc-b", "ch-b", 1, 0, "Other Scene", "planned", None, None, None, "{}", 1, 1))
        child = _accepted_summary(adapter, "branch-b", "scene", "sc-b", "scene-b")
        try:
            adapter.link_summary_lineage(parent, child)
            raise AssertionError("cross-branch summary lineage must fail")
        except StorageError:
            pass
    finally:
        cleanup(adapter, path)


def test_summary_lineage_rejects_scene_outside_chapter():
    adapter, path = setup()
    try:
        adapter.db.exec(
            "INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("ch2", "b1", None, 2, 1, "Other Chapter", "planned", None, None, None, "{}", 1, 1))
        adapter.db.exec(
            "INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("sc2", "ch2", 1, 0, "Other Scene", "planned", None, None, None, "{}", 1, 1))
        parent = _accepted_summary(adapter, "branch-a", "chapter", "ch1", "chapter-a")
        child = _accepted_summary(adapter, "branch-a", "scene", "sc2", "scene-other")
        try:
            adapter.link_summary_lineage(parent, child)
            raise AssertionError("scene from another chapter must fail lineage validation")
        except StorageError:
            pass
    finally:
        cleanup(adapter, path)


def test_summary_lineage_rejects_cycle():
    adapter, path = setup()
    try:
        parent = _accepted_summary(adapter, "branch-a", "chapter", "ch1", "chapter-a")
        child = _accepted_summary(adapter, "branch-a", "scene", "sc1", "scene-a")
        adapter.db.exec(
            "INSERT INTO memory_summary_lineage(parent_summary_uid,child_summary_uid,created_at) VALUES(?,?,1)",
            (child, parent))
        try:
            adapter.link_summary_lineage(parent, child)
            raise AssertionError("cycle in summary lineage must fail")
        except StorageError:
            pass
    finally:
        cleanup(adapter, path)


def test_stale_scene_summary_invalidates_linked_chapter_summary():
    adapter, path = setup()
    try:
        parent = _accepted_summary(adapter, "branch-a", "chapter", "ch1", "chapter-a")
        child = _accepted_summary(adapter, "branch-a", "scene", "sc1", "scene-a")
        adapter.link_summary_lineage(parent, child)
        # Accepted draft history is immutable: resolve the real current
        # accepted pointer from the branch/object state before creating a child.
        accepted_state = adapter.db.query(
            "SELECT accepted_draft_uid FROM writing_object_state "
            "WHERE branch_uid=? AND object_type='scene' AND object_uid=?",
            ("branch-a", "sc1"))
        assert accepted_state and accepted_state[0]["accepted_draft_uid"]
        replacement = adapter.create_draft(
            "branch-a", "scene", "sc1", "A new accepted scene revision.",
            adapter.get_state_version("branch-a"),
            parent_draft_uid=accepted_state[0]["accepted_draft_uid"],
            reason="replace accepted source for summary freshness regression")
        adapter.accept_draft(
            "branch-a", "scene", "sc1", replacement["draft_uid"],
            adapter.get_state_version("branch-a"),
            reason="accept replacement scene revision")
        ready = adapter.get_summary_projection("branch-a", "scene", "sc1", "one_line")
        statuses = adapter.db.query(
            "SELECT summary_uid,status FROM memory_summaries WHERE summary_uid IN (?,?)",
            (parent, child))
        state = {row["summary_uid"]: row["status"] for row in statuses}
        assert ready == []
        assert state == {parent: "stale", child: "stale"}
    finally:
        cleanup(adapter, path)


if __name__ == "__main__":
    test_quick_idea_capture_list_and_explicit_idempotent_scene_promotion()
    test_quick_idea_validation_and_branch_isolation()
    test_quick_idea_archive_restore_is_audited_idempotent_and_version_locked()
    test_quick_idea_archive_cannot_archive_accepted_pointer()
    test_schema_0119_migrates_existing_freeform_audit_rows()
    test_quick_idea_capture_serializes_across_independent_adapter_connections()
    test_summary_lineage_rejects_cross_branch_link()
    test_summary_lineage_rejects_scene_outside_chapter()
    test_summary_lineage_rejects_cycle()
    test_stale_scene_summary_invalidates_linked_chapter_summary()
    print("All Quick Idea Inbox tests passed.")

from helpers import make_load_tests
load_tests = make_load_tests()
