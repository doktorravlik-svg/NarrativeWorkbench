"""Adapter 0.1.18 branch-scoped Character Arc tests."""
import json, os, sqlite3, tempfile, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from novelforge_adapter import Adapter, StorageError, VersionConflict, SCHEMA_VERSION

REGISTRY={"default_scope_policy":"quarantine","dynamic_path_rules":[],"fields":{"item.owner":"mutable"}}

def setup():
    f=tempfile.NamedTemporaryFile(suffix=".db",delete=False); f.close()
    a=Adapter(f.name,REGISTRY); a.ensure_branch("parent","story-1","chat-parent")
    c=a.db.conn
    c.execute("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",("p1","story-1","Project","","{}",1,1))
    c.execute("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",("b1","p1",None,"Book",0,"planned","{}",1,1))
    c.execute("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",("ch1","b1",None,1,0,"Chapter","planned",None,None,None,"{}",1,1))
    c.execute("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",("sc1","ch1",1,0,"Scene","planned","char-a",None,None,"{}",1,1))
    from novelforge_adapter.placement_backfill import initialize_branch_placements
    initialize_branch_placements(a.db, "parent")
    c.commit()
    return a,f.name

def cleanup(a,p):
    a.close()
    for x in ("","-wal","-shm"):
        try: os.unlink(p+x)
        except OSError: pass

def test_character_arc_roundtrip_validation_and_optimistic_lock():
    a,p=setup()
    try:
        blank=a.get_character_arc("parent","char-a")
        assert blank["version"]==0 and blank["scope"]=="mutable"
        saved=a.save_character_arc("parent","char-a",
            {"ghost":"The old betrayal","lie":"I must be alone","truth":"Trust is strength",
             "want":"Revenge","need":"Belonging"},a.get_state_version("parent"))
        assert saved["version"]==1 and saved["provenance"]=="author"
        assert saved["truth"]=="Trust is strength"
        try:
            a.save_character_arc("parent","char-a",{"unexpected":"x"},a.get_state_version("parent"))
            assert False,"unknown keys must be rejected"
        except StorageError: pass
        try:
            a.save_character_arc("parent","char-a",{"want":"x"},0)
            assert False,"stale branch version must be rejected"
        except VersionConflict: pass
        a.ensure_branch("other","story-2","chat-other")
        assert a.get_character_arc("other","char-a")["version"]==0
    finally: cleanup(a,p)

def test_character_arc_fork_copy_and_branch_isolation():
    a,p=setup()
    try:
        a.save_character_arc("parent","char-a",{"ghost":"Parent ghost","lie":"Parent lie"},
                             a.get_state_version("parent"))
        a.ensure_branch("child","story-1","chat-child",parent="parent")
        child=a.get_character_arc("child","char-a")
        assert child["ghost"]=="Parent ghost" and child["version"]==1
        assert child["branch_uid"]=="child"
        a.save_character_arc("child","char-a",{"ghost":"Child-only ghost"},
                             a.get_state_version("child"))
        assert a.get_character_arc("parent","char-a")["ghost"]=="Parent ghost"
        snap=json.loads(a.get_branch_snapshot("child")["payload"])
        assert len(snap["tables"]["writing_character_arcs"])==1
        assert a.db.query("SELECT COUNT(*) AS n FROM writing_character_arcs WHERE branch_uid='child'")[0]["n"]==1
    finally: cleanup(a,p)

def test_character_arc_in_selected_pov_context_only():
    a,p=setup()
    try:
        a.save_character_arc("parent","char-a",{"want":"Find the missing sister","need":"Accept help"},
                             a.get_state_version("parent"))
        policy = a.inspect_source_policy("parent", "character_arc", "char-a")
        a.set_source_policy(
            "parent", "character_arc", "char-a", visibility="character",
            epistemic_role="character_belief", known_by=["char-a"], actor="test-fixture",
            expected_revision=0, expected_source_hash=policy["source_hash"])
        pack=a.build_writing_context("parent",pov_char="char-a",object_type="scene",object_uid="sc1",
                                     budget=6000,mode="novel")
        arc=[b for b in pack.get("blocks",[]) if b.get("rec_type")=="writing_character_arc"]
        assert len(arc)==1
        data=json.loads(arc[0]["now_value"])
        assert data["want"]=="Find the missing sister"
        other=a.build_writing_context("parent",pov_char="char-b",object_type="scene",object_uid="sc1",
                                      budget=6000,mode="novel")
        assert not any(b.get("rec_type")=="writing_character_arc" for b in other.get("blocks",[]))
    finally: cleanup(a,p)

def test_017_to_018_migration_is_idempotent():
    a,p=setup(); a.close()
    try:
        c=sqlite3.connect(p)
        c.execute("DROP TRIGGER IF EXISTS trg_writing_scene_placement_state_ai")
        c.execute("DROP TRIGGER IF EXISTS trg_writing_scene_placement_state_au")
        c.execute("DROP TRIGGER IF EXISTS trg_writing_scene_placement_owner_insert")
        c.execute("DROP TRIGGER IF EXISTS trg_writing_scene_placement_owner_update")
        c.execute("DROP TRIGGER IF EXISTS trg_writing_scene_placement_identity_immutable")
        c.execute("DROP INDEX IF EXISTS idx_writing_scene_placements_branch_chapter_order")
        c.execute("DROP TABLE writing_scene_placements")
        c.execute("DROP TABLE chapter_rollup_sources")
        c.execute("DROP TABLE chapter_rollup_projections")
        c.execute("DROP TABLE writing_character_arcs")
        c.execute("DROP INDEX IF EXISTS idx_writing_character_arcs_branch")
        c.execute("UPDATE meta SET value='0.1.17' WHERE key='schema_version'")
        c.commit(); c.close()
        a=Adapter(p,REGISTRY)
        try:
            assert a.db.query("SELECT value FROM meta WHERE key='schema_version'")[0]["value"]==SCHEMA_VERSION
            a._ensure_schema(); a._verify_structure(); a._verify_rollup_archive()
            assert not a.db.query("PRAGMA foreign_key_check")
            assert a.db.query("SELECT COUNT(*) AS n FROM writing_character_arcs")[0]["n"]==0
        finally: a.close()
    finally:
        for x in ("","-wal","-shm"):
            try: os.unlink(p+x)
            except OSError: pass





from helpers import make_load_tests
load_tests = make_load_tests()

if __name__ == "__main__":
    import unittest
    unittest.main(verbosity=2)
