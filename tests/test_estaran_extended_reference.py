"""Extended Estaran reference coverage: hierarchy, POV metadata and failure cases."""
import json
import tempfile
import unittest
from pathlib import Path

from novelforge_adapter import Adapter, StorageError

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {}}


class EstaranExtendedReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adapter = Adapter(str(Path(self.tmp.name) / "extended.db"), REGISTRY)
        self.adapter.ensure_branch("estaran-main", "estaran-story", "estaran-chat")
        self.project = self.adapter.create_writing_object("estaran-main", "project", "The Estaran Archipelago")
        self.book = self.adapter.create_writing_object(
            "estaran-main", "book", "Book I — The Missing Register", self.project["project_uid"])
        self.chapter1 = self.adapter.create_writing_object(
            "estaran-main", "chapter", "I. The Archive", self.book["book_uid"])
        self.chapter2 = self.adapter.create_writing_object(
            "estaran-main", "chapter", "II. The Drowned Tower", self.book["book_uid"])
        self.scene1 = self.adapter.create_writing_object(
            "estaran-main", "scene", "The Missing Page", self.chapter1["chapter_uid"])
        self.scene2 = self.adapter.create_writing_object(
            "estaran-main", "scene", "A Second Bell", self.chapter2["chapter_uid"])

    def tearDown(self):
        self.adapter.close()
        self.tmp.cleanup()

    def test_two_pov_chapter_scene_hierarchy_and_branch_state(self):
        version = self.adapter.get_state_version("estaran-main")
        self.adapter.update_writing_metadata(
            "estaran-main", "scene", self.scene1["scene_uid"],
            {"pov_uid": "lyra", "story_time_start": "Day 1, 16:40"}, version)
        version = self.adapter.get_state_version("estaran-main")
        self.adapter.update_writing_metadata(
            "estaran-main", "scene", self.scene2["scene_uid"],
            {"pov_uid": "maelin", "story_time_start": "Day 2, 02:15"}, version)
        tree = self.adapter.get_writing_hierarchy("estaran-main")
        self.assertEqual([x["title"] for x in tree["chapters"]],
                         ["I. The Archive", "II. The Drowned Tower"])
        self.assertEqual({x["scene_uid"] for x in tree["scenes"]},
                         {self.scene1["scene_uid"], self.scene2["scene_uid"]})
        lyra = self.adapter.get_writing_target("estaran-main", "scene", self.scene1["scene_uid"])
        maelin = self.adapter.get_writing_target("estaran-main", "scene", self.scene2["scene_uid"])
        self.assertEqual(json.loads(lyra["state"]["metadata"])["pov_uid"], "lyra")
        self.assertEqual(json.loads(maelin["state"]["metadata"])["pov_uid"], "maelin")

        self.adapter.ensure_branch("estaran-lyra-alt", "estaran-story", "estaran-alt-chat",
                                   parent="estaran-main")
        fork_version = self.adapter.get_state_version("estaran-lyra-alt")
        self.adapter.update_writing_metadata(
            "estaran-lyra-alt", "scene", self.scene2["scene_uid"],
            {"pov_uid": "lyra"}, fork_version)
        parent = self.adapter.get_writing_target("estaran-main", "scene", self.scene2["scene_uid"])
        child = self.adapter.get_writing_target("estaran-lyra-alt", "scene", self.scene2["scene_uid"])
        self.assertEqual(json.loads(parent["state"]["metadata"])["pov_uid"], "maelin")
        self.assertEqual(json.loads(child["state"]["metadata"])["pov_uid"], "lyra")

    def test_failed_cross_story_write_does_not_change_either_branch(self):
        self.adapter.ensure_branch("other-story", "other-story-id", "other-chat")
        other = self.adapter.create_writing_object("other-story", "project", "Unrelated")
        main_before = self.adapter.get_state_version("estaran-main")
        other_before = self.adapter.get_state_version("other-story")
        with self.assertRaises(StorageError):
            self.adapter.create_writing_object(
                "other-story", "scene", "Forbidden", self.chapter1["chapter_uid"])
        self.assertEqual(self.adapter.get_state_version("estaran-main"), main_before)
        self.assertEqual(self.adapter.get_state_version("other-story"), other_before)
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_child_stale_write_does_not_mutate_parent_or_child(self):
        self.adapter.ensure_branch("estaran-alt", "estaran-story", "estaran-alt-chat",
                                   parent="estaran-main")
        parent_before = self.adapter.get_writing_target("estaran-main", "scene", self.scene1["scene_uid"])
        old_version = self.adapter.get_state_version("estaran-alt")
        self.adapter.update_writing_metadata("estaran-alt", "scene", self.scene1["scene_uid"],
                                             {"pov_uid": "maelin"}, old_version)
        child_before = self.adapter.get_writing_target("estaran-alt", "scene", self.scene1["scene_uid"])
        current_version = self.adapter.get_state_version("estaran-alt")
        with self.assertRaises(StorageError):
            self.adapter.update_writing_metadata("estaran-alt", "scene", self.scene1["scene_uid"],
                                                 {"pov_uid": "lyra"}, old_version)
        self.assertEqual(self.adapter.get_state_version("estaran-alt"), current_version)
        self.assertEqual(self.adapter.get_writing_target("estaran-alt", "scene", self.scene1["scene_uid"]),
                         child_before)
        self.assertEqual(self.adapter.get_writing_target("estaran-main", "scene", self.scene1["scene_uid"]),
                         parent_before)
        self.assertEqual(self.adapter.db.query("PRAGMA foreign_key_check"), [])

    def test_cross_story_parent_is_rejected(self):
        self.adapter.ensure_branch("other-story", "other-story-id", "other-chat")
        other_project = self.adapter.create_writing_object("other-story", "project", "Unrelated")
        with self.assertRaises(StorageError):
            self.adapter.create_writing_object(
                "other-story", "chapter", "Invalid cross-story chapter", self.book["book_uid"])

    def test_stale_branch_version_is_rejected(self):
        version = self.adapter.get_state_version("estaran-main")
        self.adapter.update_writing_metadata(
            "estaran-main", "scene", self.scene1["scene_uid"], {"pov_uid": "lyra"}, version)
        with self.assertRaises(StorageError):
            self.adapter.update_writing_metadata(
                "estaran-main", "scene", self.scene2["scene_uid"], {"pov_uid": "maelin"}, version)

    def test_invalid_metadata_is_rejected_without_version_change(self):
        version = self.adapter.get_state_version("estaran-main")
        with self.assertRaises(StorageError):
            self.adapter.update_writing_metadata(
                "estaran-main", "scene", self.scene1["scene_uid"], {"unknown_field": "value"}, version)
        self.assertEqual(self.adapter.get_state_version("estaran-main"), version)


if __name__ == "__main__":
    unittest.main()
