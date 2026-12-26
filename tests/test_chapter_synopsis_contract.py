import json
import unittest

from novelforge_adapter.contracts.chapter_summary import decode_chapter_synopsis
from novelforge_adapter.memory_queue import MemoryQueueMixin


class ChapterSynopsisContractTests(unittest.TestCase):
    def setUp(self):
        self.valid = dict(synopsis_text="A chapter.", source_manifest_hash="a" * 64,
                          generator_version="model", profile_version="1")

    def encode(self, value):
        return json.dumps(value).encode()

    def test_valid_and_immutable(self):
        result = decode_chapter_synopsis(self.encode(self.valid))
        self.assertEqual(result.synopsis_text, "A chapter.")
        with self.assertRaises(AttributeError):
            result.synopsis_text = "changed"

    def test_reject_invalid_payloads(self):
        for change in (dict(extra=1), dict(synopsis_text=1),
                       dict(synopsis_text=" "), dict(source_manifest_hash="x"),
                       dict(generator_version="")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                decode_chapter_synopsis(self.encode({**self.valid, **change}))
        missing = dict(self.valid)
        del missing["profile_version"]
        with self.assertRaises(ValueError):
            decode_chapter_synopsis(self.encode(missing))
        with self.assertRaises(ValueError):
            decode_chapter_synopsis(b"{")
        with self.assertRaises(ValueError):
            decode_chapter_synopsis(self.encode(self.valid), max_bytes=2)

    def test_reserved_identity(self):
        self.assertEqual(MemoryQueueMixin.MEMORY_TASK_CHAPTER_SYNOPSIS,
                         "generate_chapter_summary_rollup")
        self.assertEqual(MemoryQueueMixin.MEMORY_OPERATION_CHAPTER_SYNOPSIS,
                         "chapter_llm_synopsis")
