"""Quick Idea Inbox tests: Candidate-backed, branch scoped, explicit promotion."""
import os
import tempfile

from novelforge_adapter import Adapter, StorageError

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


if __name__ == "__main__":
    test_quick_idea_capture_list_and_explicit_idempotent_scene_promotion()
    test_quick_idea_validation_and_branch_isolation()
    print("All Quick Idea Inbox tests passed.")
