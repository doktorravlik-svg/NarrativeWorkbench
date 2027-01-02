import json
import os
import tempfile
import unittest
from unittest.mock import patch

from novelforge_adapter import Adapter
from novelforge_adapter.common import VersionConflict
from novelforge_runtime.mention_projection import mention_projection_contract, project_mentions


REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {"item.owner": "mutable"}}


class MentionProjectionContractTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("b1", "s1", "chat")
        self.a.create_writing_object("b1", "project", "Novel")
        book = self.a.create_writing_object("b1", "book", "Book")
        chapter = self.a.create_writing_object("b1", "chapter", "Chapter", book["book_uid"])
        self.s1 = self.a.create_writing_object("b1", "scene", "First", chapter["chapter_uid"])
        self.s2 = self.a.create_writing_object("b1", "scene", "Second", chapter["chapter_uid"])

    def tearDown(self):
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _set_metadata(self, scene_uid, metadata):
        self.a.db.exec(
            "INSERT INTO writing_object_state "
            "(branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
            "VALUES (?,'scene',?,'drafting','',?,?) "
            "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET metadata=excluded.metadata",
            ("b1", scene_uid, json.dumps(metadata), 1))
        self.a.db.commit()

    def _tombstone_scene(self, scene_uid):
        self.a.db.exec(
            "INSERT INTO writing_object_state (branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at,lifecycle_state) "
            "VALUES (?,'scene',?,'archived','',?,?,'tombstoned') "
            "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET lifecycle_state='tombstoned'",
            ("b1", scene_uid, "{}", 2))
        self.a.db.commit()

    def test_contract_is_read_only_and_not_source_of_truth(self):
        c = mention_projection_contract()
        self.assertEqual(c["schema_version"], "mention_projection.v1")
        self.assertTrue(c["read_only"])
        self.assertFalse(c["source_of_truth"])
        self.assertEqual(c["storage_model"], "computed_on_read")
        self.assertIsNone(c["stored_table"])
        self.assertIn("not_a_source_of_truth", c["limitations"])
        self.assertIn("no_natural_language_inference", c["limitations"])

    def test_projection_is_deterministic_rebuild_on_read(self):
        self._set_metadata(self.s1["scene_uid"], {"continuity_review": {
            "establishes": [{"character_uid": "char_a", "fact_id": "fact_1"}],
            "event_links": [{"event_id": "evt_1", "location_uid": "loc_1"}],
        }})
        p1 = project_mentions(self.a, "b1", author_access=True)
        p2 = project_mentions(self.a, "b1", author_access=True)
        self.assertEqual(p1["characters"], p2["characters"])
        self.assertEqual(p1["locations"], p2["locations"])
        self.assertEqual(p1["events"], p2["events"])
        self.assertEqual(p1["facts"], p2["facts"])
        self.assertEqual(p1["state_version"], p2["state_version"])
        ids = [x["id"] for x in p1["characters"]]
        self.assertEqual(ids, sorted(ids))

    def test_tombstoned_scene_mentions_not_in_active_output(self):
        self._set_metadata(self.s1["scene_uid"], {"continuity_review": {
            "establishes": [{"character_uid": "char_live", "fact_id": "fact_live"}],
        }})
        self._set_metadata(self.s2["scene_uid"], {"continuity_review": {
            "establishes": [{"character_uid": "char_dead", "fact_id": "fact_dead"}],
            "event_links": [{"event_id": "evt_dead"}],
        }})
        before = project_mentions(self.a, "b1", author_access=True)
        self.assertIn("char_dead", {x["id"] for x in before["characters"]})
        self._tombstone_scene(self.s2["scene_uid"])
        after = project_mentions(self.a, "b1", author_access=True)
        chars = {x["id"] for x in after["characters"]}
        facts = {x["id"] for x in after["facts"]}
        events = {x["id"] for x in after["events"]}
        self.assertIn("char_live", chars)
        self.assertNotIn("char_dead", chars)
        self.assertIn("fact_live", facts)
        self.assertNotIn("fact_dead", facts)
        self.assertNotIn("evt_dead", events)

    def test_branch_isolation_no_cross_branch_leak(self):
        self._set_metadata(self.s1["scene_uid"], {"continuity_review": {
            "establishes": [{"character_uid": "char_a", "fact_id": "fact_a"}],
        }})
        self.a.ensure_branch("b2", "s2", "chat-2")
        other = project_mentions(self.a, "b2", author_access=True)
        self.assertEqual(other["characters"], [])
        self.assertEqual(other["facts"], [])
        self.assertEqual(other["events"], [])

    def test_author_access_required(self):
        with self.assertRaises(PermissionError):
            project_mentions(self.a, "b1", author_access=False)

    def test_branch_change_during_projection_maps_to_version_conflict(self):
        version = self.a.get_state_version("b1")
        with patch.object(self.a, "get_state_version", side_effect=[version, version + 1]):
            with self.assertRaises(VersionConflict):
                project_mentions(self.a, "b1", author_access=True)

    def test_projection_has_no_natural_language_inference(self):
        self._set_metadata(self.s1["scene_uid"], {"continuity_review": {
            "requires": [{"character_uid": "char_a", "fact_id": "fact_x"}],
        }})
        result = project_mentions(self.a, "b1", author_access=True)
        self.assertFalse(result["natural_language_inference"])
        self.assertEqual(result["scope"], "explicit_scene_metadata_and_author_declared_continuity")



class MentionProjectionScaleTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("b1", "s1", "chat")
        self.a.create_writing_object("b1", "project", "Novel")
        self.book = self.a.create_writing_object("b1", "book", "Book")
        chapter = self.a.create_writing_object("b1", "chapter", "Chapter", self.book["book_uid"])
        self.chapter_uid = chapter["chapter_uid"]
        self.scenes = []
        for i in range(220):
            scene = self.a.create_writing_object("b1", "scene", f"Scene {i}", self.chapter_uid)
            self.scenes.append(scene)
            self.a.db.exec(
                "INSERT INTO writing_object_state "
                "(branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
                "VALUES (?,'scene',?,'drafting','',?,?) "
                "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET metadata=excluded.metadata",
                ("b1", scene["scene_uid"], json.dumps({"continuity_review": {
                    "requires": [{"character_uid": f"char_{i % 15}", "fact_id": f"fact_{i % 25}"}],
                    "establishes": [{"character_uid": f"char_{i % 15}", "fact_id": f"fact_{(i+1) % 25}"}],
                    "event_links": [{"event_id": f"evt_{i % 30}", "character_uid": f"char_{i % 15}", "location_uid": f"loc_{i % 10}"}],
                }}), 1))
        self.a.db.commit()

    def tearDown(self):
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def test_large_projection_is_deterministic_and_complete(self):
        import time
        t0 = time.perf_counter()
        p1 = project_mentions(self.a, "b1", author_access=True)
        dt1 = time.perf_counter() - t0
        t1 = time.perf_counter()
        p2 = project_mentions(self.a, "b1", author_access=True)
        dt2 = time.perf_counter() - t1
        # Deterministic rebuild-on-read.
        self.assertEqual(p1["characters"], p2["characters"])
        self.assertEqual(p1["locations"], p2["locations"])
        self.assertEqual(p1["events"], p2["events"])
        self.assertEqual(p1["facts"], p2["facts"])
        self.assertEqual(p1["state_version"], p2["state_version"])
        # Completeness / stable ordering.
        self.assertEqual(len(p1["characters"]), 15)
        self.assertEqual(len(p1["locations"]), 10)
        self.assertEqual(len(p1["events"]), 30)
        self.assertEqual(len(p1["facts"]), 25)
        self.assertEqual([x["id"] for x in p1["characters"]], sorted(x["id"] for x in p1["characters"]))
        # Sanity guard against accidental catastrophic slowdown (not a microbenchmark claim).
        self.assertLess(dt1, 5.0)
        self.assertLess(dt2, 5.0)
        print(f"mention_projection 220 scenes: first={dt1*1000:.2f}ms second={dt2*1000:.2f}ms")

    def test_large_projection_excludes_tombstoned_scene(self):
        # Tombstone one scene that is the only source of a unique target.
        unique_scene = self.scenes[0]
        self.a.db.exec(
            "INSERT INTO writing_object_state (branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at,lifecycle_state) "
            "VALUES (?,'scene',?,'archived','',?,?,'active') "
            "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET metadata=excluded.metadata,lifecycle_state='active'",
            ("b1", unique_scene["scene_uid"], json.dumps({"continuity_review": {
                "establishes": [{"character_uid": "char_unique", "fact_id": "fact_unique"}],
                "event_links": [{"event_id": "evt_unique", "location_uid": "loc_unique"}],
            }}), 3))
        self.a.db.commit()
        before = project_mentions(self.a, "b1", author_access=True)
        self.assertIn("char_unique", {x["id"] for x in before["characters"]})
        self.a.db.exec(
            "UPDATE writing_object_state SET lifecycle_state='tombstoned' "
            "WHERE branch_uid=? AND object_type='scene' AND object_uid=?",
            ("b1", unique_scene["scene_uid"]))
        self.a.db.commit()
        after = project_mentions(self.a, "b1", author_access=True)
        self.assertNotIn("char_unique", {x["id"] for x in after["characters"]})
        self.assertNotIn("fact_unique", {x["id"] for x in after["facts"]})
        self.assertNotIn("evt_unique", {x["id"] for x in after["events"]})
        self.assertNotIn("loc_unique", {x["id"] for x in after["locations"]})


if __name__ == "__main__":
    unittest.main()
