"""Read-only Author Notes Audit coverage."""
import os
import tempfile

from novelforge_adapter import Adapter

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


def test_author_notes_audit_finds_notes_and_immutable_candidates_without_mutation():
    adapter, path = setup()
    try:
        version = adapter.get_state_version("branch-a")
        adapter.save_author_note("branch-a", "scene", "sc1",
                                 {"text": "TODO: clarify the character's motive", "depth": 4,
                                  "role": "system"}, version)
        version = adapter.get_state_version("branch-a")
        adapter.add_scene_note("branch-a", "sc1", "general",
                               "Later: [Fix Later] check the timeline", version)
        version = adapter.get_state_version("branch-a")
        draft = adapter.create_draft("branch-a", "scene", "sc1",
                                     "The scene begins. FIXME: repair the transition.",
                                     version)
        before = adapter.get_state_version("branch-a")
        result = adapter.audit_author_notes("branch-a")
        assert result["finding_count"] == 3
        assert {x["source_kind"] for x in result["findings"]} == {
            "author_note", "scene_note", "candidate"}
        assert any(x["marker"].lower() == "todo" for x in result["findings"])
        assert any(x["source_uid"] == draft["draft_uid"] for x in result["findings"])
        assert adapter.get_state_version("branch-a") == before
        # The audit is read-only: source text and Candidate status are untouched.
        saved = adapter.get_writing_target("branch-a", "scene", "sc1")
        assert saved["state"]["metadata"]
        assert adapter.db.query("SELECT status FROM writing_scene_drafts WHERE draft_uid=?",
                                (draft["draft_uid"],))[0]["status"] == "candidate"
    finally:
        cleanup(adapter, path)


def test_author_notes_audit_is_branch_scoped_and_validates_limit():
    adapter, path = setup()
    try:
        version = adapter.get_state_version("branch-a")
        adapter.save_author_note("branch-a", "chapter", "ch1",
                                 {"text": "FIXME: check chapter ending"}, version)
        adapter.ensure_branch("other", "story-other", "chat-other")
        assert adapter.audit_author_notes("other")["finding_count"] == 0
        assert adapter.audit_author_notes("branch-a", limit=1)["truncated"] is True
        try:
            adapter.audit_author_notes("branch-a", limit=True)
            raise AssertionError("boolean limit must be rejected")
        except Exception as exc:
            assert "limit" in str(exc)
    finally:
        cleanup(adapter, path)


if __name__ == "__main__":
    test_author_notes_audit_finds_notes_and_immutable_candidates_without_mutation()
    test_author_notes_audit_is_branch_scoped_and_validates_limit()
    print("All Author Notes Audit tests passed.")
