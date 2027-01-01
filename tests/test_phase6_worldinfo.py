"""Phase 6 slice 5: SillyTavern World Info + Author's Note compatibility."""

import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from novelforge_adapter import Adapter
from novelforge_adapter.common import VersionConflict
from novelforge_adapter.world_info import world_info_source_digest
from novelforge_runtime.worldinfo import (
    build_world_info_export, normalize_world_info, parse_world_info,
    preview_world_info)

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"character.name": "mutable", "location.name": "mutable"},
}

LOREBOOK = {
    "name": "Test Book", "scanDepth": 2, "tokenBudget": 300, "fooTop": 1,
    "entries": {
        "0": {"uid": 0, "key": ["Alice"], "content": "Alice guards the gate.",
              "constant": True, "customField": 42, "probability": 50},
        "1": {"uid": 1, "key": ["Bob"], "content": "Bob left the city.",
              "disable": True},
        "2": {"uid": 2, "key": ["Gate"], "keysecondary": ["night"],
              "content": "The gate closes at night.", "selective": True,
              "selectiveLogic": 0},
    },
}


class _Fixture:
    def __init__(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.adapter = Adapter(self.path, REGISTRY)
        self.adapter.ensure_branch("b1", "story-1", "chat-1")
        self.project = self.adapter.create_writing_object("b1", "project", "Novel")
        self.book = self.adapter.create_writing_object(
            "b1", "book", "Book 1", parent_uid=self.project["project_uid"])
        self.chapter = self.adapter.create_writing_object(
            "b1", "chapter", "Chapter 1", parent_uid=self.book["book_uid"])
        self.scene = self.adapter.create_writing_object(
            "b1", "scene", "Scene 1", parent_uid=self.chapter["chapter_uid"])
        # Simulate a host that has explicitly classified every fixture entry.
        # Production host integrations must provide their own current envelope.
        original_resolve = self.adapter.resolve_world_info
        def resolve_with_fixture_policy(branch_uid):
            result = original_resolve(branch_uid)
            if not isinstance(result, dict) or not isinstance(result.get("entries"), list):
                return result
            resolved = dict(result)
            resolved["entries"] = []
            for raw in result["entries"]:
                if not isinstance(raw, dict):
                    continue
                entry = dict(raw)
                entry["host_revision"] = 1
                entry["source_policy"] = {
                    "source_uid": entry.get("uid"),
                    "source_hash": world_info_source_digest(entry),
                    "policy_revision": 1,
                    "host_revision": "1",
                    "visibility": "character",
                    "epistemic_role": "world_fact",
                    "known_by": [],
                }
                resolved["entries"].append(entry)
            return resolved
        self.adapter.resolve_world_info = resolve_with_fixture_policy

    def close(self):
        self.adapter.close()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.unlink(self.path + suffix)
            except OSError:
                pass


class SillyTavern120FilterSemanticsTests(unittest.TestCase):
    def test_one_of_required_excluded_and_persona(self):
        from novelforge_adapter.world_info import evaluate_character_filter
        rules = [
            {"type": "character", "name": "Alice", "state": "oneOf"},
            {"type": "character", "name": "Bob", "state": "oneOf"},
            {"type": "tag", "name": "mages", "state": "required"},
            {"type": "persona", "name": "avatar-1", "state": "required"},
            {"type": "tag", "name": "spoilers", "state": "excluded"},
        ]
        self.assertTrue(evaluate_character_filter(rules, character="Alice", tags=["mages"], persona="avatar-1"))
        self.assertFalse(evaluate_character_filter(rules, character="Carol", tags=["mages"], persona="avatar-1"))
        self.assertFalse(evaluate_character_filter(rules, character="Alice", tags=["mages", "spoilers"], persona="avatar-1"))
        self.assertFalse(evaluate_character_filter(rules, character="Alice", tags=["mages"], persona="avatar-2"))

    def test_invalid_filter_fails_closed(self):
        from novelforge_adapter.world_info import evaluate_character_filter
        self.assertFalse(evaluate_character_filter([{"type": "future", "name": "x", "state": "oneOf"}]))
        self.assertFalse(evaluate_character_filter([{"type": "tag", "name": "x", "state": "unknown"}]))
        self.assertFalse(evaluate_character_filter({"names": ["Alice"]}))

    def test_activation_does_not_return_filtered_content(self):
        from novelforge_adapter.world_info import evaluate_world_info_activation
        book = {"entries": [{"uid": 7, "constant": True, "content": "DENIED_SENTINEL",
                 "characterFilter": [{"type": "persona", "name": "avatar-2", "state": "required"}]}]}
        denied = evaluate_world_info_activation(book, [], state_snapshot={"persona": "avatar-1"})
        self.assertEqual(denied[0]["reason"], "character_filter_mismatch")
        self.assertEqual(denied[0]["content"], "")

    def test_malformed_active_tag_state_fails_closed_without_exception(self):
        from novelforge_adapter.world_info import evaluate_character_filter
        rule = [{"type": "tag", "name": "mages", "state": "required"}]
        self.assertFalse(evaluate_character_filter(rule, tags=[{"not": "a tag id"}]))
        self.assertFalse(evaluate_character_filter(rule, tags="mages"))

class SillyTavern120FilterRoundTripTests(unittest.TestCase):
    def test_legacy_filter_object_and_intermediate_array_migrate_like_st_120(self):
        legacy = {"entries": [
            {"uid": 101, "content": "include lore", "characterFilter": {
                "isExclude": False, "names": ["Alice", "Bob"], "tags": ["mages"]}},
            {"uid": 102, "content": "exclude lore", "characterFilter": {
                "isExclude": True, "names": ["Carol"], "tags": ["spoilers"]}},
            {"uid": 103, "content": "intermediate lore", "characterFilter": [
                {"type": "tag", "name": "secret", "exclude": True}]},
        ]}
        normalized = normalize_world_info(legacy)
        self.assertEqual(normalized["entries"][0]["characterFilter"], [
            {"type": "character", "name": "Alice", "state": "oneOf"},
            {"type": "character", "name": "Bob", "state": "oneOf"},
            {"type": "tag", "name": "mages", "state": "required"}])
        self.assertEqual(normalized["entries"][1]["characterFilter"], [
            {"type": "character", "name": "Carol", "state": "excluded"},
            {"type": "tag", "name": "spoilers", "state": "excluded"}])
        self.assertEqual(normalized["entries"][2]["characterFilter"], [
            {"type": "tag", "name": "secret", "state": "excluded"}])
        exported = build_world_info_export(normalized)
        self.assertEqual(exported["entries"]["101"]["characterFilter"],
                         normalized["entries"][0]["characterFilter"])

    def test_invalid_legacy_filter_shapes_are_rejected(self):
        bad = [
            {"isExclude": "yes", "names": ["Alice"], "tags": []},
            {"isExclude": False, "names": "Alice", "tags": []},
            {"isExclude": False, "names": ["Alice"], "tags": [None]},
            {"unexpected": True},
        ]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_world_info({"entries": [{"uid": 104, "content": "x",
                                                   "characterFilter": value}]})

    def test_character_filter_round_trip_and_validation(self):
        raw = {"entries": [{"uid": 91, "content": "persona lore", "characterFilter": [
            {"type": "persona", "name": "avatar-1", "state": "required"},
            {"type": "tag", "name": "spoilers", "state": "excluded"}]}]}
        normalized = normalize_world_info(raw)
        exported = build_world_info_export(normalized)
        self.assertEqual(exported["entries"]["91"]["characterFilter"], raw["entries"][0]["characterFilter"])
        for bad in ([{"type": "persona", "name": "avatar-1", "state": "mandatory"}],
                    [{"type": "unknown", "name": "x", "state": "oneOf"}], "not-an-array"):
            with self.assertRaises(ValueError):
                normalize_world_info({"entries": [{"uid": 92, "content": "x", "characterFilter": bad}]})

class LocationResolutionExactTests(unittest.TestCase):
    def test_no_partial_or_ambiguous_casefold_match(self):
        fx = _Fixture()
        try:
            a = fx.adapter
            for eid in ("North Gate", "North Gatehouse", "Straße", "STRASSE"):
                a.db.exec("INSERT INTO init_cards (card_uid,branch_uid,card_type,entity_id,payload,"
                          "content_hash,lifecycle_state) VALUES (?,?,?,?,?,?,'active')",
                          ("loc-" + eid, "b1", "location", eid, "{}", "0" * 64))
            self.assertEqual(a._resolve_entity_id("b1", "location", "north gate"),
                             ("North Gate", True))
            self.assertEqual(a._resolve_entity_id("b1", "location", "Gate"), ("Gate", False))
            self.assertEqual(a._resolve_entity_id("b1", "location", "strasse"),
                             ("strasse", False))
        finally:
            fx.close()


class MapperTests(unittest.TestCase):
    def test_roundtrip_preserves_unknown_and_ignored(self):
        normalized, report = parse_world_info(LOREBOOK)
        self.assertEqual(report["entry_count"], 3)
        self.assertEqual(report["unknown_top_level_fields"], ["fooTop"])
        self.assertIn("customField", report["entries"][0]["unknown_fields"])
        # probability is interpreted by 4B turn-scoped activation, not ignored.
        self.assertNotIn("probability", report["entries"][0]["ignored_fields"])
        exported = build_world_info_export(normalized)
        self.assertEqual(exported["entries"]["0"]["content"],
                         "Alice guards the gate.")
        self.assertEqual(exported["entries"]["0"]["customField"], 42)
        self.assertEqual(exported["entries"]["0"]["probability"], 50)
        self.assertEqual(exported["fooTop"], 1)
        self.assertEqual(exported["scanDepth"], 2)
        self.assertEqual(exported["tokenBudget"], 300)

    def test_source_policy_roundtrip_is_first_class(self):
        envelope = {"source_uid": 7, "source_hash": "a" * 64,
                    "policy_revision": 3, "host_revision": "host-r9",
                    "visibility": "character", "epistemic_role": "world_fact",
                    "known_by": []}
        normalized = normalize_world_info({"entries": [
            {"uid": 7, "content": "Public fact.", "source_policy": envelope}]})
        self.assertNotIn("source_policy", normalized["entries"][0])
        self.assertEqual(normalized["entries"][0]["extensions"]["_untrusted_source_policy"], envelope)
        self.assertNotIn("_novelforge_unknown", normalized["entries"][0]["extensions"])
        exported = build_world_info_export(normalized)
        self.assertEqual(exported["entries"]["7"]["source_policy"], envelope)

    def test_legacy_world_info_remains_unclassified(self):
        normalized = normalize_world_info({"entries": [
            {"uid": 8, "content": "Legacy lore."}]})
        self.assertNotIn("source_policy", normalized["entries"][0])
        exported = build_world_info_export(normalized)
        self.assertNotIn("source_policy", exported["entries"]["8"])

    def test_duplicate_uid_renumbered(self):
        book = {"entries": [{"uid": 0, "content": "One."},
                            {"uid": 0, "content": "Two."}]}
        normalized, report = parse_world_info(book)
        self.assertEqual([e["uid"] for e in normalized["entries"]], [0, 1])
        self.assertTrue(any("duplicate" in w for w in report["warnings"]))

    def test_missing_content_rejected(self):
        with self.assertRaises(ValueError):
            normalize_world_info({"entries": {"0": {"uid": 0, "key": ["x"]}}})

    def test_bare_list_and_json_string_accepted(self):
        normalized = normalize_world_info([{"uid": 3, "content": "Solo."}])
        self.assertEqual(normalized["entries"][0]["uid"], 3)
        self.assertEqual(len(normalized["entries"]), 1)
        normalized2 = normalize_world_info(json.dumps(LOREBOOK))
        self.assertEqual(normalized2["name"], "Test Book")
        preview = preview_world_info(LOREBOOK)
        self.assertEqual(preview["entry_count"], 3)
        self.assertNotIn("Alice guards", json.dumps(preview))


class StateConditionImportTests(unittest.TestCase):
    def test_roundtrip_and_reject_invalid_ast(self):
        condition = {"op": "eq", "path": "scene.location", "value": "Gate"}
        raw = {"entries": [{"uid": 1, "constant": True, "content": "lore",
                            "state_condition": condition}]}
        normalized = normalize_world_info(raw)
        self.assertEqual(build_world_info_export(normalized)["entries"]["1"]["state_condition"], condition)
        for bad in (None, {"op": "unknown", "path": "scene.location", "value": "Gate"}):
            with self.assertRaises(ValueError):
                normalize_world_info({"entries": [{"uid": 1, "content": "x", "state_condition": bad}]})

    def test_context_only_exposes_public_scene_fields(self):
        fx = _Fixture()
        try:
            a = fx.adapter
            entries = []
            for uid, path, value in ((1, "scene.location", "Gate"),
                                     (2, "scene.goal", "secret"),
                                     (3, "scene.region", "South")):
                entries.append({"uid": uid, "constant": True, "content": "lore-%d" % uid,
                                "state_condition": {"op": "eq", "path": path, "value": value}})
            a.update_project_metadata("b1", {"world_info": normalize_world_info({"entries": entries})},
                                      a.get_state_version("b1"))
            a.db.exec("INSERT INTO scene_state (scene_uid, branch_uid, region, location, when_day, "
                      "goal, present, payload, updated_at, lifecycle_state) "
                      "VALUES ('sc-condition','b1','North','Gate','Day 1','secret','Alice',?,1,'active')",
                      (json.dumps({"secret": "hidden"}),))
            ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
            texts = [x["now_value"] for x in ctx["blocks"] if x.get("rec_type") == "world_info"]
            self.assertEqual(texts, ["lore-1"])
        finally:
            fx.close()


class StateConditionACLIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()
        self.a = self.fx.adapter
        self.policy_directory = tempfile.TemporaryDirectory()
        self.policy_registry_path = str(Path(self.policy_directory.name) / "world-info-policy-registry.json")
        self._policy_env = patch.dict(os.environ, {
            "NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH": self.policy_registry_path,
        })
        self._policy_env.start()

    def tearDown(self):
        self.fx.close()
        self._policy_env.stop()
        self.policy_directory.cleanup()

    def install(self, entries):
        raw = {"entries": entries}
        self.a.update_project_metadata("b1", {"world_info": normalize_world_info(raw)},
                                       self.a.get_state_version("b1"))

    def condition(self, uid, path, value, op="eq"):
        return {"uid": uid, "constant": True, "content": "lore-%d" % uid,
                "state_condition": {"op": op, "path": path, "value": value}}

    def card(self, uid, entity, payload):
        self.a.db.exec(
            "INSERT INTO init_cards(card_uid,branch_uid,card_type,entity_id,payload,content_hash) "
            "VALUES (?,?,?,?,?,?)", (uid, "b1", "character", entity,
                                    json.dumps(payload), "0" * 64))

    def fact(self, uid, value, known_by):
        self.a.db.exec(
            "INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,field_path,scope,"
            "now_value,cause,certainty,known_by,content_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (uid, "b1", uid, "secret", "secret", "mutable", json.dumps(value),
             "test", "certain", json.dumps(known_by), "0" * 64))

    def lore(self, pov, participants):
        ctx = self.a.build_context("b1", pov, participants, budget=5000)
        return [b["now_value"] for b in ctx["blocks"] if b.get("rec_type") == "world_info"]

    def test_l3_only_observable_scalar_fields_and_ambiguous_values_fail_closed(self):
        self.card("alice", "Alice", {"appearance": "red coat", "knowledge": "hidden",
                                     "current_state": "private", "atmosphere": ["not scalar"]})
        self.install([self.condition(1, "canon.appearance", "red coat"),
                      self.condition(2, "canon.knowledge", "hidden"),
                      self.condition(3, "canon.current_state", "private"),
                      self.condition(4, "canon.atmosphere", "not scalar")])
        self.assertEqual(self.lore("Alice", ["Alice"]), ["lore-1"])
        self.card("bob", "Bob", {"appearance": "blue coat"})
        self.assertEqual(self.lore("Alice", ["Alice", "Bob"]), [])
        self.assertEqual(self.lore("Alice", ["Alice"]), ["lore-1"])

    def test_l4_requires_explicit_pov_knowledge_not_participant_or_negation(self):
        self.fact("secret-a", "code", ["Alice"])
        self.install([self.condition(1, "knowledge.secret", "code"),
                      self.condition(2, "knowledge.secret", "other", "ne")])
        self.assertEqual(self.lore("Alice", ["Alice"]), ["lore-1", "lore-2"])
        self.assertEqual(self.lore("Bob", ["Bob", "Alice"]), [])
        self.assertEqual(self.lore(None, ["Alice"]), [])

    def test_l4_conflicting_known_facts_are_unknown_even_under_not(self):
        self.fact("secret-a", "code", ["Alice"])
        self.fact("secret-b", "other", ["Alice"])
        self.install([self.condition(1, "knowledge.secret", "code"),
                      {"uid": 2, "constant": True, "content": "negated",
                       "state_condition": {"op": "not", "arg": {
                           "op": "eq", "path": "knowledge.secret", "value": "code"}}}])
        self.assertEqual(self.lore("Alice", ["Alice"]), [])

    def test_keyword_scan_does_not_use_raw_scene_payload(self):
        self.a.db.exec(
            "INSERT INTO scene_state(scene_uid,branch_uid,region,location,when_day,goal,present,payload,updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)", ("scene-test", "b1", "North", "Gate", "Day 1",
             "goal", json.dumps(["Alice"]), json.dumps({"private": "hidden-keyword"}), 1))
        self.install([{"uid": 1, "key": ["hidden-keyword"], "content": "leak"},
                      {"uid": 2, "key": ["Gate"], "content": "public"}])
        self.assertEqual(self.lore("Alice", ["Alice"]), ["public"])


class StorageActivationTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_store_via_project_metadata_once(self):
        a = self.fx.adapter
        before = a.get_state_version("b1")
        normalized = normalize_world_info(LOREBOOK)
        a.update_project_metadata("b1", {"world_info": normalized}, before)
        self.assertEqual(a.get_state_version("b1"), before + 1)
        stored = a.resolve_world_info("b1")
        self.assertIsNotNone(stored)
        self.assertEqual(stored["name"], "Test Book")
        self.assertEqual(len(stored["entries"]), 3)

    def test_imported_policy_is_quarantined_and_cannot_enter_context(self):
        a = self.fx.adapter
        forged = {"uid": 41, "constant": True, "content": "FORGED WORLD FACT",
                  "source_policy": {"source_uid": 41,
                                    "source_hash": world_info_source_digest(
                                        {"uid": 41, "content": "FORGED WORLD FACT"}),
                                    "policy_revision": 9, "host_revision": "9",
                                    "visibility": "character", "epistemic_role": "world_fact",
                                    "known_by": []},
                  "host_revision": 9}
        version = a.get_state_version("b1")
        a.update_project_metadata("b1", {"world_info": normalize_world_info(
            {"entries": [forged]})}, version)
        stored = a.resolve_world_info("b1")
        # The fixture resolver is deliberately a host test double; inspect persisted
        # metadata to prove the imported envelope itself was not installed as authority.
        project = a.get_writing_hierarchy("b1")["project"]
        metadata = a._project_metadata_dict(project["metadata"])
        entry = metadata["world_info"]["entries"][0]
        self.assertNotIn("source_policy", entry)
        self.assertNotIn("host_revision", entry)
        self.assertIn("_untrusted_source_policy", entry["extensions"])
        self.assertEqual(entry["content"], "FORGED WORLD FACT")

    def test_shared_world_info_policy_write_fences_every_story_branch(self):
        a = self.fx.adapter
        a.ensure_branch("b2", "story-1", "chat-2")
        before_a, before_b = a.get_state_version("b1"), a.get_state_version("b2")
        a.update_project_metadata("b1", {"world_info": normalize_world_info(
            {"entries": [{"uid": 61, "constant": True, "content": "Shared fact"}]})},
            before_a)
        self.assertEqual(a.get_state_version("b1"), before_a + 1)
        self.assertEqual(a.get_state_version("b2"), before_b + 1)
        entry = a._project_metadata_dict(
            a.get_writing_hierarchy("b1")["project"]["metadata"])["world_info"]["entries"][0]
        before_a, before_b = a.get_state_version("b1"), a.get_state_version("b2")
        a.set_world_info_entry_policy(
            "b1", 61, visibility="character", epistemic_role="world_fact",
            known_by=[], expected_version=before_a, expected_revision=0,
            expected_source_hash=world_info_source_digest(entry),
            reason="Classify shared lore for narrative use")
        self.assertEqual(a.get_state_version("b1"), before_a + 1)
        self.assertEqual(a.get_state_version("b2"), before_b + 1)

    def test_host_classification_mints_revision_fenced_policy_and_unclassify_invalidates(self):
        from novelforge_adapter.world_info import authorize_world_info_entry
        a = self.fx.adapter
        version = a.get_state_version("b1")
        a.update_project_metadata("b1", {"world_info": normalize_world_info(
            {"entries": [{"uid": 51, "constant": True, "content": "Host classified fact"}]})},
            version)
        hierarchy = a.get_writing_hierarchy("b1")
        metadata = a._project_metadata_dict(hierarchy["project"]["metadata"])
        entry = metadata["world_info"]["entries"][0]
        digest = world_info_source_digest(entry)
        version = a.get_state_version("b1")
        result = a.set_world_info_entry_policy(
            "b1", 51, visibility="character", epistemic_role="world_fact",
            known_by=[], expected_version=version, expected_revision=0,
            expected_source_hash=digest, reason="Author reviewed this public fact")
        classified = result["world_info"]["entries"][0]
        self.assertEqual(classified["host_revision"], 1)
        self.assertTrue(authorize_world_info_entry(classified, a.acl, "Alice", ["Alice"]))
        stale = dict(classified, host_revision=2)
        self.assertFalse(authorize_world_info_entry(stale, a.acl, "Alice", ["Alice"]))
        with self.assertRaises(VersionConflict):
            a.set_world_info_entry_policy(
                "b1", 51, visibility="character", epistemic_role="world_fact",
                known_by=[], expected_version=result["state_version"],
                expected_revision=0, expected_source_hash=digest,
                reason="Reject stale classification")
        cleared = a.set_world_info_entry_policy(
            "b1", 51, expected_version=result["state_version"],
            expected_revision=1, expected_source_hash=digest,
            reason="Remove classification pending review")
        entry2 = cleared["world_info"]["entries"][0]
        self.assertEqual(entry2["host_revision"], 2)
        self.assertNotIn("source_policy", entry2)
        self.assertFalse(authorize_world_info_entry(entry2, a.acl, "Alice", ["Alice"]))

    def test_version_conflict_writes_nothing(self):
        a = self.fx.adapter
        before = a.get_state_version("b1")
        normalized = normalize_world_info(LOREBOOK)
        with self.assertRaises(VersionConflict):
            a.update_project_metadata("b1", {"world_info": normalized}, before + 9)
        self.assertIsNone(a.resolve_world_info("b1"))
        self.assertEqual(a.get_state_version("b1"), before)

    def test_activation_constant_and_keywords(self):
        a = self.fx.adapter
        before = a.get_state_version("b1")
        a.update_project_metadata(
            "b1", {"world_info": normalize_world_info(LOREBOOK)}, before)
        a.db.exec(
            "INSERT INTO scene_state (scene_uid, branch_uid, region, location, when_day, "
            "goal, present, payload, updated_at, lifecycle_state) "
            "VALUES ('sc-1', 'b1', 'North', 'trigger alpha Gate night', 'Day 1', 'watch', 'Alice', ?, 1, 'active')",
            (json.dumps({"location": "Gate", "note": "night watch"}),))
        ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        texts = [b.get("now_value", "") for b in ctx["blocks"]
                 if b.get("rec_type") == "world_info"]
        self.assertIn("Alice guards the gate.", texts)
        self.assertIn("The gate closes at night.", texts)
        self.assertNotIn("Bob left the city.", texts)

    def test_author_note_save_resolve_clear(self):
        a = self.fx.adapter
        scene_uid = self.fx.scene["scene_uid"]
        version = a.get_state_version("b1")
        a.save_author_note("b1", "scene", scene_uid,
                           {"text": "Always past-tense.", "depth": 2,
                            "role": "user"}, version)
        self.assertEqual(a.get_state_version("b1"), version + 1)
        note = a.resolve_author_note("b1", "scene", scene_uid)
        self.assertEqual(note, {"text": "Always past-tense.", "depth": 2,
                                "role": "user"})
        version = a.get_state_version("b1")
        a.save_author_note("b1", "scene", scene_uid, None, version)
        self.assertIsNone(a.resolve_author_note("b1", "scene", scene_uid))

    def test_author_note_invalid_rejected(self):
        a = self.fx.adapter
        scene_uid = self.fx.scene["scene_uid"]
        version = a.get_state_version("b1")
        for bad in ({"text": "  "}, {"text": "x", "depth": 9},
                    {"text": "x", "role": "assistant"},
                    {"text": "x" * 4001}):
            with self.assertRaises(Exception):
                a.save_author_note("b1", "scene", scene_uid, bad, version)
        self.assertIsNone(a.resolve_author_note("b1", "scene", scene_uid))


    def test_selective_logic_matches_all_four_sillytavern_modes(self):
        a = self.fx.adapter
        entries = []
        for logic in range(4):
            entries.append({
                "uid": logic, "key": ["trigger"],
                "keysecondary": ["alpha", "beta"],
                "content": "logic-%d" % logic,
                "selective": True, "selectiveLogic": logic,
            })
        book = normalize_world_info({"entries": entries, "scanDepth": 4})
        version = a.get_state_version("b1")
        a.update_project_metadata("b1", {"world_info": book}, version)
        a.db.exec(
            "INSERT INTO scene_state (scene_uid, branch_uid, region, location, when_day, "
            "goal, present, payload, updated_at, lifecycle_state) "
            "VALUES ('sc-selective', 'b1', 'North', 'trigger alpha Gate night', 'Day 1', 'watch', 'Alice', ?, 1, 'active')",
            (json.dumps({"note": "trigger alpha"}),))
        ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        texts = [b.get("now_value", "") for b in ctx["blocks"]
                 if b.get("rec_type") == "world_info"]
        # AND_ANY and NOT_ALL both pass when one secondary key matches;
        # NOT_ANY and AND_ALL fail.
        self.assertEqual(set(texts), {"logic-0", "logic-1"})

        a.db.exec(
            "UPDATE scene_state SET location='trigger alpha beta', payload=? WHERE branch_uid='b1'",
            (json.dumps({"note": "trigger alpha beta"}),))
        ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        texts = [b.get("now_value", "") for b in ctx["blocks"]
                 if b.get("rec_type") == "world_info"]
        # With all secondary keys matching, AND_ANY and NOT_ANY pass,
        # NOT_ALL fails, and AND_ALL passes.
        self.assertEqual(set(texts), {"logic-0", "logic-3"})

    def test_probability_sticky_cooldown_delay_and_recursion_are_preserved_but_not_executed(self):
        a = self.fx.adapter
        raw = {"name": "Unsupported semantics", "entries": [{
            "uid": 91, "key": ["trigger"], "content": "still injected",
            "useProbability": True, "probability": 0, "sticky": 4,
            "cooldown": 3, "delay": 2, "preventRecursion": True,
        }]}
        normalized = normalize_world_info(raw)
        entry = normalized["entries"][0]
        self.assertEqual(entry["probability"], 0)
        self.assertEqual(entry["sticky"], 4)
        self.assertEqual(entry["cooldown"], 3)
        self.assertEqual(entry["delay"], 2)
        self.assertTrue(entry["preventRecursion"])
        version = a.get_state_version("b1")
        a.update_project_metadata("b1", {"world_info": normalized}, version)
        a.db.exec(
            "INSERT INTO scene_state (scene_uid, branch_uid, region, location, when_day, "
            "goal, present, payload, updated_at, lifecycle_state) "
            "VALUES ('sc-unsupported', 'b1', 'North', 'trigger alpha Gate night', 'Day 1', 'watch', 'Alice', ?, 1, 'active')",
            (json.dumps({"note": "trigger"}),))
        ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        texts = [b.get("now_value", "") for b in ctx["blocks"]
                 if b.get("rec_type") == "world_info"]
        self.assertIn("still injected", texts)


    def test_world_info_is_branch_scoped(self):
        a = self.fx.adapter
        a.ensure_branch("b2", "story-2", "chat-2")
        # Project metadata is owned by a Writing Project; create the second
        # branch's project before exercising branch-scoped World Info storage.
        a.create_writing_object("b2", "project", "Project 2")
        for branch, content in (("b1", "branch-one"), ("b2", "branch-two")):
            version = a.get_state_version(branch)
            a.update_project_metadata(branch, {"world_info": normalize_world_info({
                "entries": [{"uid": 1, "constant": True, "content": content}]
            })}, version)
        one = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        two = a.build_context("b2", "Alice", ["Alice"], budget=5000)
        text_one = [x["now_value"] for x in one["blocks"] if x.get("rec_type") == "world_info"]
        text_two = [x["now_value"] for x in two["blocks"] if x.get("rec_type") == "world_info"]
        self.assertEqual(text_one, ["branch-one"])
        self.assertEqual(text_two, ["branch-two"])

    def test_world_info_final_output_preserves_authored_order(self):
        a = self.fx.adapter
        book = normalize_world_info({"entries": [
            {"uid": 30, "order": 30, "constant": True, "content": "third"},
            {"uid": 10, "order": 10, "constant": True, "content": "first"},
            {"uid": 20, "order": 20, "constant": True, "content": "second"},
        ]})
        a.update_project_metadata("b1", {"world_info": book}, a.get_state_version("b1"))
        ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        texts = [x["now_value"] for x in ctx["blocks"] if x.get("rec_type") == "world_info"]
        self.assertEqual(texts, ["first", "second", "third"])

    def test_world_info_scan_depth_zero_and_entry_override(self):
        a = self.fx.adapter
        book = normalize_world_info({"scanDepth": 0, "entries": [
            {"uid": 1, "key": ["trigger"], "content": "global-zero"},
            {"uid": 2, "key": ["trigger"], "scanDepth": 1, "content": "entry-one"},
        ]})
        a.update_project_metadata("b1", {"world_info": book}, a.get_state_version("b1"))
        a.db.exec(
            "INSERT INTO scene_state (scene_uid, branch_uid, region, location, when_day, "
            "goal, present, payload, updated_at, lifecycle_state) "
            "VALUES ('sc-depth', 'b1', 'North', 'trigger alpha Gate night', 'Day 1', 'watch', 'Alice', ?, 1, 'active')",
            (json.dumps({"note": "trigger"}),))
        ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        texts = [x["now_value"] for x in ctx["blocks"] if x.get("rec_type") == "world_info"]
        self.assertEqual(texts, ["entry-one"])

    def test_world_info_resolver_failure_fails_closed(self):
        a = self.fx.adapter
        a.update_project_metadata("b1", {"world_info": normalize_world_info({
            "entries": [{"uid": 1, "constant": True, "content": "must-not-appear"}]
        })}, a.get_state_version("b1"))
        def broken_resolver(_branch_uid):
            raise RuntimeError("resolver unavailable")
        a.resolve_world_info = broken_resolver
        ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        self.assertFalse([x for x in ctx["blocks"] if x.get("rec_type") == "world_info"])

    def test_world_info_token_budget_is_enforced_independently(self):
        a = self.fx.adapter
        book = normalize_world_info({"tokenBudget": 1, "entries": [
            {"uid": 1, "order": 1, "constant": True, "content": "a fairly long lore entry"},
            {"uid": 2, "order": 2, "constant": True, "content": "another long lore entry"},
        ]})
        a.update_project_metadata("b1", {"world_info": book}, a.get_state_version("b1"))
        ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        texts = [x["now_value"] for x in ctx["blocks"] if x.get("rec_type") == "world_info"]
        self.assertEqual(texts, [])
        self.assertEqual(sum(1 for _, reason in ctx["dropped"] if reason == "world_info_budget_dropped"), 2)


    def test_world_info_scan_depth_invalid_values_are_bounded_and_fail_safe(self):
        a = self.fx.adapter
        book = normalize_world_info({"scanDepth": 1, "entries": [
            {"uid": 1, "key": ["trigger"], "scanDepth": True, "content": "bool-falls-back"},
            {"uid": 2, "key": ["trigger"], "scanDepth": -1, "content": "negative-is-zero"},
            {"uid": 3, "key": ["trigger"], "scanDepth": 101, "content": "oversized-is-capped"},
            {"uid": 4, "key": ["trigger"], "scanDepth": "2", "content": "string-falls-back"},
            {"uid": 5, "key": ["trigger"], "scanDepth": 0, "content": "explicit-zero"},
        ]})
        a.update_project_metadata("b1", {"world_info": book}, a.get_state_version("b1"))
        a.db.exec(
            "INSERT INTO scene_state (scene_uid, branch_uid, region, location, when_day, "
            "goal, present, payload, updated_at, lifecycle_state) "
            "VALUES ('sc-depth-bounds', 'b1', 'North', 'trigger alpha Gate night', 'Day 1', 'watch', 'Alice', ?, 1, 'active')",
            (json.dumps({"note": "trigger"}),))
        ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        texts = [x["now_value"] for x in ctx["blocks"] if x.get("rec_type") == "world_info"]
        self.assertEqual(set(texts), {"bool-falls-back", "oversized-is-capped", "string-falls-back"})


    def _insert_ledger_fact(self, record_uid, rec_type, text, known_by):
        self.fx.adapter.db.exec(
            "INSERT INTO ledger (record_uid, branch_uid, idempotency_key, rec_type, "
            "field_path, scope, was_value, now_value, cause, certainty, known_by, "
            "content_hash) VALUES (?, 'b1', ?, ?, ?, 'immutable', NULL, ?, ?, "
            "'certain', ?, ?)",
            (record_uid, "test|" + record_uid, rec_type, rec_type + ".test",
             text, "ACL regression fixture", json.dumps(known_by),
             "hash-" + record_uid))

    def test_world_info_cannot_activate_from_hidden_l4_knowledge(self):
        a = self.fx.adapter
        self._insert_ledger_fact(
            "secret-bob-only", "secret",
            "The hidden passphrase is Moonwell and only Bob knows it.", ["Bob"])
        # The only narrative mention is an off-screen Bob event. It must be
        # filtered before the shared World Info selector receives scan text.
        a.ingest_events("b1", [{
            "seq": 1, "when": "Day 1, 10:00", "actors": "Bob",
            "action": "hides Moonwell", "outcome": "passphrase concealed",
            "consequence": "Alice remains unaware", "priority": "P1",
            "offscreen": True, "channel": "private",
        }], "bob-secret-source")
        book = normalize_world_info({"scanDepth": 4, "entries": [{
            "uid": 71, "key": ["Moonwell"],
            "content": "World Info leaked Bob's secret.", "constant": False,
        }]})
        a.update_project_metadata("b1", {"world_info": book}, a.get_state_version("b1"))

        ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        rendered = "\\n".join(str(block.get("now_value", "")) for block in ctx["blocks"])
        self.assertNotIn("Moonwell", rendered)
        self.assertNotIn("World Info leaked Bob's secret.", rendered)
        self.assertFalse([block for block in ctx["blocks"]
                          if block.get("rec_type") == "event"
                          and "Moonwell" in str(block.get("now_value", ""))])
        self.assertIn(("secret-bob-only", "pov_filtered"), ctx["dropped"])

    def test_world_info_missing_and_invalid_resolver_fail_closed(self):
        a = self.fx.adapter
        a.update_project_metadata("b1", {"world_info": normalize_world_info({
            "entries": [{"uid": 72, "constant": True, "content": "must-not-appear"}]
        })}, a.get_state_version("b1"))

        a.resolve_world_info = None
        missing = a.build_context("b1", "Alice", ["Alice"], budget=5000)
        self.assertFalse([x for x in missing["blocks"] if x.get("rec_type") == "world_info"])

        for invalid in ([], {"entries": None},
                        {"entries": [None, "not-an-entry", 17]}):
            a.resolve_world_info = lambda _branch_uid, value=invalid: value
            ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
            self.assertFalse([x for x in ctx["blocks"] if x.get("rec_type") == "world_info"])

    def test_global_budget_never_drop_and_acl_are_independent(self):
        a = self.fx.adapter
        self._insert_ledger_fact(
            "secret-alice", "secret", "Alice knows the sealed archive location.", ["Alice"])
        self._insert_ledger_fact(
            "secret-bob", "secret", "Bob alone knows the hidden tunnel.", ["Bob"])
        self._insert_ledger_fact(
            "promise-alice", "promise", "Alice promised to return the key.", ["Alice"])
        book = normalize_world_info({"tokenBudget": 5000, "entries": [{
            "uid": 73, "constant": True, "content": "Low-priority World Info reference."
        }]})
        a.update_project_metadata("b1", {"world_info": book}, a.get_state_version("b1"))

        ctx = a.build_context("b1", "Alice", ["Alice"], budget=1)
        blocks = [x for x in ctx["blocks"]]
        rendered = "\\n".join(str(block.get("now_value", "")) for block in blocks)
        self.assertIn("Alice knows the sealed archive location.", rendered)
        self.assertIn("Alice promised to return the key.", rendered)
        self.assertNotIn("Bob alone knows the hidden tunnel.", rendered)
        self.assertNotIn("Low-priority World Info reference.", rendered)
        self.assertIn(("secret-bob", "pov_filtered"), ctx["dropped"])
        self.assertTrue(any(reason == "budget_dropped" and "world_info" in str(uid)
                            for uid, reason in ctx["dropped"]))



class SharedWorldInfoActivationTests(unittest.TestCase):
    def test_dry_run_and_selector_share_exact_activation_decisions(self):
        from novelforge_adapter.world_info import (
            dry_run_world_info, select_world_info_entries,
        )
        book = {
            "scanDepth": 2,
            "entries": [
                {"uid": 8, "order": 20, "key": ["moon"], "content": "Moon lore."},
                {"uid": 9, "order": 10, "constant": True, "content": "Always lore."},
                {"uid": 10, "order": 30, "key": ["sun"], "content": "Sun lore.",
                 "disable": True},
                {"uid": 11, "order": 40, "key": ["absent"], "content": "No lore."},
            ],
        }
        scan = ["old moon", "current sun"]
        dry = dry_run_world_info(book, scan)
        selected = select_world_info_entries(book, scan)
        self.assertEqual([x["uid"] for x in selected], [9, 8])
        self.assertEqual([x["uid"] for x in selected],
                         [x["uid"] for x in dry if x["activated"]])
        self.assertEqual([x["reason"] for x in dry],
                         ["constant", "keyword_match", "disabled", "no_match"])
        self.assertEqual(dry[2]["content"], "")
        self.assertEqual(dry[3]["content"], "")

    def test_context_builder_uses_shared_selector_for_constant_entries(self):
        from novelforge_adapter.world_info import dry_run_world_info
        fx = _Fixture()
        try:
            a = fx.adapter
            book = normalize_world_info({"entries": [
                {"uid": 21, "order": 2, "constant": True,
                 "content": "Shared selector constant entry."},
                {"uid": 22, "order": 1, "key": ["not-in-context"],
                 "content": "Must not activate."},
            ]})
            a.update_project_metadata("b1", {"world_info": book},
                                      a.get_state_version("b1"))
            dry = dry_run_world_info(book, [])
            ctx = a.build_context("b1", "Alice", ["Alice"], budget=5000)
            actual = [x for x in ctx["blocks"] if x.get("rec_type") == "world_info"]
            self.assertEqual(
                [x["field_path"] for x in actual],
                ["world_info:21"])
            self.assertEqual(
                [x["now_value"] for x in actual],
                [x["content"] for x in dry if x["activated"]])
        finally:
            fx.close()

    def test_dry_run_is_pure_and_handles_invalid_book(self):
        from copy import deepcopy
        from novelforge_adapter.world_info import dry_run_world_info
        book = {"scanDepth": 1, "entries": [
            {"uid": 1, "key": ["x"], "content": "X"},
            "malformed",
        ]}
        before = deepcopy(book)
        result = dry_run_world_info(book, ["x"])
        self.assertEqual(book, before)
        self.assertEqual([x["uid"] for x in result], [1])
        self.assertEqual(dry_run_world_info({"entries": None}, ["x"]), [])


class _Client:
    provider_name = "mock-provider"

    def __init__(self):
        self.messages = None
        self.diagnostics = None

    def health(self):
        return {"model": "mock"}

    def chat(self, messages, model=None, profile=None, **kwargs):
        self.messages = messages
        return "Mock prose."


class _Runtime:
    def __init__(self):
        self.client = _Client()
        self.model = "mock-model"
        self.profile_name = "custom"

    def cancel_generation(self, request_uid):
        return False


class WorldInfoHttpTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()
        self.runtime = _Runtime()
        from novelforge_runtime.web import create_server
        self.server = create_server(self.fx.adapter, self.runtime, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.fx.close()

    def _post(self, payload, path="/api/world-info", expect_error=False):
        req = Request(self.base + path,
                      data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            if expect_error:
                return exc.code, json.loads(
                    exc.read().decode("utf-8", errors="replace") or "{}")
            raise

    def _get(self, path):
        with urlopen(self.base + path, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_preview_is_read_only(self):
        before = self.fx.adapter.get_state_version("b1")
        status, data = self._post({
            "branch_uid": "b1", "action": "preview", "lorebook": LOREBOOK,
            "source_name": "book.json"})
        self.assertEqual(status, 200)
        self.assertEqual(data["preview"]["entry_count"], 3)
        self.assertEqual(self.fx.adapter.get_state_version("b1"), before)
        self.assertIsNone(self.fx.adapter.resolve_world_info("b1"))

    def test_confirm_stores_and_export_roundtrips(self):
        before = self.fx.adapter.get_state_version("b1")
        status, data = self._post({
            "branch_uid": "b1", "action": "confirm", "lorebook": LOREBOOK,
            "source_name": "book.json",
            "expected_version": before, "reason": "author import"})
        self.assertEqual(status, 200)
        self.assertEqual(data["state_version"], before + 1)
        self.assertEqual(len(data["world_info"]["entries"]), 3)
        status, data = self._get("/api/world-info?branch_uid=b1")
        self.assertEqual(status, 200)
        self.assertEqual(data["world_info"]["name"], "Test Book")
        status, data = self._post({"branch_uid": "b1", "action": "export"})
        self.assertEqual(status, 200)
        self.assertEqual(data["entries"]["0"]["customField"], 42)
        self.assertEqual(data["entries"]["0"]["content"],
                         "Alice guards the gate.")

    def test_confirm_requires_version_and_reason(self):
        bad = [
            {"branch_uid": "b1", "action": "confirm", "lorebook": LOREBOOK,
             "reason": "x"},
            {"branch_uid": "b1", "action": "confirm", "lorebook": LOREBOOK,
             "expected_version": 0},
            {"branch_uid": "b1", "action": "confirm", "lorebook": LOREBOOK,
             "expected_version": True, "reason": "x"},
            {"branch_uid": "b1", "action": "delete", "lorebook": LOREBOOK},
            {"branch_uid": "b1", "action": "preview"},
            {"action": "preview", "lorebook": LOREBOOK},
        ]
        for payload in bad:
            status, _ = self._post(payload, expect_error=True)
            self.assertEqual(status, 400, payload)

    def test_export_without_stored_is_404(self):
        status, _ = self._post({"branch_uid": "b1", "action": "export"},
                               expect_error=True)
        self.assertEqual(status, 404)

    def test_author_note_http_save_and_clear(self):
        scene_uid = self.fx.scene["scene_uid"]
        version = self.fx.adapter.get_state_version("b1")
        status, data = self._post({
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": scene_uid, "expected_version": version,
            "action": "author_note",
            "author_note": {"text": "Never break POV.", "depth": 0,
                            "role": "system"}}, path="/api/writing/save")
        self.assertEqual(status, 200)
        note = self.fx.adapter.resolve_author_note("b1", "scene", scene_uid)
        self.assertEqual(note["text"], "Never break POV.")
        version = self.fx.adapter.get_state_version("b1")
        status, data = self._post({
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": scene_uid, "expected_version": version,
            "action": "author_note", "author_note": None},
            path="/api/writing/save")
        self.assertEqual(status, 200)
        self.assertIsNone(
            self.fx.adapter.resolve_author_note("b1", "scene", scene_uid))

    def test_worldinfo_module_is_served(self):
        with urlopen(self.base + "/modules/worldinfo.js", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            body = resp.read().decode("utf-8")
        self.assertIn("createWorldInfoFeature", body)



class RuntimeAuthorNoteTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()

    def tearDown(self):
        self.fx.close()

    def test_author_note_shared_composer_preserves_roles_and_rp_exclusion(self):
        from novelforge_runtime.runtime import (
            apply_author_note, resolve_author_note_for_generation)
        messages = [{"role": "system", "content": "CORE"},
                    {"role": "user", "content": "PROMPT"}]
        apply_author_note(messages, {"text": "Keep POV.", "role": "system"})
        self.assertEqual(messages[0]["content"], "CORE\n\n[Author's Note]\nKeep POV.")
        self.assertEqual(len(messages), 2)
        user_messages = [{"role": "system", "content": "CORE"},
                         {"role": "user", "content": "PROMPT"}]
        apply_author_note(user_messages, {"text": "Use past tense.", "role": "user"})
        self.assertEqual(user_messages[-1],
                         {"role": "user", "content": "Use past tense."})
        self.assertIsNone(resolve_author_note_for_generation(
            self.fx.adapter, "b1", "scene", self.fx.scene["scene_uid"], "RP"))

    def test_author_note_injected_as_last_message(self):
        a = self.fx.adapter
        scene_uid = self.fx.scene["scene_uid"]
        version = a.get_state_version("b1")
        a.save_author_note("b1", "scene", scene_uid,
                           {"text": "Always past-tense.", "depth": 1,
                            "role": "user"}, version)
        from novelforge_runtime.runtime import NovelForgeRuntime
        client = _Client()
        core = {
            "prompts": [
                {"identifier": "base", "enabled": True, "content": "BASE"},
                {"identifier": "mode_novel_pure", "enabled": True, "content": "NOVEL"},
            ],
            "prompt_order": [
                {"identifier": "base", "enabled": True},
                {"identifier": "mode_novel_pure", "enabled": True},
            ],
        }
        runtime = NovelForgeRuntime(a, client, core, "mock-model",
                                    auto_repair_retries=0)
        try:
            runtime.generate("b1", "Write the next beat.", mode="Novel",
                             target_type="scene", target_uid=scene_uid,
                             auto_repair_retries=0)
        except Exception:
            pass
        self.assertIsNotNone(client.messages)
        last = client.messages[-1]
        self.assertEqual(last["role"], "user")
        self.assertEqual(last["content"], "Always past-tense.")




class NativeWorldInfoBatchContractTests(unittest.TestCase):
    def setUp(self):
        import hashlib
        from novelforge_adapter.world_info import world_info_source_digest
        self.hashlib = hashlib
        self.digest = world_info_source_digest
        class ACL:
            def can_inject(self, record, pov, participants):
                return (not record["known_by"] or pov in record["known_by"]), None
            def can_narrate(self, record, pov):
                return not record["known_by"] or pov in record["known_by"]
        self.acl = ACL()
        self.mapping = [{"branch_uid": "b1", "character_avatar": "alice.png", "pov_uid": "alice"}]

    def entry(self, uid, content, known):
        entry = {"uid": uid, "content": content, "host_revision": 1}
        entry["source_policy"] = {"source_uid": uid, "source_hash": self.digest(entry),
            "policy_revision": 1, "host_revision": "1", "visibility": "character",
            "epistemic_role": "world_fact", "known_by": known}
        return entry

    def snapshot(self, name, entries):
        return {"name": name, "host_revision": self.hashlib.sha256(name.encode()).hexdigest(),
                "entry_count": len(entries),
                "entries": [{"uid": e["uid"], "source_hash": self.digest(e)} for e in entries]}

    def call(self, books, snapshots, **kw):
        from novelforge_adapter.world_info import authorize_native_world_info_batch
        return authorize_native_world_info_batch(generation_id=kw.get("generation_id", "g1"),
            branch_uid="b1", character_avatar=kw.get("avatar", "alice.png"),
            mappings=kw.get("mappings", self.mapping), books=books, host_snapshots=snapshots,
            acl=self.acl)

    def test_prefilter_suppresses_denied_sentinel_before_scan(self):
        from novelforge_adapter.world_info import select_world_info_entries
        entries = [self.entry(1, "allowed", ["alice"]), self.entry("1", "DENIED_SENTINEL", ["bob"])]
        for entry in entries:
            entry["constant"] = True
            entry["source_policy"]["source_hash"] = self.digest(entry)
        result = self.call([{"name": "book", "entries": entries}], [self.snapshot("book", entries)])
        self.assertTrue(result["allowed"])
        self.assertEqual(result["pov_uid"], "alice")
        self.assertNotIn("DENIED_SENTINEL", repr(result))
        selected = select_world_info_entries(result["books"][0], ["DENIED_SENTINEL"])
        self.assertEqual([e["uid"] for e in selected], [1])

    def test_missing_or_ambiguous_mapping_denies_whole_batch(self):
        e = self.entry(1, "DENIED_SENTINEL", ["alice"])
        book, snap = [{"name": "book", "entries": [e]}], [self.snapshot("book", [e])]
        for mapping in ([], self.mapping * 2, [{"branch_uid": "b1", "character_avatar": "Alice", "pov_uid": "alice"}]):
            result = self.call(book, snap, mappings=mapping)
            self.assertFalse(result["allowed"])
            self.assertEqual(result["books"], [])
            self.assertNotIn("DENIED_SENTINEL", repr(result))

    def test_changed_content_missing_entry_and_duplicate_uid_deny_atomically(self):
        e = self.entry(1, "DENIED_SENTINEL", ["alice"])
        snap = self.snapshot("book", [e])
        changed = dict(e, content="changed")
        for entries in ([changed], [], [e, e]):
            result = self.call([{"name": "book", "entries": entries}], [snap])
            self.assertFalse(result["allowed"])
            self.assertEqual(result["books"], [])

    def test_one_bad_book_denies_otherwise_valid_book(self):
        e = self.entry(1, "DENIED_SENTINEL", ["alice"])
        good = {"name": "good", "entries": [e]}
        bad = {"name": "bad", "entries": [dict(e, content="tampered")]}
        result = self.call([good, bad], [self.snapshot("good", [e]), self.snapshot("bad", [e])])
        self.assertFalse(result["allowed"])
        self.assertEqual(result["books"], [])
        self.assertNotIn("DENIED_SENTINEL", repr(result))

    def test_generation_identity_required_and_not_global(self):
        e = self.entry(1, "allowed", ["alice"])
        book, snap = [{"name": "book", "entries": [e]}], [self.snapshot("book", [e])]
        self.assertFalse(self.call(book, snap, generation_id="")["allowed"])
        a = self.call(book, snap, generation_id="g1")
        b = self.call(book, snap, generation_id="g2", avatar="bob.png")
        self.assertTrue(a["allowed"])
        self.assertFalse(b["allowed"])
        self.assertEqual(a["generation_id"], "g1")
        self.assertEqual(b["generation_id"], "g2")


    def test_extra_snapshot_and_duplicate_book_fail_closed(self):
        e = self.entry(1, "DENIED_SENTINEL", ["alice"])
        book = {"name": "book", "entries": [e]}
        snap = self.snapshot("book", [e])
        for books, snapshots in (([book], [snap, self.snapshot("extra", [])]),
                                 ([book, book], [snap]), ([], [snap])):
            result = self.call(books, snapshots)
            self.assertFalse(result["allowed"])
            self.assertEqual(result["books"], [])
            self.assertNotIn("DENIED_SENTINEL", repr(result))

    def test_policy_uid_type_and_unsafe_integer_rejected(self):
        from novelforge_adapter.world_info import authorize_world_info_entry
        e = self.entry(1, "DENIED_SENTINEL", ["alice"])
        e["source_policy"]["source_uid"] = True
        self.assertFalse(authorize_world_info_entry(e, self.acl, "alice"))
        self.assertIsNone(self.digest({"uid": 9007199254740992, "content": "x"}))
        unsafe = self.entry(9007199254740992, "DENIED_SENTINEL", ["alice"])
        result = self.call([{"name": "book", "entries": [unsafe]}],
                           [self.snapshot("book", [unsafe])])
        self.assertFalse(result["allowed"])
        self.assertEqual(result["books"], [])

    def test_acl_exception_never_returns_content_or_error(self):
        class BrokenACL:
            def can_inject(self, *args):
                raise RuntimeError("DENIED_SENTINEL")
        self.acl = BrokenACL()
        e = self.entry(1, "DENIED_SENTINEL", ["alice"])
        result = self.call([{"name": "book", "entries": [e]}],
                           [self.snapshot("book", [e])])
        self.assertTrue(result["allowed"])
        self.assertEqual(result["books"][0]["entries"], [])
        self.assertNotIn("DENIED_SENTINEL", repr(result))


class WorldInfoPovMappingStorageTests(unittest.TestCase):
    def setUp(self):
        self.fx = _Fixture()
        self.a = self.fx.adapter
        self.policy_directory = tempfile.TemporaryDirectory()
        self.policy_registry_path = str(Path(self.policy_directory.name) / "world-info-policy-registry.json")
        self._policy_env = patch.dict(os.environ, {
            "NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH": self.policy_registry_path,
        })
        self._policy_env.start()

    def tearDown(self):
        self.fx.close()
        self._policy_env.stop()
        self.policy_directory.cleanup()

    def write(self, branch, avatar, pov, version, revision):
        return self.a.set_world_info_pov_mapping(
            branch, avatar, pov, expected_version=version, expected_revision=revision,
            reason="explicit host binding", actor="test-host")

    def test_mapping_cas_revocation_and_rebinding(self):
        v = self.a.get_state_version("b1")
        self.assertIsNone(self.a.resolve_world_info_pov_mapping("b1", "alice.png"))
        first = self.write("b1", "alice.png", "alice", v, 0)
        self.assertEqual(first["revision"], 1)
        self.assertEqual(self.a.resolve_world_info_pov_mapping("b1", "alice.png")["pov_uid"], "alice")
        with self.assertRaises(VersionConflict):
            self.write("b1", "alice.png", "bob", first["state_version"], 0)
        self.assertEqual(self.a.get_state_version("b1"), first["state_version"])
        noop = self.write("b1", "alice.png", "alice", first["state_version"], 1)
        self.assertFalse(noop["changed"])
        revoked = self.write("b1", "alice.png", None, noop["state_version"], 1)
        self.assertEqual(revoked["revision"], 2)
        self.assertIsNone(self.a.resolve_world_info_pov_mapping("b1", "alice.png"))
        rebound = self.write("b1", "alice.png", "bob", revoked["state_version"], 2)
        self.assertEqual(rebound["revision"], 3)
        self.assertEqual(self.a.resolve_world_info_pov_mapping("b1", "alice.png")["pov_uid"], "bob")

    def test_sibling_isolation_and_audit(self):
        self.a.ensure_branch("b2", "story-1", "chat-2")
        v1, v2 = self.a.get_state_version("b1"), self.a.get_state_version("b2")
        self.write("b1", "alice.png", "alice", v1, 0)
        self.assertEqual(self.a.get_state_version("b2"), v2)
        self.assertIsNone(self.a.resolve_world_info_pov_mapping("b2", "alice.png"))
        self.write("b2", "alice.png", "bob", v2, 0)
        self.assertEqual(self.a.resolve_world_info_pov_mapping("b1", "alice.png")["pov_uid"], "alice")
        self.assertEqual(self.a.resolve_world_info_pov_mapping("b2", "alice.png")["pov_uid"], "bob")
        rows = self.a.db.query("SELECT metadata FROM writing_projects WHERE project_uid=?",
                               (self.fx.project["project_uid"],))
        audit = json.loads(rows[0]["metadata"])["world_info_pov_mapping_audit"]
        self.assertEqual([x["branch_uid"] for x in audit], ["b1", "b2"])
        self.assertTrue(all(x["reason"] and x["actor"] for x in audit))



class NativeWorldInfoPreparationTests(unittest.TestCase):
    def test_missing_mapping_and_loader_failure_fail_closed(self):
        from novelforge_adapter.world_info import prepare_native_world_info_batch
        args = dict(generation_id="g", branch_uid="b", character_avatar="a",
                    books=[], load_mapping=lambda *a: None,
                    load_host_snapshots=lambda *a: [], load_acl=lambda *a: object())
        result = prepare_native_world_info_batch(**args)
        self.assertEqual(result["reason"], "explicit_pov_mapping_missing")
        self.assertEqual(result["books"], [])
        def broken(*a):
            raise RuntimeError("PRIVATE-SENTINEL")
        args["load_mapping"] = broken
        result = prepare_native_world_info_batch(**args)
        self.assertEqual(result["reason"], "trusted_revalidation_failed")
        self.assertNotIn("PRIVATE-SENTINEL", repr(result))

    def test_mapping_revision_change_discards_authorized_result(self):
        from novelforge_adapter.world_info import prepare_native_world_info_batch
        mapping = {"branch_uid":"b", "character_avatar":"a", "pov_uid":"p", "revision":1}
        calls = []
        def load(*a):
            calls.append(1)
            return dict(mapping, revision=len(calls))
        class ACL:
            def can_inject(self, *a): return True, None
            def can_narrate(self, *a): return True
        result = prepare_native_world_info_batch(
            generation_id="g", branch_uid="b", character_avatar="a", books=[],
            load_mapping=load, load_host_snapshots=lambda *a: [], load_acl=lambda *a: ACL())
        self.assertEqual(result["reason"], "pov_mapping_changed")
        self.assertEqual(result["books"], [])
        self.assertEqual(len(calls), 2)

    def test_success_reads_authorities_twice(self):
        from novelforge_adapter.world_info import prepare_native_world_info_batch
        calls = []
        mapping = {"branch_uid":"b", "character_avatar":"a", "pov_uid":"p", "revision":1}
        def load(kind, value):
            def inner(*args):
                calls.append(kind)
                return value
            return inner
        result = prepare_native_world_info_batch(
            generation_id="g", branch_uid="b", character_avatar="a", books=[],
            load_mapping=load("mapping", mapping),
            load_host_snapshots=load("snapshots", []), load_acl=load("acl", object()))
        self.assertTrue(result["allowed"])
        self.assertEqual(calls, ["mapping","snapshots","acl"] * 2)


if __name__ == "__main__":
    unittest.main()

