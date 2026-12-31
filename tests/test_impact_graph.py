"""Stage 2B impact graph, blast radius and Impact Context Pack tests.

Covers:
- Legacy 3-argument compatibility of analyze_writing_impact
- Scope contracts (scene_forward, chapter, book_graph)
- Upstream/downstream record_deps traversal
- ACL/POV generic omission and Source Policy gating
- Blast-radius deterministic rule table evaluation
- Context-pack budget/source_map/included+dropped/accepted-canon-only
- Digest and state-version stale fences (409)
- Adversarial secret absence in POV mode
- Stress fixture with chunking and limit_reached
- NetworkX parity cross-check
- HTTP routes: GET /api/impact optional params and POST /api/impact/context-pack
- Impact graph itself requires no schema migration; current SCHEMA_VERSION is 0.2.11
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from novelforge_adapter import Adapter, VersionConflict
from novelforge_adapter.impact_graph import (
    BLAST_RADIUS_RULES, IMPACT_GRAPH_CONTRACT, LEGACY_IMPACT_SCOPE,
    IMPACT_SCOPES, evaluate_blast_radius, impact_graph_networkx_parity,
)

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"item.owner": "mutable"},
}


class ImpactFixtureMixin:
    """Builds a deterministic branch fixture on a fresh Adapter."""

    def _build_fixture(self, a):
        a.ensure_branch("b1", "story-main", "chat-main")
        a.create_writing_object("b1", "project", "TestNovel")
        book = a.create_writing_object("b1", "book", "Book")
        self.book_uid = book["book_uid"]
        self.ch1 = a.create_writing_object("b1", "chapter", "Chapter 1", self.book_uid)
        self.ch2 = a.create_writing_object("b1", "chapter", "Chapter 2", self.book_uid)
        self.ch1_uid = self.ch1["chapter_uid"]
        self.ch2_uid = self.ch2["chapter_uid"]
        self.s1 = a.create_writing_object("b1", "scene", "First", self.ch1_uid)
        self.s2 = a.create_writing_object("b1", "scene", "Second", self.ch1_uid)
        self.s3 = a.create_writing_object("b1", "scene", "Third", self.ch2_uid)
        self.s1_uid = self.s1["scene_uid"]
        self.s2_uid = self.s2["scene_uid"]
        self.s3_uid = self.s3["scene_uid"]

        a.db.exec(
            "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
            "VALUES ('ent_a','b1','character','alice')")
        a.db.exec(
            "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
            "VALUES ('ent_loc','b1','location','tavern')")
        a.db.exec(
            "INSERT INTO events(event_uid,branch_uid,seq,when_day,when_clock,actors,action,"
            "outcome,consequence,priority,offscreen,content_hash,lifecycle_state) "
            "VALUES ('evt-1','b1',1,1,'10:00','[\"alice\"]','meets','deal','','P1',0,'h1','active')")
        a.db.exec(
            "INSERT INTO events(event_uid,branch_uid,seq,when_day,when_clock,actors,action,"
            "outcome,consequence,priority,offscreen,content_hash,lifecycle_state) "
            "VALUES ('evt-2','b1',2,1,'12:00','[\"alice\",\"bob\"]','hidden meeting','secret deal',"
            "'','P1',1,'h2','active')")
        a.db.commit()

        a.save_continuity_metadata("b1", self.s1_uid, {
            "establishes": [{"character_uid": "char_a", "fact_id": "rec-secret"}],
            "establishes_events": [{"event_id": "evt-1"}],
        }, a.get_state_version("b1"))
        a.save_continuity_metadata("b1", self.s2_uid, {
            "requires": [{"character_uid": "char_a", "fact_id": "rec-secret"}],
        }, a.get_state_version("b1"))
        a.save_continuity_metadata("b1", self.s3_uid, {
            "requires_events": [{"event_id": "evt-1"}],
            "requires": [{"character_uid": "char_a", "fact_id": "rec-missing"}],
        }, a.get_state_version("b1"))

        self._insert_ledger(
            a, "rec-secret", "secret", json.dumps(["char_b"]),
            "character", "character_belief", "ent_a")
        self._insert_ledger(a, "rec-item", "item", None,
                            "character", "world_fact", "ent_a")
        self._insert_ledger(
            a, "rec-hidden", "item", None,
            "author_only", "author_knowledge", "ent_a")
        # Dependency-only records with an entity not seeded by the scenes.
        a.db.exec(
            "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
            "VALUES ('ent_dep','b1','character','dep-char')")
        self._insert_ledger(a, "rec-dep-parent", "item", None,
                            "character", "world_fact", "ent_dep",
                            ref_event_uid="evt-1")
        self._insert_ledger(a, "rec-dep-child", "item", None,
                            "character", "world_fact", "ent_dep")
        a.db.commit()

        # One active and one pending (proposal) Canon INIT card.
        # (init_cards has a UNIQUE(branch_uid, card_type, entity_id), so the
        # pending card uses a different card_type but the same entity identity.)
        a.db.exec(
            "INSERT INTO init_cards(card_uid,branch_uid,card_type,entity_id,content_hash,"
            "payload,lifecycle_state) VALUES ('card-active','b1','character','ent_a',"
            "'ch1',?, 'active')",
            (json.dumps({"id": "ent_a", "identity": "alice", "secret": "private-note"}),))
        a.db.exec(
            "INSERT INTO init_cards(card_uid,branch_uid,card_type,entity_id,content_hash,"
            "payload,lifecycle_state) VALUES ('card-pending','b1','location','ent_a',"
            "'ch1',?, 'pending')",
            (json.dumps({"id": "ent_a", "identity": "alice", "secret": "private-pending"}),))
        a.db.commit()

        for scene_uid, text in ((self.s1_uid, "First scene prose."),
                                (self.s2_uid, "Second scene prose."),
                                (self.s3_uid, "Third prose.")):
            v = a.get_state_version("b1")
            draft = a.create_draft("b1", "scene", scene_uid, text, v)
            v = a.get_state_version("b1")
            a.accept_draft("b1", "scene", scene_uid, draft["draft_uid"], v, reason="smoke")

        v = a.get_state_version("b1")
        a.add_record_dependency("b1", "rec-secret", "rec-item", v, "test dep")
        v = a.get_state_version("b1")
        a.add_record_dependency("b1", "rec-dep-parent", "rec-dep-child", v, "dep chain")

    @staticmethod
    def _insert_ledger(a, uid, rec_type, known_by, visibility, role, entity_uid,
                       ref_event_uid=None):
        a.db.exec(
            "INSERT INTO ledger(record_uid,branch_uid,idempotency_key,rec_type,"
            "field_path,scope,entity_uid,now_value,cause,certainty,assertion_status,"
            "lifecycle_state,known_by,visibility,epistemic_role,ref_event_uid,"
            "content_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (uid, "b1", "k|" + uid, rec_type, "item.owner", "mutable", entity_uid,
             uid + " now value", "test", "confirmed", "active", "active",
             known_by, visibility, role, ref_event_uid, "hash-" + uid))


class ImpactGraphTestBase(ImpactFixtureMixin, unittest.TestCase):
    """Per-test fresh Adapter fixture."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="impact_test_")
        self.adapter = Adapter(os.path.join(self.tmp, "test.db"), REGISTRY)
        self._build_fixture(self.adapter)

    def tearDown(self):
        self.adapter.close()
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestLegacyCompatibility(ImpactGraphTestBase):
    """Legacy three-argument call preserves all previously expected keys."""

    def test_legacy_positional_call_keeps_all_keys(self):
        a = self.adapter
        impact = a.analyze_writing_impact("b1", "scene", self.s1_uid)

        legacy_keys = {
            "scope", "affected_scene_count", "continuity", "reports",
            "report_counts", "read_only", "mutates_manuscript",
            "mutates_canon", "model_called",
        }
        self.assertTrue(legacy_keys.issubset(impact.keys()),
                        f"Missing legacy keys: {legacy_keys - set(impact.keys())}")
        self.assertEqual(impact["scope"], LEGACY_IMPACT_SCOPE)
        self.assertTrue(impact["read_only"])
        self.assertFalse(impact["mutates_manuscript"])
        self.assertFalse(impact["mutates_canon"])
        self.assertFalse(impact["model_called"])

    def test_legacy_blast_radius_keys_present(self):
        impact = self.adapter.analyze_writing_impact("b1", "scene", self.s1_uid)
        for key in ("blast_radius", "blast_radius_reasons", "blast_radius_counters",
                    "graph", "upstream_prerequisites", "downstream_affected",
                    "inventory_complete", "truncated", "limit_reached"):
            self.assertIn(key, impact)


class TestScopeContracts(ImpactGraphTestBase):
    """Explicit scope contracts: scene_forward (default), chapter, book_graph."""

    def test_scope_chapter_target_chapter(self):
        impact = self.adapter.analyze_writing_impact(
            "b1", "chapter", self.ch2_uid, scope="chapter")
        self.assertEqual(impact["scope"], "chapter")
        self.assertEqual(impact["affected_scene_count"], 1)

    def test_scope_book_graph_all_scenes(self):
        impact = self.adapter.analyze_writing_impact(
            "b1", "scene", self.s1_uid, scope="book_graph")
        self.assertEqual(impact["scope"], "book_graph")
        self.assertEqual(impact["affected_scene_count"], 3)

    def test_scope_scene_forward_label_vs_legacy(self):
        default = self.adapter.analyze_writing_impact(
            "b1", "scene", self.s1_uid, scope="scene_forward")
        legacy = self.adapter.analyze_writing_impact("b1", "scene", self.s1_uid)
        self.assertEqual(default["scope"], "scene_forward")
        self.assertEqual(default["canonical_scope"], "scene_forward")
        self.assertEqual(legacy["scope"], LEGACY_IMPACT_SCOPE)


class TestUpstreamDownstream(ImpactGraphTestBase):
    """Upstream prerequisites and downstream dependents traversal."""

    def test_downstream_record_dependency_traversal(self):
        """rec-dep-parent (seeded via ref_event) -> rec-dep-child downstream."""
        impact = self.adapter.analyze_writing_impact("b1", "scene", self.s1_uid)
        downstream_ids = [d["id"] for d in impact["downstream_affected"]]
        self.assertIn("rec-dep-child", downstream_ids)
        entry = next(d for d in impact["downstream_affected"]
                     if d["id"] == "rec-dep-child")
        self.assertEqual(entry["domain"], "ledger")
        self.assertEqual(entry["depth"], 1)

    def test_upstream_scene_prerequisite_from_declared_facts(self):
        """s2 requires rec-secret which s1 establishes -> s1 upstream of s2."""
        impact = self.adapter.analyze_writing_impact("b1", "scene", self.s2_uid)
        upstream_ids = [u["id"] for u in impact["upstream_prerequisites"]]
        self.assertIn(self.s1_uid, upstream_ids)

    def test_downstream_scene_dependent_from_declared_facts(self):
        """s1 establishes rec-secret required by s2 -> s2 downstream of s1."""
        impact = self.adapter.analyze_writing_impact("b1", "scene", self.s1_uid)
        downstream_ids = [d["id"] for d in impact["downstream_affected"]]
        self.assertIn(self.s2_uid, downstream_ids)


class TestAclPOVGenericOmission(ImpactGraphTestBase):
    """ACL/POV generic omission: no hidden IDs/counts/text in POV responses."""

    def test_pov_char_b_see_rec_secret_known_by(self):
        impact = self.adapter.analyze_writing_impact(
            "b1", "scene", self.s1_uid, pov_char="char_b",
            participants=["char_a"])
        self.assertTrue(impact["acl_filtered"])
        ledger_uids = [n["record_uid"] for n in impact["graph"]["nodes"]["ledger_records"]]
        self.assertNotIn("rec-hidden", ledger_uids)
        self.assertIn("rec-secret", ledger_uids)
        # Generic omission: the hidden record id must never be echoed.
        self.assertNotIn("rec-hidden", json.dumps(impact))

    def test_pov_char_a_hides_restricted_secret(self):
        impact = self.adapter.analyze_writing_impact(
            "b1", "scene", self.s1_uid, pov_char="char_a")
        self.assertTrue(impact["acl_filtered"])
        ledger_uids = [n["record_uid"] for n in impact["graph"]["nodes"]["ledger_records"]]
        self.assertNotIn("rec-secret", ledger_uids)
        self.assertNotIn("rec-hidden", ledger_uids)
        self.assertNotIn("rec-hidden", json.dumps(impact))

    def test_pov_scrubs_continuity_findings_referencing_hidden_records(self):
        impact = self.adapter.analyze_writing_impact(
            "b1", "scene", self.s1_uid, pov_char="char_a")
        blob = json.dumps(impact["continuity"], ensure_ascii=False, default=str)
        self.assertNotIn("rec-hidden", blob)
        self.assertNotIn("rec-secret", blob)

    def test_author_mode_reports_hidden_records(self):
        impact = self.adapter.analyze_writing_impact("b1", "scene", self.s1_uid)
        self.assertFalse(impact["acl_filtered"])
        ledger_uids = [n["record_uid"] for n in impact["graph"]["nodes"]["ledger_records"]]
        self.assertIn("rec-hidden", ledger_uids)


class TestSourcePolicyGating(ImpactGraphTestBase):
    """Source Policy gate runs before graph traversal; denied scenes omitted generically."""

    def test_non_target_scene_without_policy_is_omitted_generically(self):
        impact = self.adapter.analyze_writing_impact(
            "b1", "scene", self.s1_uid, pov_char="char_a")
        graph_scenes = [n["scene_uid"] for n in impact["graph"]["nodes"]["scenes"]]
        self.assertIn(self.s1_uid, graph_scenes)
        # s2/s3 have no source policy and are not targets -> omitted.
        self.assertNotIn(self.s2_uid, graph_scenes)
        self.assertNotIn(self.s3_uid, graph_scenes)
        self.assertTrue(impact["acl_filtered"])

    def test_scene_with_matching_policy_remains_visible(self):
        a = self.adapter
        draft = a.list_drafts("b1", "scene", self.s2_uid)[0]
        inspected = a.inspect_source_policy("b1", "scene_draft", draft["draft_uid"])
        a.set_source_policy(
            "b1", "scene_draft", draft["draft_uid"],
            visibility="character", epistemic_role="world_fact",
            known_by=[], actor="user", expected_revision=0,
            expected_source_hash=inspected["source_hash"], reason="allow scene 2")
        impact = a.analyze_writing_impact(
            "b1", "scene", self.s2_uid, pov_char="char_a")
        graph_scenes = [n["scene_uid"] for n in impact["graph"]["nodes"]["scenes"]]
        self.assertIn(self.s2_uid, graph_scenes)


class TestBlastRadiusRules(unittest.TestCase):
    """Deterministic blast-radius rule table evaluation."""

    def test_blast_radius_low_when_no_rules_fire(self):
        label, reasons = evaluate_blast_radius({})
        self.assertEqual(label, "Low")
        self.assertEqual(reasons, [])

    def test_rule_table_shape_and_version(self):
        ids = {rule["id"] for rule in BLAST_RADIUS_RULES}
        for expected in ("R_HIGH_CONFLICT", "R_HIGH_SCENES", "R_HIGH_TRUNCATED",
                         "R_HIGH_DEPTH", "R_MEDIUM_SCENES", "R_MEDIUM_NEVER_DROP"):
            self.assertIn(expected, ids)
        for rule in BLAST_RADIUS_RULES:
            self.assertIn(rule["severity"], ("High", "Medium"))
            self.assertIn("counter", rule)
            self.assertIn("threshold", rule)

    def test_blast_radius_high_when_conflict_fires(self):
        label, reasons = evaluate_blast_radius({"conflict_indicator_count": 1})
        self.assertEqual(label, "High")
        self.assertEqual(reasons[0]["id"], "R_HIGH_CONFLICT")

    def test_blast_radius_high_when_truncated_fires(self):
        label, reasons = evaluate_blast_radius({"truncated": True})
        self.assertEqual(label, "High")
        self.assertEqual(reasons[0]["id"], "R_HIGH_TRUNCATED")

    def test_blast_radius_medium_scenes_threshold_3(self):
        label, reasons = evaluate_blast_radius({"affected_scene_count": 3})
        self.assertEqual(label, "Medium")
        self.assertIn("R_MEDIUM_SCENES", [r["id"] for r in reasons])

    def test_blast_radius_high_scenes_threshold_10(self):
        label, reasons = evaluate_blast_radius({"affected_scene_count": 10})
        self.assertEqual(label, "High")
        self.assertIn("R_HIGH_SCENES", [r["id"] for r in reasons])

    def test_blast_radius_high_depth_threshold_6(self):
        label, reasons = evaluate_blast_radius({"max_dependency_depth": 6})
        self.assertEqual(label, "High")
        self.assertIn("R_HIGH_DEPTH", [r["id"] for r in reasons])

    def test_blast_radius_high_never_drop_threshold_3(self):
        label, reasons = evaluate_blast_radius({"never_drop_record_count": 3})
        self.assertEqual(label, "High")
        self.assertIn("R_HIGH_NEVER_DROP", [r["id"] for r in reasons])

    def test_blast_radius_high_cross_domain_threshold_5(self):
        label, reasons = evaluate_blast_radius({"cross_domain_edge_count": 5})
        self.assertEqual(label, "High")
        self.assertIn("R_HIGH_CROSS_DOMAIN", [r["id"] for r in reasons])

    def test_blast_radius_high_actor_issues_threshold_3(self):
        label, reasons = evaluate_blast_radius({"actor_issue_count": 3})
        self.assertEqual(label, "High")
        self.assertIn("R_HIGH_ACTOR_ISSUES", [r["id"] for r in reasons])

    def test_blast_radius_high_stale_resolutions_threshold_2(self):
        label, reasons = evaluate_blast_radius({"stale_actor_resolution_count": 2})
        self.assertEqual(label, "High")
        self.assertIn("R_HIGH_STALE_RESOLUTIONS", [r["id"] for r in reasons])

    def test_blast_radius_is_deterministic(self):
        counters = {"affected_scene_count": 4, "conflict_indicator_count": 1}
        first = evaluate_blast_radius(counters)
        second = evaluate_blast_radius(counters)
        self.assertEqual(first, second)


class TestBlastRadiusTruncationAndInventory(ImpactGraphTestBase):
    """Truncated flags and inventory_complete checks."""

    def test_truncated_scenes_when_limit_is_hit(self):
        impact = self.adapter.analyze_writing_impact(
            "b1", "scene", self.s1_uid, limit=1, max_depth=1)
        self.assertTrue(impact["truncated"]["any"] or impact["limit_reached"])

    def test_inventory_complete_when_no_truncation_or_acl(self):
        impact = self.adapter.analyze_writing_impact("b1", "scene", self.s1_uid)
        self.assertTrue(impact["inventory_complete"])
        self.assertFalse(impact["truncated"]["any"])

    def test_inventory_complete_false_when_acl_filtered(self):
        impact = self.adapter.analyze_writing_impact(
            "b1", "scene", self.s1_uid, pov_char="char_a")
        self.assertFalse(impact["inventory_complete"])


class TestContextPackBudgetSourceMap(ImpactGraphTestBase):
    """Impact Context Pack: budget, source_map, included+dropped reasons."""

    def test_context_pack_author_mode_basic(self):
        pack = self.adapter.build_impact_context_pack(
            "b1", "scene", self.s1_uid, budget=100000)
        for key in ("blocks", "source_map", "dropped_sources", "est_tokens",
                    "layers", "preview_digest", "state_version"):
            self.assertIn(key, pack)
        self.assertTrue(pack["accepted_canon_only"])
        self.assertTrue(pack["read_only"])
        self.assertFalse(pack["model_called"])
        layer_names = [b["_layer"] for b in pack["blocks"]]
        self.assertIn("I1_scene_fragment", layer_names)
        self.assertIn("I2_ledger_record", layer_names)

    def test_context_pack_pov_char_b_includes_secret_known_by(self):
        pack = self.adapter.build_impact_context_pack(
            "b1", "scene", self.s1_uid, pov_char="char_b", budget=100000)
        blob = json.dumps(pack, ensure_ascii=False, default=str)
        self.assertIn("rec-secret now value", blob)
        self.assertNotIn("rec-hidden now value", blob)
        self.assertTrue(pack["acl_filtered"])

    def test_context_pack_pov_char_a_excludes_secret_no_known_by(self):
        pack = self.adapter.build_impact_context_pack(
            "b1", "scene", self.s1_uid, pov_char="char_a", budget=100000)
        blob = json.dumps(pack, ensure_ascii=False, default=str)
        self.assertNotIn("rec-secret now value", blob)
        self.assertNotIn("rec-hidden now value", blob)
        self.assertTrue(pack["acl_filtered"])

    def test_context_pack_source_map_entries(self):
        pack = self.adapter.build_impact_context_pack(
            "b1", "scene", self.s1_uid, budget=100000)
        for entry in pack["source_map"]:
            for key in ("layer", "reason", "source_id", "token_cost"):
                self.assertIn(key, entry)

    def test_context_pack_author_mode_drops_author_only_and_restricted(self):
        pack = self.adapter.build_impact_context_pack(
            "b1", "scene", self.s1_uid, budget=100000)
        by_reason = {}
        for item in pack["dropped_sources"]:
            by_reason.setdefault(item["reason"], []).append(item["source_id"])
        self.assertIn("rec-hidden", by_reason.get("author_only_record", []))
        self.assertIn(
            "rec-secret",
            by_reason.get("pov_required_for_restricted_knowledge", []))

    def test_context_pack_budget_exhaustion_records_dropped(self):
        pack = self.adapter.build_impact_context_pack(
            "b1", "scene", self.s1_uid, budget=1)
        self.assertTrue(pack["truncated"]["token_budget_exhausted"])
        self.assertLessEqual(pack["est_tokens"], 1)
        self.assertTrue(any(d["reason"] == "budget_exhausted"
                            for d in pack["dropped_sources"]))


class TestContextPackAcceptedCanonOnly(ImpactGraphTestBase):
    """Accepted Canon only: pending proposals excluded."""

    def test_context_pack_pending_card_excluded(self):
        pack = self.adapter.build_impact_context_pack(
            "b1", "scene", self.s1_uid, budget=100000)
        card_uids = [s["source_id"] for s in pack["source_map"]
                     if s["layer"] == "I3_canon_card"]
        self.assertIn("card-active", card_uids)
        self.assertNotIn("card-pending", card_uids)
        blob = json.dumps(pack, ensure_ascii=False, default=str)
        self.assertNotIn("private-pending", blob)
        self.assertNotIn("card-pending", blob)


class TestContextPackDigestAndVersionFences(ImpactGraphTestBase):
    """Stale fences: expected_version and expected_preview_digest VersionConflict."""

    def test_context_pack_expected_version_stale(self):
        cur = self.adapter.get_state_version("b1")
        with self.assertRaises(VersionConflict):
            self.adapter.build_impact_context_pack(
                "b1", "scene", self.s1_uid,
                expected_version=cur + 10, budget=100000)

    def test_context_pack_expected_digest_stale(self):
        with self.assertRaises(VersionConflict):
            self.adapter.build_impact_context_pack(
                "b1", "scene", self.s1_uid,
                expected_preview_digest="0" * 64, budget=100000)

    def test_context_pack_invalid_digest_format_rejected(self):
        with self.assertRaises(Exception):
            self.adapter.build_impact_context_pack(
                "b1", "scene", self.s1_uid,
                expected_preview_digest="Z" * 64, budget=100000)

    def test_context_pack_fresh_with_valid_version_and_digest(self):
        cur = self.adapter.get_state_version("b1")
        digest = self.adapter.analyze_writing_impact(
            "b1", "scene", self.s1_uid)["preview_digest"]
        pack = self.adapter.build_impact_context_pack(
            "b1", "scene", self.s1_uid,
            expected_version=cur, expected_preview_digest=digest,
            budget=100000)
        self.assertEqual(pack["state_version"], cur)
        self.assertEqual(pack["preview_digest"], digest)


class TestAdversarialSecretAbsence(ImpactGraphTestBase):
    """Adversarial secret absence in POV mode."""

    def test_pov_char_a_no_secret_in_blocks_or_edges(self):
        pack = self.adapter.build_impact_context_pack(
            "b1", "scene", self.s1_uid, pov_char="char_a", budget=100000)
        for block in pack["blocks"]:
            if block.get("_layer") == "I2_ledger_record":
                self.assertNotIn("rec-secret", json.dumps(block, ensure_ascii=False))
        impact = self.adapter.analyze_writing_impact(
            "b1", "scene", self.s1_uid, pov_char="char_a")
        edge_blob = json.dumps(impact["graph"]["edges"], ensure_ascii=False)
        self.assertNotIn("ledger:rec-secret", edge_blob)
        self.assertNotIn("rec-hidden", edge_blob)

    def test_pov_char_b_secret_included(self):
        pack = self.adapter.build_impact_context_pack(
            "b1", "scene", self.s1_uid, pov_char="char_b", budget=100000)
        blob = json.dumps(pack, ensure_ascii=False, default=str)
        self.assertIn("rec-secret now value", blob)


class TestStressChunkingLimitReached(ImpactGraphTestBase):
    """Stress fixture: many records/scenes, small limits -> truncation flags."""

    def test_many_ledger_records_chunked_fetch(self):
        a = self.adapter
        # Insert > chunk size worth of entities and ledger records.
        for index in range(30):
            a.db.exec(
                "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) "
                "VALUES (?,?,?,?)",
                ("ent_many_%02d" % index, "b1", "item", "many-%02d" % index))
            self._insert_ledger(
                a, "rec-many-%02d" % index, "item", None,
                "character", "world_fact", "ent_dep")
        a.db.commit()
        # Directly exercise chunked entity fetch with > chunk uids.
        uids = ["ent_many_%02d" % index for index in range(30)]
        fetched = a._impact_fetch_entities("b1", uids, ())
        self.assertEqual(len(fetched), 30)

    def test_stress_limit_reached(self):
        a = self.adapter
        for index in range(6):
            chapter = a.create_writing_object(
                "b1", "chapter", "Extra Chapter %d" % index, self.book_uid)
            scene = a.create_writing_object(
                "b1", "scene", "Extra Scene %d" % index, chapter["chapter_uid"])
            a.save_continuity_metadata(
                "b1", scene["scene_uid"], {}, a.get_state_version("b1"))
        impact = a.analyze_writing_impact(
            "b1", "scene", self.s1_uid, limit=2, max_depth=1)
        self.assertTrue(impact["limit_reached"])
        self.assertTrue(impact["truncated"]["any"])


class TestNetworkXParity(ImpactGraphTestBase):
    """NetworkX parity helper cross-check."""

    def test_parity_consistent_graph_true(self):
        graph = {
            "nodes": {
                "scenes": [{"scene_uid": "sc1"}],
                "events": [{"event_uid": "e1"}],
                "ledger_records": [{"record_uid": "r1"}],
                "canon_cards": [{"card_uid": "c1"}],
                "entities": [{"entity_uid": "ent1"}],
            },
            "edges": [
                {"source": "scene:sc1", "target": "event:e1",
                 "kind": "scene_event_reference"},
                {"source": "scene:sc1", "target": "ledger:r1",
                 "kind": "scene_fact_reference"},
            ],
        }
        result = impact_graph_networkx_parity(graph)
        if result is not None:
            self.assertTrue(result)

    def test_parity_missing_networkx_returns_none(self):
        original = sys.modules.get("networkx", "MISSING")
        try:
            sys.modules["networkx"] = None
            result = impact_graph_networkx_parity({"nodes": {}, "edges": []})
            self.assertIsNone(result)
        finally:
            if original == "MISSING":
                sys.modules.pop("networkx", None)
            else:
                sys.modules["networkx"] = original


class TestSchemaVersionAndContract(ImpactGraphTestBase):
    """Schema version and contract invariants."""

    def test_schema_version_no_migration_0_2_10(self):
        from novelforge_adapter.common import SCHEMA_VERSION
        self.assertEqual(SCHEMA_VERSION, "0.2.11")

    def test_impact_graph_contract_explicit_refs_only(self):
        self.assertIn("explicit-refs-only", IMPACT_GRAPH_CONTRACT)

    def test_free_text_ledger_links_are_not_traversed(self):
        """A bogus uid inside ledger.links must never create a node/edge."""
        a = self.adapter
        a.db.exec(
            "UPDATE ledger SET links=? WHERE record_uid='rec-item'",
            (json.dumps({"related": "rec-injected", "scene": self.s3_uid}),))
        a.db.commit()
        impact = a.analyze_writing_impact("b1", "scene", self.s1_uid)
        blob = json.dumps(impact, ensure_ascii=False)
        self.assertNotIn("rec-injected", blob)


class TestHTTPImpactRoutes(ImpactGraphTestBase):
    """HTTP route tests for GET /api/impact and POST /api/impact/context-pack."""

    def setUp(self):
        super().setUp()
        from novelforge_runtime.web import create_server
        self.runtime = type(
            "_FakeRuntime", (),
            {"adapter": self.adapter,
             "client": type("_Diagnostics", (), {"record": lambda *a, **k: None})(),
             "cancel_generation": lambda self, request_uid: False})()
        self.server = create_server(self.adapter, self.runtime, port=0)
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        super().tearDown()

    def _get(self, path):
        try:
            with urlopen(self.base + path, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()
            return exc.code, body

    def _post(self, path, payload):
        req = Request(self.base + path, data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            try:
                body = json.loads(exc.read().decode("utf-8"))
            finally:
                exc.close()
            return exc.code, body

    def test_impact_legacy_3arg_no_optional_params(self):
        status, body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid=" + self.s1_uid)
        self.assertEqual(status, 200)
        self.assertTrue(body["impact"]["read_only"])
        self.assertFalse(body["impact"]["model_called"])
        self.assertEqual(body["impact"]["scope"], LEGACY_IMPACT_SCOPE)

    def test_impact_optional_scope_chapter(self):
        status, body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid="
            + self.s1_uid + "&scope=chapter")
        self.assertEqual(status, 200)
        self.assertEqual(body["impact"]["scope"], "chapter")

    def test_impact_optional_scope_book_graph(self):
        status, body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid="
            + self.s1_uid + "&scope=book_graph")
        self.assertEqual(status, 200)
        self.assertEqual(body["impact"]["scope"], "book_graph")

    def test_impact_optional_pov_char(self):
        status, body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid="
            + self.s1_uid + "&pov_char=char_b")
        self.assertEqual(status, 200)
        self.assertTrue(body["impact"]["acl_filtered"])

    def test_impact_participants_without_pov_400(self):
        status, body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid="
            + self.s1_uid + "&participants=char_a")
        self.assertEqual(status, 400)
        self.assertIn("participants requires", body["error"]["message"])

    def test_impact_scope_invalid_400(self):
        status, body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid="
            + self.s1_uid + "&scope=bogus")
        self.assertEqual(status, 400)

    def test_impact_limit_out_of_range_400(self):
        status, body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid="
            + self.s1_uid + "&limit=999")
        self.assertEqual(status, 400)

    def test_impact_max_depth_out_of_range_400(self):
        status, body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid="
            + self.s1_uid + "&max_depth=65")
        self.assertEqual(status, 400)

    def test_impact_limit_and_max_depth_valid(self):
        status, body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid="
            + self.s1_uid + "&limit=50&max_depth=8")
        self.assertEqual(status, 200)

    def test_impact_unknown_target_422(self):
        status, body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid=missing-scene")
        self.assertIn(status, (404, 422), body)

    def test_context_pack_minimal_payload(self):
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": self.s1_uid})
        self.assertEqual(status, 200, body)
        self.assertIn("pack", body)
        self.assertTrue(body["pack"]["read_only"])

    def test_context_pack_with_scope(self):
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": self.s1_uid, "scope": "chapter"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["pack"]["scope"], "chapter")

    def test_context_pack_with_pov_char(self):
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": self.s1_uid, "pov_char": "char_b"})
        self.assertEqual(status, 200, body)
        self.assertTrue(body["pack"]["acl_filtered"])

    def test_context_pack_participants_without_pov_400(self):
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": self.s1_uid, "participants": ["char_a"]})
        self.assertEqual(status, 400)
        self.assertIn("participants requires", body["error"]["message"])

    def test_context_pack_invalid_scope_400(self):
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": self.s1_uid, "scope": "bogus"})
        self.assertEqual(status, 400)

    def test_context_pack_invalid_target_type_400(self):
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "book",
            "target_uid": self.s1_uid})
        self.assertEqual(status, 400)

    def test_context_pack_missing_branch_uid_400(self):
        status, body = self._post("/api/impact/context-pack", {
            "target_type": "scene", "target_uid": self.s1_uid})
        self.assertEqual(status, 400)

    def test_context_pack_missing_target_uid_400(self):
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "scene"})
        self.assertEqual(status, 400)

    def test_context_pack_stale_version_409(self):
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": self.s1_uid, "expected_version": 9999})
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["type"], "VersionConflict")

    def test_context_pack_stale_digest_409(self):
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": self.s1_uid, "expected_preview_digest": "0" * 64})
        self.assertEqual(status, 409, body)
        self.assertEqual(body["error"]["type"], "VersionConflict")

    def test_context_pack_invalid_digest_format_400(self):
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": self.s1_uid, "expected_preview_digest": "Z" * 64})
        self.assertEqual(status, 400)

    def test_context_pack_fresh_version_and_digest_ok(self):
        _, impact_body = self._get(
            "/api/impact?branch_uid=b1&target_type=scene&target_uid="
            + self.s1_uid)
        impact = impact_body["impact"]
        status, body = self._post("/api/impact/context-pack", {
            "branch_uid": "b1", "target_type": "scene",
            "target_uid": self.s1_uid,
            "expected_version": impact["state_version"],
            "expected_preview_digest": impact["preview_digest"]})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["pack"]["state_version"],
                         impact["state_version"])

    def test_context_pack_limit_and_budget_validation_400(self):
        for key, value in (("limit", 0), ("limit", 999),
                           ("max_depth", 0), ("budget", 0)):
            status, body = self._post("/api/impact/context-pack", {
                "branch_uid": "b1", "target_type": "scene",
                "target_uid": self.s1_uid, key: value})
            self.assertEqual(status, 400, (key, value, body))


if __name__ == "__main__":
    unittest.main()
