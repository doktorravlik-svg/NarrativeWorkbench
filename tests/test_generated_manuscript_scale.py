"""Deterministic generated manuscript scale fixture (kept separate from readable Estaran data)."""
import tempfile
import unittest
from pathlib import Path

from novelforge_adapter import Adapter

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [], "fields": {}}


class GeneratedManuscriptScaleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.adapter = Adapter(str(Path(self.tmp.name) / "scale.db"), REGISTRY)
        self.adapter.ensure_branch("scale-main", "scale-story", "scale-chat")

    def tearDown(self):
        self.adapter.close()
        self.tmp.cleanup()

    def test_reproducible_chapter_scene_generation_and_hierarchy_integrity(self):
        project = self.adapter.create_writing_object("scale-main", "project", "Generated Scale Fixture")
        book = self.adapter.create_writing_object(
            "scale-main", "book", "Book 01", project["project_uid"])

        # Deliberately modest and deterministic for the normal CI suite:
        # 12 chapters × 10 scenes = 120 scenes, without timing assertions.
        expected_chapters = 12
        scenes_per_chapter = 10
        expected_scenes = expected_chapters * scenes_per_chapter
        created_chapters = []
        created_scenes = []

        for chapter_index in range(expected_chapters):
            chapter = self.adapter.create_writing_object(
                "scale-main", "chapter", f"Chapter {chapter_index + 1:02d}", book["book_uid"])
            created_chapters.append(chapter)
            for scene_index in range(scenes_per_chapter):
                scene = self.adapter.create_writing_object(
                    "scale-main", "scene",
                    f"Chapter {chapter_index + 1:02d} — Scene {scene_index + 1:02d}",
                    chapter["chapter_uid"])
                created_scenes.append(scene)

        hierarchy = self.adapter.get_writing_hierarchy("scale-main")
        self.assertEqual(len(hierarchy["chapters"]), expected_chapters)
        self.assertEqual(len(hierarchy["scenes"]), expected_scenes)
        self.assertEqual(
            {row["chapter_uid"] for row in hierarchy["scenes"]},
            {row["chapter_uid"] for row in created_chapters},
        )
        self.assertEqual(
            {row["scene_uid"] for row in hierarchy["scenes"]},
            {row["scene_uid"] for row in created_scenes},
        )
        self.assertEqual(self.adapter.get_state_version("scale-main"),
                         1 + expected_chapters + expected_scenes)


if __name__ == "__main__":
    unittest.main()
