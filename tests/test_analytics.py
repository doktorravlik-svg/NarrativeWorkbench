"""Tests for AnalyticsMixin, story aliases and auto-RAG wiring (no migration)."""
import os
import sys
import tempfile
import unittest
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from novelforge_adapter import Adapter
from helpers import make_load_tests
from novelforge_runtime.web_reads import handle_tension_curve_get

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"item.owner": "mutable", "character.name": "mutable",
               "promise.status": "mutable", "secret.known_by": "mutable"},
}


def new_adapter():
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    f.close()
    a = Adapter(f.name, REGISTRY)
    a.ensure_branch("b1", "story-1", "chat-1")
    return a, f.name


def cleanup(a, p):
    a.close()
    for suffix in ("", "-wal", "-shm"):
        try:
            os.unlink(p + suffix)
        except OSError:
            pass


def _hierarchy(a):
    c = a.db.conn
    c.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)", ("p1", "story-1", "Project", "", "{}", 1, 1))
    c.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)", ("bk1", "p1", None, "Book", 0, "planned", "{}", 1, 1))
    c.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
              ("ch1", "bk1", None, 1, 0, "Chapter", "planned", None, None, None, "{}", 1, 1))
    c.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
              ("sc1", "ch1", 1, 0, "Scene", "planned", None, None, None, "{}", 1, 1))
    c.commit()


def test_export_branch_markdown():
    a, p = new_adapter()
    try:
        _hierarchy(a)
        d = a.create_draft("b1", "scene", "sc1", "The accepted scene body.", a.get_state_version("b1"))
        a.accept_draft("b1", "scene", "sc1", d["draft_uid"], a.get_state_version("b1"))
        md = a.export_branch_markdown("b1")
        assert "# Book" in md and "## Chapter" in md and "### Scene" in md
        assert "The accepted scene body." in md
    finally:
        cleanup(a, p)


def test_diff_drafts_by_sentence():
    a, p = new_adapter()
    try:
        _hierarchy(a)
        d1 = a.create_draft("b1", "scene", "sc1", "Он шёл домой. Было темно.", a.get_state_version("b1"))
        d2 = a.create_draft("b1", "scene", "sc1", "Он шёл домой. Было светло.", a.get_state_version("b1"))
        diff = a.diff_drafts("b1", "scene", "sc1", d1["draft_uid"], d2["draft_uid"], audience="editor")
        assert diff["changes"], diff
        assert any(c["new"] == ["Было светло."] for c in diff["changes"])
    finally:
        cleanup(a, p)


def test_analyze_writing_metrics():
    a, p = new_adapter()
    try:
        _hierarchy(a)
        body = "Он сказал: привет.\n\u2014 Как дела?\nОна молчала."
        d = a.create_draft("b1", "scene", "sc1", body, a.get_state_version("b1"))
        a.accept_draft("b1", "scene", "sc1", d["draft_uid"], a.get_state_version("b1"))
        m = a.analyze_writing_metrics("b1", "scene", "sc1")
        assert m["word_count"] > 0 and m["sentence_count"] > 0
        assert m["dialogue_lines"] >= 1
    finally:
        cleanup(a, p)


def test_get_entity_state_at_event():
    a, p = new_adapter()
    try:
        text = (
            "[EVENT|E1|Day 1, 10:00|chr_a|finds|item appears|nobody|P1]\n"
            "[TRACKER_UPDATE]\ntype: item\nid: sword\nfield: owner\nscope: mutable\n"
            "ref: E1\nwas: none\nnow: chr_a\ncause: found\n"
            "when: Day 1, 10:00\ncertainty: confirmed\nstatus: active\n[/TRACKER_UPDATE]"
        )
        assert a.orchestrate("b1", "m1", "swipe-a", 0, text)["commit"] == "committed"
        state = a.get_entity_state_at_event("b1", "sword", 1)
        assert any(f["field"] == "owner" and f["value"] == "chr_a" for f in state["fields"])
        empty = a.get_entity_state_at_event("b1", "sword", 0)
        assert empty["fields"] == []
    finally:
        cleanup(a, p)


def test_audit_narrative_threads_flags_unpaid():
    a, p = new_adapter()
    try:
        text = (
            "[EVENT|E1|Day 1, 10:00|chr_a|opens|door opens|nobody|P1]\n"
            "[TRACKER_UPDATE]\ntype: promise\nid: p1\nfield: status\nscope: mutable\n"
            "ref: E1\nwas: none\nnow: open\ncause: made\n"
            "when: Day 1, 10:00\ncertainty: confirmed\nstatus: active\n[/TRACKER_UPDATE]"
        )
        assert a.orchestrate("b1", "m1", "swipe-a", 0, text)["commit"] == "committed"
        report = a.audit_narrative_threads("b1")
        assert report["total"] >= 1
        assert any(u["rec_type"] == "promise" and u["deps"] == 0 for u in report["unpaid"])
    finally:
        cleanup(a, p)



def test_audit_narrative_threads_ignores_inactive_and_cross_branch_dependents():
    a, p = new_adapter()
    try:
        def commit_promise(message_uid, promise_id):
            body = (
                f"[EVENT|{promise_id}|Day 1, 10:00|chr_a|opens|door opens|nobody|P1]\\n"
                "[TRACKER_UPDATE]\\n"
                f"type: promise\\nid: {promise_id}\\nfield: status\\nscope: mutable\\n"
                f"ref: {promise_id}\\nwas: none\\nnow: open\\ncause: made\\n"
                "when: Day 1, 10:00\\ncertainty: confirmed\\nstatus: active\\n"
                "[/TRACKER_UPDATE]"
            )
            assert a.orchestrate("b1", message_uid, "swipe-a",
                                 a.get_state_version("b1"), body)["commit"] == "committed"

        commit_promise("m-parent", "p-parent")
        commit_promise("m-inactive-child", "p-inactive-child")
        parent_rows = a.db.query(
            "SELECT record_uid FROM ledger WHERE branch_uid='b1' "
            "AND rec_type='promise' AND source_message_uid='m-parent'")
        child_rows = a.db.query(
            "SELECT record_uid FROM ledger WHERE branch_uid='b1' "
            "AND rec_type='promise' AND source_message_uid='m-inactive-child'")
        assert len(parent_rows) == len(child_rows) == 1
        parent, inactive = parent_rows[0]["record_uid"], child_rows[0]["record_uid"]

        # Fork while both records are active so the child has an independently
        # remapped counterpart for the malformed cross-branch edge check.
        a.ensure_branch("b2", "story-1", "chat-2", parent="b1")
        copied = a.db.query(
            "SELECT record_uid FROM ledger WHERE branch_uid='b2' "
            "AND rec_type='promise' AND source_message_uid='m-inactive-child'")
        assert len(copied) == 1
        a.db.exec("INSERT INTO record_deps(parent_record_uid,child_record_uid) VALUES (?,?)",
                  (parent, copied[0]["record_uid"]))
        a.db.exec("INSERT INTO record_deps(parent_record_uid,child_record_uid) VALUES (?,?)",
                  (parent, inactive))
        a.db.exec("UPDATE ledger SET lifecycle_state='inactive' WHERE record_uid=?", (inactive,))

        report = a.audit_narrative_threads("b1")
        unpaid = {row["record_uid"] for row in report["unpaid"]}
        assert parent in unpaid
    finally:
        cleanup(a, p)

def test_find_repeated_phrases():
    a, p = new_adapter()
    try:
        _hierarchy(a)
        body = "Врач осмотрел рану. Врач перевязал рану."
        d = a.create_draft("b1", "scene", "sc1", body, a.get_state_version("b1"))
        a.accept_draft("b1", "scene", "sc1", d["draft_uid"], a.get_state_version("b1"))
        rep = a.find_repeated_phrases("b1", "scene", "sc1")
        assert rep["repeat_count"] >= 1
    finally:
        cleanup(a, p)


def test_story_alias_expands_search():
    a, p = new_adapter()
    try:
        text = (
            "[EVENT|E1|Day 1, 10:00|chr_artem|finds|item|nobody|P1]\n"
            "[TRACKER_UPDATE]\ntype: character\nid: chr_artem\nfield: name\nscope: mutable\n"
            "ref: E1\nwas: unknown\nnow: chr_artem\ncause: intro\n"
            "when: Day 1, 10:00\ncertainty: confirmed\nstatus: active\n[/TRACKER_UPDATE]"
        )
        assert a.orchestrate("b1", "m1", "swipe-a", 0, text)["commit"] == "committed"
        # Searching the short form reaches the canonical id.
        hits = a.search_narrative("b1", "artem")
        assert any(h["source_kind"] == "ledger" for h in hits), hits
    finally:
        cleanup(a, p)


def test_export_scoped_to_branch_story():
    a, p = new_adapter()
    try:
        _hierarchy(a)
        a.ensure_branch("b2", "story-2", "chat-2")
        a.db.conn.execute(
            "INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)", ("p2", "story-2", "Project", "", "{}", 1, 1))
        a.db.conn.execute(
            "INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)", ("bk2", "p2", None, "OtherBook", 0, "planned", "{}", 1, 1))
        a.db.conn.commit()
        d = a.create_draft("b1", "scene", "sc1", "Story one body.", a.get_state_version("b1"))
        a.accept_draft("b1", "scene", "sc1", d["draft_uid"], a.get_state_version("b1"))
        md = a.export_branch_markdown("b1")
        assert "Book" in md and "Story one body." in md
        assert "OtherBook" not in md
    finally:
        cleanup(a, p)


def test_metrics_word_boundary_no_false_positive():
    a, p = new_adapter()
    try:
        _hierarchy(a)
        text = (
            "[EVENT|E1|Day 1, 10:00|Аня|finds|item|nobody|P1]\n"
            "[TRACKER_UPDATE]\ntype: character\nid: Аня\nfield: name\nscope: mutable\n"
            "ref: E1\nwas: unknown\nnow: Аня\ncause: intro\n"
            "when: Day 1, 10:00\ncertainty: confirmed\nstatus: active\n[/TRACKER_UPDATE]"
        )
        assert a.orchestrate("b1", "m1", "swipe-a", 0, text)["commit"] == "committed"
        d = a.create_draft("b1", "scene", "sc1", "баня и мания", a.get_state_version("b1"))
        a.accept_draft("b1", "scene", "sc1", d["draft_uid"], a.get_state_version("b1"))
        m = a.analyze_writing_metrics("b1", "scene", "sc1")
        # "Аня" must not be counted inside "баня"/"мания".
        assert "Аня" not in m["character_mentions"]
    finally:
        cleanup(a, p)


def test_point_in_time_state_respects_pov_acl():
    a, p = new_adapter()
    try:
        text = (
            "[EVENT|E1|Day 1, 10:00|chr_a|whispers|secret|none|P1]\n"
            "[TRACKER_UPDATE]\ntype: secret\nid: sec1\nfield: known_by\nscope: mutable\n"
            "ref: E1\nwas: unknown\nnow: hidden\ncause: overheard\n"
            "when: Day 1, 10:00\ncertainty: confirmed\nstatus: active\n"
            "source: chr_a\nreveal_condition: trust\nknown_by: chr_a\n[/TRACKER_UPDATE]"
        )
        assert a.orchestrate("b1", "m1", "swipe-a", 0, text)["commit"] == "committed"
        outsider = a.get_entity_state_at_event("b1", "sec1", 1, pov_char="chr_b")
        assert outsider["fields"] == []
        insider = a.get_entity_state_at_event("b1", "sec1", 1, pov_char="chr_a")
        assert insider["fields"], insider
    finally:
        cleanup(a, p)


def test_branch_manuscript_stats_isolated_to_branch_story_and_validates_branch():
    a, p = new_adapter()
    try:
        _hierarchy(a)
        a.ensure_branch("b2", "story-2", "chat-2")
        c = a.db.conn
        c.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                  ("p2", "story-2", "Other Project", "", "{}", 1, 1))
        c.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                  ("bk2", "p2", None, "Other Book", 0, "planned", "{}", 1, 1))
        c.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  ("ch2", "bk2", None, 1, 0, "Other Chapter", "planned", None, None, None, "{}", 1, 1))
        c.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  ("sc2", "ch2", 1, 0, "Other Scene", "planned", None, None, None, "{}", 1, 1))
        c.commit()
        stats = a.get_branch_manuscript_stats("b1")
        assert {ch["chapter_uid"] for ch in stats["chapters"]} == {"ch1"}
        assert "sc2" not in {scene["scene_uid"] for ch in stats["chapters"] for scene in ch["scenes"]}
        grid = a.get_plot_grid("b1")
        assert {chapter["chapter_uid"] for chapter in grid["chapters"]} == {"ch1"}
        try:
            a.get_branch_manuscript_stats("missing")
            raise AssertionError("unknown branch must be rejected")
        except Exception as exc:
            assert "unknown branch" in str(exc)
    finally:
        cleanup(a, p)


def test_knowledge_graph_supports_point_in_time_event_filter():
    a, p = new_adapter()
    try:
        def commit_event(event_id, character, known_by, seq):
            body = (
                f"[EVENT|{event_id}|Day 1, 10:0{seq}|{character}|learns|secret|none|P1]\n"
                "[TRACKER_UPDATE]\ntype: secret\nid: " + event_id + "\nfield: known_by\n"
                "scope: mutable\nref: " + event_id + "\nwas: none\nnow: known\n"
                "cause: learned\nwhen: Day 1\ncertainty: confirmed\nstatus: active\n"
                "source: " + character + "\nreveal_condition: none\nknown_by: " + known_by +
                "\n[/TRACKER_UPDATE]"
            )
            assert a.orchestrate("b1", "m" + event_id, "swipe-" + event_id, 0, body)["commit"] == "committed"
        commit_event("E1", "chr_a", "chr_x", 1)
        commit_event("E2", "chr_b", "chr_y", 2)
        first = a.get_knowledge_graph("b1", max_seq=1)
        latest = a.get_knowledge_graph("b1", max_seq=2)
        assert first["edges"], first
        assert not any(edge["to"] == "chr_b" or edge["from"] == "chr_b" for edge in first["edges"]), first
        assert len(latest["edges"]) >= len(first["edges"])
        for invalid in (True, -1, 1.5, "2"):
            try:
                a.get_knowledge_graph("b1", max_seq=invalid)
                raise AssertionError("invalid max_seq must be rejected")
            except Exception as exc:
                assert "max_seq" in str(exc)
    finally:
        cleanup(a, p)


def test_search_narrative_rejects_unknown_branch_even_for_empty_query():
    a, p = new_adapter()
    try:
        try:
            a.search_narrative("missing", "")
            raise AssertionError("unknown branch must be rejected before empty-query return")
        except Exception as exc:
            assert "unknown branch" in str(exc)
    finally:
        cleanup(a, p)


def test_point_in_time_analytics_reject_invalid_scope_and_sequence():
    a, p = new_adapter()
    try:
        for invalid in (True, -1, 1.5, "2"):
            try:
                a.audit_narrative_threads("b1", max_seq=invalid)
                raise AssertionError("invalid max_seq must be rejected by thread audit")
            except Exception as exc:
                assert "max_seq" in str(exc)
        for method, args in (
            (a.get_entity_state_at_event, ("missing", "entity", 0)),
            (a.audit_narrative_threads, ("missing",)),
            (a.get_entity_state_at_event, ("b1", "", 0)),
        ):
            try:
                method(*args)
                raise AssertionError("invalid branch/entity scope must be rejected")
            except Exception as exc:
                assert "unknown branch" in str(exc) or "entity_id" in str(exc)
    finally:
        cleanup(a, p)


def test_point_in_time_entity_lookup_escapes_like_wildcards():
    a, p = new_adapter()
    try:
        def commit_item(event_id, item_id, field, value):
            body = (
                f"[EVENT|{event_id}|Day 1, 10:00|chr_a|updates|{item_id}|none|P1]\n"
                "[TRACKER_UPDATE]\ntype: item\nid: " + item_id + "\nfield: " + field + "\n"
                "scope: mutable\nref: " + event_id + "\nwas: none\nnow: " + value + "\n"
                "cause: test\nwhen: Day 1, 10:00\ncertainty: confirmed\nstatus: active\n"
                "[/TRACKER_UPDATE]"
            )
            assert a.orchestrate("b1", "m-" + event_id, "swipe-a", a.get_state_version("b1"), body)["commit"] == "committed"
        commit_item("E1", "item_a", "owner", "chr_a")
        commit_item("E2", "itemXa", "location", "loc_x")
        commit_item("E3", "ITEM_A", "condition", "damaged")
        state = a.get_entity_state_at_event("b1", "item_a", 3)
        fields = {item["field"] for item in state["fields"]}
        assert "owner" in fields and "location" not in fields, state
    finally:
        cleanup(a, p)


def test_sqlite_store_pins_manual_transaction_mode():
    a, p = new_adapter()
    try:
        if hasattr(sqlite3, "LEGACY_TRANSACTION_CONTROL"):
            assert a.db.conn.autocommit == sqlite3.LEGACY_TRANSACTION_CONTROL
        a.db.begin()
        assert a.db.conn.in_transaction
        a.db.exec("INSERT INTO meta(key,value) VALUES('transaction_probe','active')")
        a.db.rollback()
        assert not a.db.conn.in_transaction
        assert not a.db.query("SELECT 1 FROM meta WHERE key='transaction_probe'")
        a.db.begin()
        a.db.exec("INSERT INTO meta(key,value) VALUES('transaction_probe','committed')")
        a.db.commit()
        assert not a.db.conn.in_transaction
        assert a.db.query("SELECT value FROM meta WHERE key='transaction_probe'")[0]["value"] == "committed"
    finally:
        cleanup(a, p)


def test_diff_narrative_requires_both_current_policies():
    from novelforge_adapter.common import StorageError
    from novelforge_adapter.source_policy import source_digest
    a, p = new_adapter()
    try:
        _hierarchy(a)
        d1 = a.create_draft("b1", "scene", "sc1", "Visible sentence.", a.get_state_version("b1"))
        d2 = a.create_draft("b1", "scene", "sc1", "Private sentinel sentence.", a.get_state_version("b1"))
        ids = [d1["draft_uid"], d2["draft_uid"]]
        def classify(uid, visibility="character", role="fact", known=None, revision=0, digest=None):
            source = a._canonical_policy_source("b1", "scene_draft", uid)
            a.set_source_policy("b1", "scene_draft", uid, visibility=visibility,
                epistemic_role=role, known_by=known or [], actor="test",
                expected_revision=revision, expected_source_hash=digest or source_digest(source))
        def denied(pov):
            with unittest.TestCase().assertRaises(StorageError) as cm:
                a.diff_drafts("b1", "scene", "sc1", *ids, pov_char=pov)
            assert "sentinel" not in str(cm.exception)
        with unittest.TestCase().assertRaises(ValueError):
            a.diff_drafts("b1", "scene", "sc1", *ids)
        denied("chr_a")
        classify(ids[0])
        denied("chr_a")
        classify(ids[1], role="character_belief", known=["chr_a"])
        denied("chr_b")
        result = a.diff_drafts("b1", "scene", "sc1", *ids, pov_char="chr_a")
        assert "Private sentinel" in str(result)
        assert a.diff_drafts("b1", "scene", "sc1", *ids, audience="editor")["changes"]
        with a.db.read_snapshot():
            with unittest.TestCase().assertRaises(StorageError) as missing_error:
                a._diff_drafts_snapshot("b1", "scene", "sc1", ids[0], "missing", "narrative", "chr_a")
            with unittest.TestCase().assertRaises(StorageError) as hidden_error:
                a._diff_drafts_snapshot("b1", "scene", "sc1", ids[0], ids[1], "narrative", "chr_b")
            assert str(missing_error.exception) == str(hidden_error.exception)
            with unittest.TestCase().assertRaises(StorageError) as editor_error:
                a._diff_drafts_snapshot("b1", "scene", "sc1", ids[0], "missing", "editor", None)
            assert str(editor_error.exception) != str(missing_error.exception)
        a.db.exec("UPDATE writing_source_policies SET source_hash=? WHERE branch_uid=? AND source_uid=?",
                  ("0"*64, "b1", ids[1]))
        a.db.commit()
        denied("chr_a")
        classify(ids[1], visibility="author_only", role="author_knowledge", revision=1)
        denied("omniscient")
    finally:
        cleanup(a, p)


load_tests = make_load_tests()


if __name__ == "__main__":
    unittest.main()

def test_export_branch_markdown_excludes_tombstoned_chapter():
    a, p = new_adapter()
    try:
        _hierarchy(a)
        a.db.exec(
            "INSERT INTO writing_object_state "
            "(branch_uid,object_type,object_uid,status,outline_text,metadata,lifecycle_state,updated_at) "
            "VALUES ('b1','chapter','ch1','drafting','','{}','tombstoned',1)")
        a.db.commit()
        md = a.export_branch_markdown("b1")
        assert "# Book" in md
        assert "## Chapter" not in md
        assert "### Scene" not in md
    finally:
        cleanup(a, p)


def test_export_mention_expansion_does_not_rewrite_email_addresses():
    a, p = new_adapter()
    try:
        expanded = a._expand_mentions(
            "Contact john@example.com or write to @char_id.",
            {"char_id": "Alice"})
        assert "john@example.com" in expanded, expanded
        assert "@Alice" in expanded, expanded
    finally:
        cleanup(a, p)


class TensionCurveBatchQueryTests(unittest.TestCase):
    def test_many_scenes_use_two_batched_queries_not_two_queries_per_scene(self):
        class FakeDB:
            def __init__(self):
                self.statements = []

            def query(self, sql, params):
                self.statements.append(sql)
                scene_uids = set(params[1:])
                if "writing_scene_beats" in sql:
                    return [{"scene_uid": uid, "beat_type": "climax", "status": "completed",
                             "beat_order": 1, "beat_uid": "beat-" + uid}
                            for uid in scene_uids]
                if "writing_object_state" in sql:
                    return [{"object_uid": uid, "status": "drafting"} for uid in scene_uids]
                raise AssertionError("unexpected query: " + sql)

        class FakeAdapter:
            def __init__(self):
                self.db = FakeDB()

            def get_writing_hierarchy(self, branch_uid):
                return {
                    "chapters": [{"chapter_uid": "ch1", "book_uid": "bk1"}],
                    "scenes": [{"scene_uid": f"sc{i:03d}", "chapter_uid": "ch1",
                                "scene_number": i + 1, "title": f"Scene {i + 1}"}
                               for i in range(220)],
                }

        class FakeHandler:
            def _send(self, status, payload):
                self.status = status
                self.payload = payload

        adapter = FakeAdapter()
        handler = FakeHandler()
        handle_tension_curve_get(handler, adapter, {"branch_uid": ["b1"]})
        self.assertEqual(handler.status, 200)
        self.assertEqual(len(handler.payload["curve"]), 220)
        self.assertEqual(len(adapter.db.statements), 2)
        self.assertTrue(all(" IN (" in sql for sql in adapter.db.statements))
        self.assertEqual(handler.payload["curve"][0]["tension"], 2)
        self.assertEqual(handler.payload["curve"][0]["beat_count"], 1)
        self.assertEqual(handler.payload["curve"][0]["status"], "drafting")
