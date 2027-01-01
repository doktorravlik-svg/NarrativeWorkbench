import json
import os
import tempfile
import unittest

from novelforge_adapter import Adapter


REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {
        "item.owner": "mutable",
        "secret.known_by": "mutable",
        "item.status": "mutable",
        "knowledge.belief": "mutable",
    },
}


class TemporalTruthFixturesTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.path = handle.name
        self.a = Adapter(self.path, REGISTRY)
        self.a.ensure_branch("b1", "s1", "chat")
        self.a.create_writing_object("b1", "project", "Novel")
        self.book = self.a.create_writing_object("b1", "book", "Book")
        self.chapter = self.a.create_writing_object("b1", "chapter", "Chapter", self.book["book_uid"])

    def tearDown(self):
        self.a.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass

    def _scene(self, title):
        return self.a.create_writing_object("b1", "scene", title, self.chapter["chapter_uid"])

    def _set_scene(self, scene_uid, **fields):
        v = self.a.get_state_version("b1")
        return self.a.update_writing_metadata("b1", "scene", scene_uid, fields, v)

    def _set_continuity(self, scene_uid, block):
        self.a.db.exec(
            "INSERT INTO writing_object_state (branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
            "VALUES (?,'scene',?,'drafting','',?,?) "
            "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET metadata=excluded.metadata",
            ("b1", scene_uid, json.dumps({"continuity_review": block}), 1))
        self.a.db.commit()

    def test_flashback_preserves_story_time_and_current_recorded_state(self):
        s1 = self._scene("Day1")
        s2 = self._scene("Day10")
        s3 = self._scene("FlashbackDay2")  # later narrative order, earlier story time

        self._set_scene(s1["scene_uid"], story_time_anchor="Day 1 08:00")
        self._set_scene(s2["scene_uid"], story_time_anchor="Day 10 09:00")
        self._set_scene(s3["scene_uid"], story_time_anchor="Day 2 12:00")

        # Narrative order is scene creation/order, not story time.
        hier = self.a.get_writing_hierarchy("b1")
        scenes = [s for s in hier.get("scenes", []) if s.get("chapter_uid") == self.chapter["chapter_uid"]]
        order = [s["scene_uid"] for s in sorted(scenes, key=lambda x: (x.get("order_index", 0), x.get("scene_uid", "")))]
        self.assertEqual(order, [s1["scene_uid"], s2["scene_uid"], s3["scene_uid"]])

        # Link same event to all scenes with explicit story_time in flashback.
        self._set_continuity(s1["scene_uid"], {"event_links": [{"event_id": "E1", "story_time": "Day 1 08:00"}]})
        self._set_continuity(s2["scene_uid"], {"event_links": [{"event_id": "E1", "story_time": "Day 10 09:00"}]})
        self._set_continuity(s3["scene_uid"], {"event_links": [{"event_id": "E1", "story_time": "Day 2 12:00"}]})

        timeline = self.a.get_event_link_timeline("b1", "E1")
        self.assertEqual(timeline["link_count"], 3)
        by_scene = {row["scene_uid"]: row for row in timeline["links"]}
        self.assertEqual(by_scene[s3["scene_uid"]]["scene_story_time_anchor"], "Day 2 12:00")
        self.assertEqual(by_scene[s2["scene_uid"]]["scene_story_time_anchor"], "Day 10 09:00")
        # Narrative order remains s1,s2,s3 even though story_time of s3 is earlier than s2.
        self.assertLess(order.index(s2["scene_uid"]), order.index(s3["scene_uid"]))

        # Recorded/current ledger state changes by commits (recorded time / version), not by flashback scene.
        self.a.ingest_events("b1", [{"seq": 1, "when": "Day 10, 09:00", "actors": "hero",
            "action": "status changes", "outcome": "injured", "consequence": "needs care", "priority": "P1"}], "msg0")
        v = self.a.get_state_version("b1")
        res = self.a.commit("b1", [{"type": "item", "id": "hero", "field": "status", "scope": "mutable",
                                    "ref": "E0001", "was": "ok", "now": "injured", "cause": "battle",
                                    "when": "Day 10, 09:00", "certainty": "confirmed", "status": "active"}],
                            "msg1", "sw1", expected_version=v)
        self.assertEqual(res, "committed")
        rec = [dict(r) for r in self.a.db.query("SELECT * FROM ledger WHERE branch_uid=?", ("b1",))][0]
        self.assertEqual(rec["now_value"], "injured")
        self.assertEqual(rec["when_day"], 10)
        # Later flashback scene does not mutate recorded ledger fact.
        self._set_continuity(s3["scene_uid"], {"event_links": [{"event_id": "E1", "story_time": "Day 2 12:00"}], "establishes": []})
        rec2 = [dict(r) for r in self.a.db.query("SELECT * FROM ledger WHERE branch_uid=?", ("b1",))][0]
        self.assertEqual(rec2["now_value"], "injured")
        self.assertEqual(rec2["record_version"], rec["record_version"])

    def test_parallel_scenes_same_story_time_no_false_presence_conflict(self):
        s1 = self._scene("A at market")
        s2 = self._scene("B at harbor")
        s3 = self._scene("A leaves market")
        self._set_scene(s1["scene_uid"], story_time_anchor="Day 5 14:00", pov_uid="char_a", location_uid="loc_market")
        self._set_scene(s2["scene_uid"], story_time_anchor="Day 5 14:00", pov_uid="char_b", location_uid="loc_harbor")
        self._set_scene(s3["scene_uid"], story_time_anchor="Day 5 15:00", pov_uid="char_a", location_uid="loc_road")

        # Two simultaneous scenes establish different characters in different locations.
        self._set_continuity(s1["scene_uid"], {"establishes_presence": [{"character_uid": "char_a", "location_uid": "loc_market"}]})
        self._set_continuity(s2["scene_uid"], {"establishes_presence": [{"character_uid": "char_b", "location_uid": "loc_harbor"}]})
        # Scene 3 requires A to be in market before departure/transition.
        self._set_continuity(s3["scene_uid"], {
            "requires_presence": [{"character_uid": "char_a", "location_uid": "loc_market"}],
            "departures": [{"character_uid": "char_a", "location_uid": "loc_market"}],
            "arrivals": [{"character_uid": "char_a", "location_uid": "loc_road"}],
        })

        review = self.a.review_declared_continuity("b1", s3["scene_uid"])
        codes = {f["code"] for f in review["findings"]}
        # No false conflict from parallel B/harbor scene.
        self.assertNotIn("declared_presence_prerequisite_unmet", codes)
        self.assertNotIn("declared_departure_without_presence", codes)
        presence = review.get("declared_presence_after_scene") or {}
        self.assertEqual(presence.get("char_a"), ["loc_road"])
        self.assertEqual(presence.get("char_b"), ["loc_harbor"])

    def test_character_belief_does_not_override_world_fact(self):
        self.a.ingest_events("b1", [{"seq": 1, "when": "Day 1, 10:00", "actors": "mira",
            "action": "hears rumor", "outcome": "confused", "consequence": "acts", "priority": "P1"}], "msg0")
        v = self.a.get_state_version("b1")
        # World fact: artifact is fake.
        res = self.a.commit("b1", [{"type": "item", "id": "artifact", "field": "status", "scope": "mutable",
                                    "ref": "E0001", "was": "unknown", "now": "fake", "cause": "appraisal",
                                    "when": "Day 1, 10:00", "certainty": "confirmed", "status": "active",
                                    "epistemic_role": "world_fact"}],
                            "msg1", "sw1", expected_version=v)
        self.assertEqual(res, "committed")
        v = self.a.get_state_version("b1")
        # Character belief: Mira believes artifact is real (separate record).
        res = self.a.commit("b1", [{"type": "knowledge", "id": "chr-mira", "field": "belief", "scope": "mutable",
                                    "ref": "E0001", "was": "unknown", "now": "artifact is real",
                                    "cause": "heard market rumor", "when": "Day 1, 10:00",
                                    "certainty": "rumor", "status": "active", "source": "market witness",
                                    "known_by": ["chr-mira"], "visibility": "character",
                                    "epistemic_role": "character_belief"}],
                            "msg2", "sw2", expected_version=v)
        self.assertEqual(res, "committed")

        rows = [dict(r) for r in self.a.db.query("SELECT * FROM ledger WHERE branch_uid=? ORDER BY record_uid", ("b1",))]
        world = [r for r in rows if r["epistemic_role"] == "world_fact"]
        belief = [r for r in rows if r["epistemic_role"] == "character_belief"]
        self.assertEqual(len(world), 1)
        self.assertEqual(len(belief), 1)
        self.assertEqual(world[0]["now_value"], "fake")
        self.assertEqual(belief[0]["now_value"], "artifact is real")
        # Belief record is isolated: world fact value unchanged; different record/role.
        self.assertNotEqual(world[0]["record_uid"], belief[0]["record_uid"])
        self.assertEqual(world[0]["now_value"], "fake")


if __name__ == "__main__":
    unittest.main()
