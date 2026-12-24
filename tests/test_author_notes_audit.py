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


def test_author_notes_audit_recognizes_expanded_multilingual_marker_taxonomy():
    adapter, path = setup()
    try:
        note = (
            "TODO: resolve the motive; TBD: name the location.\n"
            "NEEDS_RESEARCH: verify the old treaty. [CHECK]\n"
            "FIXME: repair the transition. PLACEHOLDER for a missing clue.\n"
            "проверить позже; не забыть уточнить.\n"
            "виправити пізніше; додати пізніше.\n"
            "später prüfen; à vérifier.\n"
            "要確認; 나중에 확인; 待确认."
        )
        adapter.save_author_note(
            "branch-a", "chapter", "ch1", {"text": note},
            adapter.get_state_version("branch-a"))
        before = adapter.get_state_version("branch-a")
        result = adapter.audit_author_notes("branch-a")
        findings = result["findings"]
        markers = [item["marker"] for item in findings]
        kinds = {item["marker_kind"] for item in findings}
        assert result["finding_count"] == 15, markers
        assert {"todo", "placeholder", "research", "verify", "fixme", "later"} <= kinds, kinds
        assert all(item["source_kind"] == "author_note" for item in findings)
        assert all(item["target_type"] == "chapter" and item["target_uid"] == "ch1" for item in findings)
        assert [item["line"] for item in findings] == sorted(item["line"] for item in findings)
        assert adapter.get_state_version("branch-a") == before, "Audit must remain read-only"
    finally:
        cleanup(adapter, path)


def test_author_notes_audit_includes_story_level_freeform_candidates():
    adapter, path = setup()
    try:
        document = adapter.create_freeform_document("branch-a", "Loose Manuscript Notes")
        version = adapter.get_state_version("branch-a")
        draft = adapter.create_freeform_draft(
            "branch-a", document["document_uid"],
            "TODO: connect this fragment to the chapter.\nTBD: confirm the final image.",
            version, source_type="manual")
        before = adapter.get_state_version("branch-a")
        result = adapter.audit_author_notes("branch-a")
        findings = [item for item in result["findings"]
                    if item["source_kind"] == "candidate" and item["source_uid"] == draft["draft_uid"]]
        assert len(findings) == 2
        assert all(item["target_type"] == "freeform" for item in findings)
        assert all(item["target_uid"] == document["document_uid"] for item in findings)
        assert all(item["status"] == "candidate" for item in findings)
        assert adapter.get_state_version("branch-a") == before, "Freeform audit must remain read-only"
    finally:
        cleanup(adapter, path)



def test_author_notes_audit_excludes_tombstoned_scene_notes_and_candidates():
    adapter, path = setup()
    try:
        version = adapter.get_state_version("branch-a")
        note = adapter.add_scene_note("branch-a", "sc1", "general",
                                      "TODO: stale note from merged scene", version)
        version = adapter.get_state_version("branch-a")
        draft = adapter.create_draft("branch-a", "scene", "sc1",
                                     "FIXME: stale candidate from merged scene", version)
        adapter.db.exec(
            "INSERT INTO writing_object_state "
            "(branch_uid,object_type,object_uid,lifecycle_state,updated_at) "
            "VALUES (?,'scene','sc1','tombstoned',?)",
            ("branch-a", 3))
        adapter.db.commit()
        result = adapter.audit_author_notes("branch-a")
        assert result["finding_count"] == 0, result
        assert adapter.db.query("SELECT lifecycle_state FROM writing_scene_notes WHERE note_uid=?",
                                (note["note_uid"],))[0]["lifecycle_state"] == "active"
        assert adapter.db.query("SELECT status FROM writing_scene_drafts WHERE draft_uid=?",
                                (draft["draft_uid"],))[0]["status"] == "candidate"
    finally:
        cleanup(adapter, path)



    test_author_notes_audit_finds_notes_and_immutable_candidates_without_mutation()
    test_author_notes_audit_is_branch_scoped_and_validates_limit()
    test_author_notes_audit_recognizes_expanded_multilingual_marker_taxonomy()
    test_author_notes_audit_includes_story_level_freeform_candidates()
    test_author_notes_audit_excludes_tombstoned_scene_notes_and_candidates()
    print("All Author Notes Audit tests passed.")


def test_author_notes_audit_excludes_all_sources_under_tombstoned_chapter():
    adapter, path = setup()
    try:
        version = adapter.get_state_version("branch-a")
        adapter.save_author_note("branch-a", "chapter", "ch1",
                                 {"text": "TODO chapter note"}, version)
        version = adapter.get_state_version("branch-a")
        adapter.save_author_note("branch-a", "scene", "sc1",
                                 {"text": "TODO scene author note"}, version)
        version = adapter.get_state_version("branch-a")
        adapter.add_scene_note("branch-a", "sc1", "general", "TODO scene note", version)
        version = adapter.get_state_version("branch-a")
        adapter.create_draft("branch-a", "scene", "sc1", "TODO scene candidate", version)
        version = adapter.get_state_version("branch-a")
        adapter.create_draft("branch-a", "chapter", "ch1", "TODO chapter candidate", version)
        adapter.db.exec(
            "UPDATE writing_object_state SET lifecycle_state='tombstoned' "
            "WHERE branch_uid='branch-a' AND object_type='chapter' AND object_uid='ch1'")
        adapter.db.commit()
        result = adapter.audit_author_notes("branch-a")
        assert result["finding_count"] == 0, result
    finally:
        cleanup(adapter, path)


from helpers import make_load_tests
load_tests = make_load_tests()

if __name__ == "__main__":
    import unittest
    unittest.main(verbosity=2)
