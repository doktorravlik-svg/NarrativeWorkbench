"""WAL snapshot regressions for context assembly and FTS/ACL revalidation."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from novelforge_adapter import Adapter
from test_adapter_0110_writing_context import REGISTRY, setup, close


def other_adapter(path):
    return Adapter(path, REGISTRY)


def insert_record(adapter, uid, kind, body, known_by=None):
    adapter.db.conn.execute(
        "INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,field_path,scope,"
        "was_value,now_value,cause,certainty,known_by,source,reveal_condition,content_hash) "
        "VALUES(?,?,?,?,?,'immutable',NULL,?,?, 'certain',?,?,?,?)",
        (uid, "parent", "snapshot|" + uid, kind, "snapshot.test", body,
         "snapshot fixture", __import__("json").dumps(known_by or []),
         "fixture source" if kind in ("secret", "knowledge", "clue") else None,
         "author condition" if kind == "secret" else None, "hash-" + uid))
    adapter.db.conn.commit()


def concurrent_write(other, sql, params=()):
    other.db.begin()
    try:
        other.db.exec(sql, params)
        other.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid='parent'")
        other.db.commit()
    except BaseException:
        try:
            other.db.rollback()
        except Exception:
            pass
        raise


def test_build_context_snapshot_is_stable_across_second_connection_write():
    adapter, path = setup()
    other = other_adapter(path)
    try:
        insert_record(adapter, "snapshot-item", "item", "OLD CONTEXT VALUE")
        original = adapter.db.query
        fired = [False]

        def query(sql, params=()):
            rows = original(sql, params)
            if not fired[0] and "FROM scene_state" in sql:
                fired[0] = True
                concurrent_write(other,
                    "UPDATE ledger SET now_value=?,record_version=record_version+1 WHERE record_uid='snapshot-item'",
                    ("NEW CONTEXT VALUE",))
            return rows

        adapter.db.query = query
        pack = adapter.build_context("parent", "pov-a", ["pov-a"], budget=3000)
        values = [x.get("now_value", "") for x in pack["blocks"]]
        assert fired[0] and "OLD CONTEXT VALUE" in values and "NEW CONTEXT VALUE" not in values
        adapter.db.query = original
        fresh = adapter.build_context("parent", "pov-a", ["pov-a"], budget=3000)
        assert "NEW CONTEXT VALUE" in [x.get("now_value", "") for x in fresh["blocks"]]
    finally:
        other.close()
        close(adapter, path)


def test_writing_context_snapshot_covers_base_and_manuscript_reads():
    adapter, path = setup()
    other = other_adapter(path)
    try:
        adapter.db.conn.execute(
            "INSERT INTO writing_object_state(branch_uid,object_type,object_uid,outline_text,updated_at) "
            "VALUES(?,?,?,?,?)", ("parent", "chapter", "ch1", "OLD CHAPTER OUTLINE", 1))
        adapter.db.conn.commit()
        outline_policy = adapter.inspect_source_policy("parent", "chapter_outline", "ch1")
        adapter.set_source_policy(
            "parent", "chapter_outline", "ch1", visibility="character",
            epistemic_role="character_belief", known_by=["pov-a"], actor="snapshot-test",
            expected_revision=0, expected_source_hash=outline_policy["source_hash"])
        original = adapter.db.query
        fired = [False]

        def query(sql, params=()):
            rows = original(sql, params)
            if not fired[0] and "FROM scene_state" in sql:
                fired[0] = True
                concurrent_write(other,
                    "UPDATE writing_object_state SET outline_text=? "
                    "WHERE branch_uid='parent' AND object_type='chapter' AND object_uid='ch1'",
                    ("NEW CHAPTER OUTLINE",))
            return rows

        adapter.db.query = query
        pack = adapter.build_writing_context(
            "parent", "pov-a", ["pov-a"], object_type="scene", object_uid="sc1", budget=3000)
        values = [x.get("now_value", "") for x in pack["blocks"]]
        assert fired[0] and any("OLD CHAPTER OUTLINE" in x for x in values)
        assert not any("NEW CHAPTER OUTLINE" in x for x in values)
        adapter.db.query = original
        stale = adapter.build_writing_context(
            "parent", "pov-a", ["pov-a"], object_type="scene", object_uid="sc1", budget=3000)
        assert not any("NEW CHAPTER OUTLINE" in x.get("now_value", "") for x in stale["blocks"])
        # A changed outline hash remains blocked until the author explicitly
        # reclassifies the new canonical revision.
        updated_policy = adapter.inspect_source_policy("parent", "chapter_outline", "ch1")
        adapter.set_source_policy(
            "parent", "chapter_outline", "ch1", visibility="character",
            epistemic_role="character_belief", known_by=["pov-a"], actor="snapshot-test",
            expected_revision=1, expected_source_hash=updated_policy["source_hash"])
        assert adapter.can_read_writing_source("parent", "chapter_outline", "ch1", "pov-a")
        fresh = adapter.build_writing_context(
            "parent", "pov-a", ["pov-a"], object_type="scene", object_uid="sc1", budget=3000)
        assert any("NEW CHAPTER OUTLINE" in x.get("now_value", "") for x in fresh["blocks"])
    finally:
        other.close()
        close(adapter, path)


def test_fts_ranking_and_ledger_acl_recheck_share_snapshot():
    adapter, path = setup()
    other = other_adapter(path)
    try:
        insert_record(adapter, "snapshot-secret", "secret",
                      "Moonwell passphrase held by the guard", ["pov-a"])
        original = adapter.db.query
        fired = [False]

        def query(sql, params=()):
            rows = original(sql, params)
            if not fired[0] and "FROM fts_narrative" in sql:
                fired[0] = True
                concurrent_write(other,
                    "UPDATE ledger SET known_by=?,record_version=record_version+1 "
                    "WHERE record_uid='snapshot-secret'", ('["pov-b"]',))
            return rows

        adapter.db.query = query
        results = adapter.search_narrative(
            "parent", "Moonwell", pov_char="pov-a", participants=["pov-a"], limit=5)
        assert fired[0] and any(x["source_uid"] == "snapshot-secret" for x in results)
        adapter.db.query = original
        fresh = adapter.search_narrative(
            "parent", "Moonwell", pov_char="pov-a", participants=["pov-a"], limit=5)
        assert not any(x["source_uid"] == "snapshot-secret" for x in fresh)
    finally:
        other.close()
        close(adapter, path)


def test_unclassified_draft_search_fails_closed_in_both_modes():
    adapter, path = setup()
    try:
        draft = adapter.create_draft(
            "parent", "scene", "sc1", "Moonwell classified manuscript fragment",
            adapter.get_state_version("parent"), source_type="manual")
        adapter.accept_draft(
            "parent", "scene", "sc1", draft["draft_uid"],
            adapter.get_state_version("parent"))
        insert_record(adapter, "visible-moonwell", "item", "Moonwell public inventory")
        insert_record(adapter, "hidden-moonwell", "secret", "Moonwell hidden inventory", ["pov-b"])
        for mode in ("literal", "morphology"):
            for pov in ("pov-a", None, "omniscient"):
                rows = adapter.search_narrative(
                    "parent", "Moonwell", pov_char=pov, participants=["pov-a"],
                    kinds=["scene_draft", "ledger"], mode=mode, limit=1)
                assert len(rows) == 1, (mode, pov, rows)
                assert rows[0]["source_uid"] == "visible-moonwell", (mode, pov, rows)
            rows = adapter.search_narrative(
                "parent", "Moonwell", pov_char="pov-a",
                kinds=["scene_draft"], mode=mode)
            assert rows == [], (mode, rows)
        for kind in ("scene_draft", "chapter_draft", "freeform_draft", "scene_note", "unknown"):
            assert adapter._unclassified_search_source(kind)
        assert not adapter._unclassified_search_source("ledger")
    finally:
        close(adapter, path)


def test_fts_candidate_never_emits_index_owned_ledger_text():
    adapter, path = setup()
    try:
        insert_record(adapter, "canonical-search", "item", "Moonwell canonical inventory")
        adapter.db.exec(
            "DELETE FROM fts_narrative WHERE branch_uid=? AND source_kind=? AND source_uid=?",
            ("parent", "ledger", "canonical-search"))
        adapter.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) VALUES(?,?,?,?,?,?)",
            ("parent", "ledger", "canonical-search", "forged-parent", "forged-title",
             "Moonwell forged index-only secret"))
        adapter.db.conn.commit()
        rows = adapter.search_narrative("parent", "Moonwell", pov_char="pov-a",
            participants=["pov-a"], kinds=["ledger"], mode="morphology", limit=10)
        # A matching forged index is not proof that canonical content matched.
        assert not [row for row in rows if row["source_uid"] == "canonical-search"], rows
        # Correct title alone must not authorize an index-only body match.
        adapter.db.exec(
            "DELETE FROM fts_narrative WHERE branch_uid=? AND source_kind=? AND source_uid=?",
            ("parent", "ledger", "canonical-search"))
        adapter.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) VALUES(?,?,?,?,?,?)",
            ("parent", "ledger", "canonical-search", "item", "snapshot.test",
             "IndexOnlySecretToken"))
        adapter.db.conn.commit()
        rows = adapter.search_narrative("parent", "IndexOnlySecretToken", pov_char="pov-a",
            participants=["pov-a"], kinds=["ledger"], mode="morphology", limit=10)
        assert not [row for row in rows if row["source_uid"] == "canonical-search"], rows
        adapter.db.exec(
            "DELETE FROM fts_narrative WHERE branch_uid=? AND source_kind=? AND source_uid=?",
            ("parent", "ledger", "canonical-search"))
        adapter.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) VALUES(?,?,?,?,?,?)",
            ("parent", "ledger", "canonical-search", "item", "snapshot.test",
             "Moonwell canonical inventory"))
        adapter.db.conn.commit()
        rows = adapter.search_narrative("parent", "Moonwell", pov_char="pov-a",
            participants=["pov-a"], kinds=["ledger"], mode="morphology", limit=10)
        hits = [row for row in rows if row["source_uid"] == "canonical-search"]
        assert len(hits) == 1, rows
        hit = hits[0]
        assert hit["parent_uid"] == "item", hit
        assert hit["title"] == "snapshot.test", hit
        assert hit["snippet"] == "Moonwell canonical inventory", hit
        assert "forged" not in repr(hit), hit
    finally:
        close(adapter, path)


def test_ledger_fts_reindexes_field_path_and_lifecycle():
    adapter, path = setup()
    try:
        insert_record(adapter, "trigger-search", "item", "Moonwell canonical inventory")
        adapter.db.exec("UPDATE ledger SET field_path=? WHERE record_uid=?",
                        ("snapshot.renamed", "trigger-search"))
        rows = adapter.db.query(
            "SELECT parent_uid,title,body FROM fts_narrative "
            "WHERE branch_uid=? AND source_kind='ledger' AND source_uid=?",
            ("parent", "trigger-search"))
        assert len(rows) == 1, rows
        assert rows[0]["title"] == "snapshot.renamed", rows
        assert rows[0]["body"] == "Moonwell canonical inventory", rows
    finally:
        close(adapter, path)


if __name__ == "__main__":
    import unittest
    suite = unittest.TestSuite(unittest.FunctionTestCase(fn) for fn in (
        test_build_context_snapshot_is_stable_across_second_connection_write,
        test_writing_context_snapshot_covers_base_and_manuscript_reads,
        test_fts_ranking_and_ledger_acl_recheck_share_snapshot,
        test_unclassified_draft_search_fails_closed_in_both_modes,
        test_fts_candidate_never_emits_index_owned_ledger_text,
        test_ledger_fts_reindexes_field_path_and_lifecycle,
    ))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
