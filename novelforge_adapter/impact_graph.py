"""Stage 2B: explicit SQL-derived impact graph, explainable blast radius and
bounded Impact Context Pack.

Design invariants
-----------------
* SQLite remains canonical.  Every edge is derived from explicit stored rows:
  scene continuity declarations, ``record_deps``, Ledger ``entity_uid`` /
  ``ref_event_uid`` references, Event actors (plus digest-bound author
  resolutions), active Canon INIT cards and explicit Scene references.  Free
  text ``ledger.links`` and prose are never interpreted.
* The canonical traversal is bounded SQL + stdlib BFS.  NetworkX is never
  required on the runtime path; an optional parity helper is isolated so a
  missing ``graph`` extra cannot affect SQLite-backed results.
* ACL/POV and Source Policy filtering happen *before* nodes/edges enter the
  graph, blast-radius counters, paths or context-pack candidates.  A POV
  response never exposes hidden record/event/source identifiers, counts or
  signatures; omissions are reported only as generic booleans.
* ``reveal_condition`` is stored/validated by the Ledger but is NOT evaluated
  here.  Restricted knowledge fails closed for the Context Pack unless the
  selected POV is explicitly present in ``known_by`` (even for omniscient
  narration) and every policy axis passes.
"""
from .common import *
from .event_actor_resolutions import event_actor_source_digest
from .source_policy import source_digest, ROLES as SOURCE_POLICY_ROLES

IMPACT_SCOPES = ("scene_forward", "chapter", "book_graph")
LEGACY_IMPACT_SCOPE = "same_book_from_target_scene_forward"
IMPACT_GRAPH_CONTRACT = (
    "explicit-refs-only; no ledger.links inference; no natural-language inference"
)
BLAST_RADIUS_RULE_VERSION = "impact-blast-radius-v1"

# Deterministic, documented rule table.  A label is derived only from exact
# counters and these constants; there are no opaque weights or scores.
BLAST_RADIUS_RULES = (
    {"id": "R_HIGH_TRUNCATED", "severity": "High", "counter": "truncated",
     "op": "is_true", "threshold": True,
     "label": "Traversal was truncated by the node or depth bound"},
    {"id": "R_HIGH_CONFLICT", "severity": "High", "counter": "conflict_indicator_count",
     "op": ">=", "threshold": 1,
     "label": "An explicit continuity conflict indicator is present"},
    {"id": "R_HIGH_SCENES", "severity": "High", "counter": "affected_scene_count",
     "op": ">=", "threshold": 10,
     "label": "Ten or more manuscript scenes are affected"},
    {"id": "R_HIGH_CHAPTERS", "severity": "High", "counter": "affected_chapter_count",
     "op": ">=", "threshold": 5,
     "label": "Five or more manuscript chapters are affected"},
    {"id": "R_HIGH_BRANCHES", "severity": "High", "counter": "affected_branch_count",
     "op": ">=", "threshold": 4,
     "label": "Four or more branches are compared as affected"},
    {"id": "R_HIGH_LEDGER", "severity": "High", "counter": "active_ledger_record_count",
     "op": ">=", "threshold": 25,
     "label": "Twenty-five or more active Ledger records are in scope"},
    {"id": "R_HIGH_CANON", "severity": "High", "counter": "active_canon_card_count",
     "op": ">=", "threshold": 15,
     "label": "Fifteen or more active Canon INIT cards are in scope"},
    {"id": "R_HIGH_DEPTH", "severity": "High", "counter": "max_dependency_depth",
     "op": ">=", "threshold": 6,
     "label": "A dependency chain of depth six or more was traversed"},
    {"id": "R_HIGH_NEVER_DROP", "severity": "High", "counter": "never_drop_record_count",
     "op": ">=", "threshold": 3,
     "label": "Three or more NEVER_DROP Ledger records (promise/thread/secret) are affected"},
    {"id": "R_HIGH_CROSS_DOMAIN", "severity": "High", "counter": "cross_domain_edge_count",
     "op": ">=", "threshold": 5,
     "label": "Five or more cross-domain edges were traversed"},
    {"id": "R_HIGH_ACTOR_ISSUES", "severity": "High", "counter": "actor_issue_count",
     "op": ">=", "threshold": 3,
     "label": "Three or more ambiguous/unresolved/invalid actor references exist"},
    {"id": "R_HIGH_STALE_RESOLUTIONS", "severity": "High",
     "counter": "stale_actor_resolution_count", "op": ">=", "threshold": 2,
     "label": "Two or more stored author actor resolutions are stale"},
    {"id": "R_MEDIUM_SCENES", "severity": "Medium", "counter": "affected_scene_count",
     "op": ">=", "threshold": 3,
     "label": "Three or more manuscript scenes are affected"},
    {"id": "R_MEDIUM_CHAPTERS", "severity": "Medium", "counter": "affected_chapter_count",
     "op": ">=", "threshold": 2,
     "label": "Two or more manuscript chapters are affected"},
    {"id": "R_MEDIUM_BRANCHES", "severity": "Medium", "counter": "affected_branch_count",
     "op": ">=", "threshold": 2,
     "label": "A cross-branch comparison adds another affected branch"},
    {"id": "R_MEDIUM_LEDGER", "severity": "Medium", "counter": "active_ledger_record_count",
     "op": ">=", "threshold": 5,
     "label": "Five or more active Ledger records are in scope"},
    {"id": "R_MEDIUM_CANON", "severity": "Medium", "counter": "active_canon_card_count",
     "op": ">=", "threshold": 5,
     "label": "Five or more active Canon INIT cards are in scope"},
    {"id": "R_MEDIUM_DEPTH", "severity": "Medium", "counter": "max_dependency_depth",
     "op": ">=", "threshold": 3,
     "label": "A dependency chain of depth three or more was traversed"},
    {"id": "R_MEDIUM_CROSS_DOMAIN", "severity": "Medium", "counter": "cross_domain_edge_count",
     "op": ">=", "threshold": 1,
     "label": "At least one explicit cross-domain edge is in scope"},
    {"id": "R_MEDIUM_ACTOR_ISSUES", "severity": "Medium", "counter": "actor_issue_count",
     "op": ">=", "threshold": 1,
     "label": "An ambiguous/unresolved/invalid actor reference exists"},
    {"id": "R_MEDIUM_STALE_RESOLUTIONS", "severity": "Medium",
     "counter": "stale_actor_resolution_count", "op": ">=", "threshold": 1,
     "label": "A stored author actor resolution is stale"},
    {"id": "R_MEDIUM_NEVER_DROP", "severity": "Medium", "counter": "never_drop_record_count",
     "op": ">=", "threshold": 1,
     "label": "A NEVER_DROP Ledger record (promise/thread/secret) is affected"},
)

IMPACT_CONTEXT_LAYERS = (
    "I1_scene_fragment", "I2_ledger_record", "I3_canon_card", "I4_event",
)
_CONFLICT_CONTINUITY_CODES = frozenset({
    "declared_knowledge_prerequisite_unmet",
    "declared_presence_prerequisite_unmet",
    "declared_event_prerequisite_unmet",
    "declared_departure_without_presence",
})


def evaluate_blast_radius(counters):
    """Return ``(label, reasons)`` from the documented deterministic table."""
    fired = []
    for rule in BLAST_RADIUS_RULES:
        value = counters.get(rule["counter"])
        if rule["op"] == "is_true":
            triggered = bool(value)
            detail = "%s is true" % rule["counter"]
            if triggered:
                detail = "%s is %s" % (rule["counter"], bool(value))
        else:
            triggered = (isinstance(value, (int, float)) and not isinstance(value, bool)
                         and value >= rule["threshold"])
            detail = "%s=%s >= %s" % (rule["counter"], value, rule["threshold"])
        if triggered:
            fired.append({
                "id": rule["id"], "severity": rule["severity"],
                "label": rule["label"], "detail": detail,
                "counter": rule["counter"], "value": value,
                "op": rule["op"], "threshold": rule["threshold"],
                "rule_version": BLAST_RADIUS_RULE_VERSION,
            })
    if any(item["severity"] == "High" for item in fired):
        label = "High"
    elif any(item["severity"] == "Medium" for item in fired):
        label = "Medium"
    else:
        label = "Low"
    return label, fired


def impact_graph_networkx_parity(graph):
    """Optional NetworkX cross-check of a stored graph projection.

    Never on the runtime path: the canonical traversal is stdlib BFS over
    bounded SQL selections. Returns ``None`` when the optional ``graph`` extra
    is not installed, otherwise a boolean proving that the stored node/edge
    sets equal a NetworkX ``DiGraph`` built from the same data.
    """
    try:
        import networkx as nx  # noqa: PLC0415 - optional dependency
    except ImportError:
        return None
    node_ids = set()
    nodes = graph.get("nodes") or {}
    for item in nodes.get("scenes") or []:
        node_ids.add("scene:" + item["scene_uid"])
    for item in nodes.get("events") or []:
        node_ids.add("event:" + item["event_uid"])
    for item in nodes.get("ledger_records") or []:
        node_ids.add("ledger:" + item["record_uid"])
    for item in nodes.get("canon_cards") or []:
        node_ids.add("card:" + item["card_uid"])
    for item in nodes.get("entities") or []:
        node_ids.add("entity:" + item["entity_uid"])
    stored_pairs = {(edge["source"], edge["target"]) for edge in graph.get("edges") or []}
    g = nx.DiGraph()
    g.add_nodes_from(node_ids)
    g.add_edges_from(stored_pairs)
    nx_pairs = {(u, v) for u, v in g.edges()}
    return set(g.nodes()) == node_ids and nx_pairs == stored_pairs


class ImpactGraphMixin:
    # ---------- public API ----------
    def analyze_writing_impact(self, branch_uid, target_type, target_uid, *,
                               scope=None, pov_char=None, participants=None,
                               compare_branch_uid=None, limit=200, max_depth=8):
        """Read-only impact preview over an explicit, ACL-filtered graph.

        The positional three-argument legacy call keeps its previous semantics
        (``same_book_from_target_scene_forward``) and returns every legacy key.
        """
        with self.db.read_snapshot():
            return self._analyze_writing_impact_impl(
                branch_uid, target_type, target_uid, scope=scope,
                pov_char=pov_char, participants=participants,
                compare_branch_uid=compare_branch_uid, limit=limit,
                max_depth=max_depth, include_compare=True)

    def build_impact_context_pack(self, branch_uid, target_type, target_uid, *,
                                  scope=None, pov_char=None, participants=None,
                                  compare_branch_uid=None, limit=200, max_depth=8,
                                  budget=2000, tokenizer=None,
                                  expected_version=None,
                                  expected_preview_digest=None):
        """Build a bounded, policy-filtered, read-only review/generation pack.

        ``preview_digest`` binds the pack to the exact impact preview snapshot.
        Supplying a stale ``expected_version`` or ``expected_preview_digest``
        raises :class:`VersionConflict` before returning any pack content.
        """
        if (isinstance(budget, bool) or not isinstance(budget, int)
                or not 1 <= budget <= 1_000_000):
            raise StorageError("budget must be an integer between 1 and 1000000")
        if expected_version is not None and (
                isinstance(expected_version, bool) or not isinstance(expected_version, int)
                or expected_version < 0):
            raise StorageError("expected_version must be a non-negative integer")
        if expected_preview_digest is not None:
            if (not isinstance(expected_preview_digest, str)
                    or len(expected_preview_digest) != 64
                    or any(ch not in "0123456789abcdef" for ch in expected_preview_digest)):
                raise StorageError("expected_preview_digest must be a lowercase SHA-256 digest")
        with self.db.read_snapshot():
            impact, internal = self._analyze_writing_impact_impl(
                branch_uid, target_type, target_uid, scope=scope,
                pov_char=pov_char, participants=participants,
                compare_branch_uid=compare_branch_uid, limit=limit,
                max_depth=max_depth, include_compare=False,
                return_internal=True)
            if expected_version is not None and impact["state_version"] != expected_version:
                raise VersionConflict(
                    "impact preview is stale: expected branch version %d, got %d"
                    % (expected_version, impact["state_version"]))
            if (expected_preview_digest is not None
                    and impact["preview_digest"] != expected_preview_digest):
                raise VersionConflict("impact preview digest is stale; refresh before reading")
            norm = internal["norm"]
            pack = self._build_impact_context_pack_impl(
                impact, internal, norm, budget=budget, tokenizer=tokenizer)
            final_version = self.get_state_version(branch_uid)
            if final_version != impact["state_version"]:
                raise VersionConflict("branch changed while the impact context pack was built")
            return pack

    # ---------- validation / helpers ----------
    @staticmethod
    def _impact_options(branch_uid, target_type, target_uid, scope, pov_char,
                        participants, compare_branch_uid, limit, max_depth):
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise ValueError("branch_uid is required")
        if target_type not in ("scene", "chapter"):
            raise StorageError("impact target_type must be scene or chapter")
        if not isinstance(target_uid, str) or not target_uid.strip():
            raise ValueError("target_uid is required")
        if scope is not None and scope not in IMPACT_SCOPES:
            raise ValueError("scope must be scene_forward, chapter or book_graph")
        if pov_char is not None:
            if not isinstance(pov_char, str) or not pov_char.strip():
                raise ValueError("pov_char must be non-empty text when provided")
            pov_char = pov_char.strip()
        if participants is not None:
            if pov_char is None:
                raise ValueError("participants requires pov_char")
            if not isinstance(participants, (list, tuple)):
                raise ValueError("participants must be a list of non-empty strings")
            normalized = []
            for item in participants:
                if not isinstance(item, str) or not item.strip():
                    raise ValueError("participants entries must be non-empty strings")
                value = item.strip()
                if value not in normalized:
                    normalized.append(value)
            participants = normalized
        else:
            participants = []
        if compare_branch_uid is not None:
            if (not isinstance(compare_branch_uid, str)
                    or not compare_branch_uid.strip()):
                raise ValueError("compare_branch_uid must be non-empty text when provided")
            compare_branch_uid = compare_branch_uid.strip()
        if (isinstance(limit, bool) or not isinstance(limit, int)
                or not 1 <= limit <= 500):
            raise StorageError("limit must be an integer between 1 and 500")
        if (isinstance(max_depth, bool) or not isinstance(max_depth, int)
                or not 1 <= max_depth <= 64):
            raise StorageError("max_depth must be an integer between 1 and 64")
        canonical_scope = scope or "scene_forward"
        return {
            "branch_uid": branch_uid.strip(), "target_type": target_type,
            "target_uid": target_uid.strip(), "requested_scope": scope,
            "canonical_scope": canonical_scope,
            "scope_label": scope if scope is not None else LEGACY_IMPACT_SCOPE,
            "pov_char": pov_char, "participants": participants,
            "compare_branch_uid": compare_branch_uid,
            "limit": limit, "max_depth": max_depth,
        }

    @staticmethod
    def _impact_variable_limit(db):
        try:
            value = db.conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER)
        except (AttributeError, TypeError):
            value = 999
        value = int(value or 999)
        return max(1, value)

    def _impact_chunk_size(self, reserve=2):
        # Keep well below SQLite's host-parameter limit (fallback 999).
        limit = self._impact_variable_limit(self.db)
        return max(1, min(400, (limit - reserve) // 2))

    @staticmethod
    def _impact_scene_summary(row, role=None):
        item = {
            "scene_uid": row["scene_uid"], "scene_title": row.get("scene_title"),
            "chapter_uid": row.get("chapter_uid"),
            "chapter_title": row.get("chapter_title"),
            "book_uid": row.get("book_uid"),
            "story_time_anchor": row.get("story_time_anchor"),
            "scene_order": row.get("scene_order"),
            "scene_number": row.get("scene_number"),
        }
        if role:
            item["role"] = role
        return item

    def _impact_participants_acl(self, norm):
        return list(norm["participants"])

    # ---------- scope / legacy compatibility helpers ----------
    def _impact_scope_rows(self, rows, target_type, target_uid, target_rows, scope):
        first = target_rows[0]
        book_rows = [r for r in rows if r["book_uid"] == first["book_uid"]]
        if scope in (None, "scene_forward"):
            first_index = next(i for i, r in enumerate(book_rows)
                               if r["scene_uid"] == first["scene_uid"])
            return book_rows, book_rows[first_index:]
        if scope == "chapter":
            chapter_uid = first["chapter_uid"]
            chapter_rows = [r for r in book_rows if r["chapter_uid"] == chapter_uid]
            if target_type == "scene":
                index = next(i for i, r in enumerate(chapter_rows)
                             if r["scene_uid"] == target_uid)
                return book_rows, chapter_rows[index:]
            return book_rows, chapter_rows
        return book_rows, list(book_rows)

    def _impact_legacy_continuity(self, branch_uid, affected):
        continuity = []
        for row in affected:
            review = self.review_declared_continuity(branch_uid, row["scene_uid"])
            continuity.append({
                "scene_uid": row["scene_uid"], "scene_title": row["scene_title"],
                "chapter_uid": row["chapter_uid"], "chapter_title": row["chapter_title"],
                "story_time_anchor": row.get("story_time_anchor"),
                "finding_count": len(review["findings"]), "findings": review["findings"],
                "recomputed_read_only": True,
            })
        return continuity

    def _impact_reports(self, branch_uid, target_type, target_uid, target_rows, affected):
        reports = self.list_agent_reports(branch_uid, limit=200)
        impacted_reports = []
        affected_ids = {r["scene_uid"] for r in affected}
        changed_ids = ({target_uid} if target_type == "scene" else
                       {r["scene_uid"] for r in target_rows})

        def references_scene(value):
            if isinstance(value, str):
                return value in changed_ids
            if isinstance(value, dict):
                return any(references_scene(k) or references_scene(v) for k, v in value.items())
            if isinstance(value, (list, tuple)):
                return any(references_scene(item) for item in value)
            return False

        for report in reports:
            source_target = report.get("target_uid")
            source_type = report.get("target_type")
            has_source_candidate = bool(report.get("source_draft_uid"))
            direct = ((source_type == target_type and source_target == target_uid) or
                      (target_type == "chapter" and source_type == "scene"
                       and source_target in changed_ids))
            referenced = references_scene(report.get("context_source_refs") or [])
            downstream_source = (has_source_candidate and source_target in affected_ids
                                 and source_target not in changed_ids)
            stale = bool(report.get("stale"))
            impact = ("direct_source" if direct else "context_reference" if referenced else
                      "downstream_source" if downstream_source else
                      "branch_scope_unknown" if stale else "not_stale")
            impacted_reports.append({
                "report_uid": report["report_uid"], "role_id": report["role_id"],
                "created_at": report["created_at"], "stale": stale,
                "stale_reasons": report.get("stale_reasons", []), "impact": impact,
                "source_draft_uid": report.get("source_draft_uid"),
                "target_type": source_type, "target_uid": source_target,
            })
        counts = {
            "direct_source": sum(1 for r in impacted_reports if r["impact"] == "direct_source"),
            "context_reference": sum(1 for r in impacted_reports if r["impact"] == "context_reference"),
            "downstream_source": sum(1 for r in impacted_reports if r["impact"] == "downstream_source"),
            "branch_scope_unknown": sum(1 for r in impacted_reports if r["impact"] == "branch_scope_unknown"),
            "not_stale": sum(1 for r in impacted_reports if r["impact"] == "not_stale"),
        }
        return impacted_reports, counts

    def _impact_scene_continuity_graph(self, book_rows):
        """Derive scene prerequisite edges and explicit scene references from SQL rows only."""
        fact_source, event_source, presence_source = {}, {}, {}
        edges, seen_edges = [], set()
        scene_events, scene_entities, scene_facts = {}, {}, {}
        scene_requires_events, scene_establishes_events, scene_event_links = {}, {}, {}
        scene_requires_facts, scene_establishes_facts = {}, {}
        malformed_scene_uids = []

        def add_edge(source, target, kind):
            if not source or not target or source == target:
                return
            key = (source, target, kind)
            if key not in seen_edges:
                seen_edges.add(key)
                edges.append(key)

        for row in book_rows:
            uid = row["scene_uid"]
            raw = row.get("metadata")
            if self._continuity_metadata_issue(raw):
                malformed_scene_uids.append(uid)
            block = self._continuity_metadata(raw)
            identity = scene_entities.setdefault(uid, set())
            for field in ("pov_uid", "location_uid"):
                if isinstance(row.get(field), str) and row[field].strip():
                    identity.add(row[field].strip())

            requires = self._knowledge_keys(block.get("requires"))
            establishes = self._knowledge_keys(block.get("establishes"))
            for character, fact in sorted(requires | establishes):
                identity.add(character)
                scene_facts.setdefault(uid, set()).add((character, fact))
            for category in ("requires_presence", "establishes_presence", "arrivals", "departures"):
                for character, location in sorted(self._presence_keys(block.get(category))):
                    identity.add(character)
                    identity.add(location)
            requires_events = self._event_keys(block.get("requires_events"))
            establishes_events = self._event_keys(block.get("establishes_events"))
            event_links = self._event_keys(block.get("event_links"))
            all_events = requires_events | establishes_events | event_links
            if all_events:
                scene_events.setdefault(uid, set()).update(all_events)
                if requires_events:
                    scene_requires_events.setdefault(uid, set()).update(requires_events)
                if establishes_events:
                    scene_establishes_events.setdefault(uid, set()).update(establishes_events)
                if event_links:
                    scene_event_links.setdefault(uid, set()).update(event_links)
            if requires:
                scene_requires_facts.setdefault(uid, set()).update(requires)
            if establishes:
                scene_establishes_facts.setdefault(uid, set()).update(establishes)

            for character, fact in sorted(requires):
                source = fact_source.get((character, fact))
                if source:
                    add_edge(source, uid, "scene_requires_fact")
            for character, location in sorted(self._presence_keys(block.get("requires_presence"))):
                source = presence_source.get((character, location))
                if source:
                    add_edge(source, uid, "scene_requires_presence")
            for event_id in sorted(requires_events):
                source = event_source.get(event_id)
                if source:
                    add_edge(source, uid, "scene_requires_event")

            for character, fact in sorted(establishes):
                fact_source[(character, fact)] = uid
            for event_id in sorted(establishes_events):
                event_source[event_id] = uid
            for character, location in sorted(self._presence_keys(block.get("establishes_presence"))):
                presence_source[(character, location)] = uid
            for character, location in sorted(self._presence_keys(block.get("departures"))):
                presence_source.pop((character, location), None)
            for character, location in sorted(self._presence_keys(block.get("arrivals"))):
                presence_source[(character, location)] = uid

        return {
            "prerequisite_edges": edges,
            "scene_events": scene_events,
            "scene_entities": scene_entities,
            "scene_facts": scene_facts,
            "scene_requires_events": scene_requires_events,
            "scene_establishes_events": scene_establishes_events,
            "scene_event_links": scene_event_links,
            "scene_requires_facts": scene_requires_facts,
            "scene_establishes_facts": scene_establishes_facts,
            "malformed_scene_uids": malformed_scene_uids,
        }

    # ---------- strict ACL / policy helpers ----------
    @staticmethod
    def _impact_known_by_strict(raw):
        """Parse known_by strictly; malformed metadata fails closed as (False, [])."""
        if raw in (None, ""):
            return True, []
        if isinstance(raw, (list, tuple)):
            values = list(raw)
        elif isinstance(raw, str):
            text = raw.strip()
            if text.startswith("[") or text.endswith("]"):
                try:
                    values = json.loads(text)
                except (TypeError, ValueError):
                    return False, []
                if not isinstance(values, list):
                    return False, []
            else:
                values = [part.strip() for part in text.split(",")]
        else:
            return False, []
        cleaned = []
        for value in values:
            if not isinstance(value, str) or not value.strip() or value.strip() in cleaned:
                return False, []
            cleaned.append(value.strip())
        return True, cleaned

    @classmethod
    def _impact_acl_policy_state(cls, rec):
        visibility = rec.get("visibility", "character")
        role = rec.get("epistemic_role", "unspecified")
        if not isinstance(visibility, str) or visibility not in VISIBILITY:
            return False, "invalid_visibility"
        if not isinstance(role, str) or role not in EPISTEMIC_ROLES:
            return False, "invalid_epistemic_role"
        if (visibility == "author_only") != (role == "author_knowledge"):
            return False, "policy_pair_mismatch"
        valid_known, known = cls._impact_known_by_strict(rec.get("known_by"))
        if not valid_known:
            return False, "malformed_known_by"
        if role in ("character_belief", "rumor") and not known:
            return False, "restricted_without_known_by"
        return True, ""

    def _impact_ledger_visibility(self, rec, norm):
        """Return (visible, acl_filtered, malformed). Author mode sees every row."""
        valid, _ = self._impact_acl_policy_state(rec)
        if norm["pov_char"] is None:
            return True, False, not valid
        if not valid:
            return False, True, True
        acl_rec = {
            "rec_type": rec.get("rec_type"), "known_by": rec.get("known_by"),
            "visibility": rec.get("visibility", "character"),
            "epistemic_role": rec.get("epistemic_role", "unspecified"),
        }
        allowed_inject, _ = self.acl.can_inject(
            acl_rec, norm["pov_char"], norm["participants"])
        allowed_narrate = self.acl.can_narrate(acl_rec, norm["pov_char"])
        if not allowed_inject or not allowed_narrate:
            return False, True, False
        return True, False, False

    def _impact_event_visibility(self, event_row, norm):
        """Return (visible, actors, malformed). POV rule mirrors L2 event selection."""
        raw = event_row.get("actors")
        malformed = False
        actors = []
        try:
            parsed = json.loads(raw) if raw else []
        except (TypeError, ValueError):
            parsed = None
        if not isinstance(parsed, list):
            malformed = True
        else:
            actors = parsed
        if norm["pov_char"] is None or self.acl.pov_mode == "omniscient":
            return True, actors, malformed
        if malformed:
            return False, actors, True
        allowed = set(norm["participants"]) | {norm["pov_char"]}
        if any(isinstance(actor, str) and actor.strip() and actor.strip() in allowed
               for actor in actors):
            return True, actors, False
        return False, actors, False

    def _impact_source_policy_state(self, branch_uid, kind, uid, norm):
        """Strict Source Policy gate reused by context pack and POV scene source checks."""
        row = self._canonical_policy_source(branch_uid, kind, uid)
        if row is None:
            return False, "source_missing_or_not_canonical", None
        policies = self.db.query(
            "SELECT visibility,epistemic_role,known_by,source_hash FROM writing_source_policies "
            "WHERE branch_uid=? AND source_kind=? AND source_uid=?", (branch_uid, kind, uid))
        if not policies:
            return False, "source_policy_absent", None
        policy = dict(policies[0])
        if policy["source_hash"] != source_digest(row):
            return False, "source_policy_stale", None
        visibility, role = policy.get("visibility"), policy.get("epistemic_role")
        if (visibility not in VISIBILITY or role not in EPISTEMIC_ROLES
                or (visibility == "author_only") != (role == "author_knowledge")):
            return False, "source_policy_invalid", None
        if visibility == "author_only" or role == "author_knowledge":
            return False, "author_only", None
        valid_known, known = self._impact_known_by_strict(policy.get("known_by"))
        if not valid_known:
            return False, "source_policy_malformed_known_by", None
        restricted = role in ("character_belief", "rumor")
        if restricted and not known:
            return False, "source_policy_restricted_without_known_by", None
        if norm["pov_char"] is None:
            if restricted:
                return False, "pov_required_for_restricted_source", None
            return True, "source_policy_approved_author_mode", row
        if restricted and norm["pov_char"] not in known:
            return False, "restricted_source_not_known_by_pov", None
        acl_rec = {"rec_type": "writing_source", "visibility": visibility,
                   "epistemic_role": role, "known_by": policy.get("known_by")}
        allowed_inject, _ = self.acl.can_inject(
            acl_rec, norm["pov_char"], norm["participants"])
        allowed_narrate = self.acl.can_narrate(acl_rec, norm["pov_char"])
        if not allowed_inject or not allowed_narrate:
            return False, "pov_acl_denied", None
        return True, ("restricted_source_known_by_pov" if restricted
                      else "source_policy_approved_pov"), row

    def _impact_scene_accepted_draft(self, branch_uid, scene_uid):
        rows = self.db.query(
            "SELECT accepted_draft_uid FROM writing_object_state WHERE branch_uid=? "
            "AND object_type='scene' AND object_uid=? AND lifecycle_state='active'",
            (branch_uid, scene_uid))
        if not rows or not rows[0]["accepted_draft_uid"]:
            return None
        drafts = self.db.query(
            "SELECT draft_uid,branch_uid,scene_uid,content,content_hash,status "
            "FROM writing_scene_drafts WHERE branch_uid=? AND scene_uid=? "
            "AND draft_uid=? AND status='accepted'",
            (branch_uid, scene_uid, rows[0]["accepted_draft_uid"]))
        if not drafts:
            return None
        draft = dict(drafts[0])
        if hashlib.sha256((draft.get("content") or "").encode("utf-8")).hexdigest() != draft.get("content_hash"):
            return None
        return draft

    # ---------- impact analysis implementation ----------
    def _analyze_writing_impact_impl(self, branch_uid, target_type, target_uid, *,
                                     scope, pov_char, participants, compare_branch_uid,
                                     limit, max_depth, include_compare,
                                     return_internal=False):
        norm = self._impact_options(branch_uid, target_type, target_uid, scope,
                                    pov_char, participants, compare_branch_uid,
                                    limit, max_depth)
        branch_uid = norm["branch_uid"]
        if not self._writing_object_belongs(branch_uid, target_type, target_uid):
            raise StorageError("impact target does not belong to branch story")
        state_version = self.get_state_version(branch_uid)
        rows = self._branch_scene_rows(branch_uid)
        target_rows = [
            r for r in rows
            if (r["scene_uid"] == target_uid if target_type == "scene"
                else r["chapter_uid"] == target_uid)
        ]
        if not target_rows:
            raise StorageError("impact target has no scenes in this branch")
        book_rows, affected = self._impact_scope_rows(
            rows, target_type, target_uid, target_rows, norm["requested_scope"])
        continuity = self._impact_legacy_continuity(branch_uid, affected)
        reports, report_counts = self._impact_reports(
            branch_uid, target_type, target_uid, target_rows, affected)
        tc = self._impact_scene_continuity_graph(book_rows)
        graph_data, internal = self._impact_collect_graph(
            branch_uid, norm, book_rows, affected, target_rows, tc, limit, max_depth)
        if norm["pov_char"] is not None:
            # POV responses never repeat identifiers, findings or titles of
            # scenes whose source fragment is policy-denied, and never echo
            # findings that reference ACL-hidden Ledger records or events.
            continuity = self._impact_scrub_continuity(continuity, internal)
        affected_scene_uids = [r["scene_uid"] for r in affected]
        compare_result = None
        if include_compare and norm["compare_branch_uid"]:
            compare_result = self._impact_compare_branch(
                branch_uid, norm, target_type, target_uid, affected_scene_uids)
        affected_branch_count = 1 + (
            1 if compare_result and compare_result.get("available") else 0)
        active_ledger = graph_data["nodes"]["ledger_records"]
        active_cards = graph_data["nodes"]["canon_cards"]
        conflict_count = sum(
            1 for item in continuity for finding in item["findings"]
            if finding.get("code") in _CONFLICT_CONTINUITY_CODES)
        visible_uids = set(internal["graph_scene_uids"])
        visible_affected = [r for r in affected if r["scene_uid"] in visible_uids]
        counters = {
            "affected_scene_count": len(visible_affected),
            "affected_chapter_count": len({r["chapter_uid"] for r in visible_affected}),
            "affected_branch_count": affected_branch_count,
            "active_ledger_record_count": len(active_ledger),
            "active_canon_card_count": len(active_cards),
            "max_dependency_depth": graph_data["max_dependency_depth"],
            "cross_domain_edge_count": sum(
                1 for edge in graph_data["edges"]
                if edge["source"].split(":", 1)[0] != edge["target"].split(":", 1)[0]),
            "actor_issue_count": sum(
                1 for item in graph_data["actor_resolution"]
                if item.get("status") != "resolved"),
            "stale_actor_resolution_count": len(graph_data["stale_actor_resolutions"]),
            "applied_author_resolution_count": len(graph_data["applied_author_resolutions"]),
            "never_drop_record_count": sum(
                1 for record in active_ledger if record.get("rec_type") in NEVER_DROP),
            "conflict_indicator_count": conflict_count,
            "malformed_policy_count": graph_data["malformed_policy_count"],
            "truncated": bool(graph_data["truncated"]["any"]),
            "acl_filtered": bool(graph_data["acl_filtered"]),
        }
        label, reasons = evaluate_blast_radius(counters)
        result = {
            "branch_uid": branch_uid, "target_type": target_type,
            "target_uid": norm["target_uid"], "scope": norm["scope_label"],
            "requested_scope": norm["requested_scope"],
            "canonical_scope": norm["canonical_scope"],
            "state_version": state_version, "read_only": True,
            "mutates_manuscript": False, "mutates_canon": False, "model_called": False,
            "pov_mode": self.acl.pov_mode, "pov_char": norm["pov_char"],
            "participants": list(norm["participants"]),
            "acl_filtered": bool(graph_data["acl_filtered"]),
            "affected_scene_count": len(affected), "continuity": continuity,
            "reports": reports, "report_counts": report_counts,
            "blast_radius_rule_version": BLAST_RADIUS_RULE_VERSION,
            "blast_radius": label, "blast_radius_reasons": reasons,
            "blast_radius_counters": counters,
            "inventory_complete": bool(
                not graph_data["truncated"]["any"] and not graph_data["acl_filtered"]),
            "truncated": graph_data["truncated"],
            "limit_reached": graph_data["limit_reached"],
            "graph_contract": IMPACT_GRAPH_CONTRACT,
            "graph": {"nodes": graph_data["nodes"], "edges": graph_data["edges"],
                      "truncated": graph_data["truncated"]},
            "upstream_prerequisites": graph_data["upstream_prerequisites"],
            "downstream_affected": graph_data["downstream_affected"],
            "actor_resolution": graph_data["actor_resolution"],
            "applied_author_resolutions": graph_data["applied_author_resolutions"],
            "stale_actor_resolutions": graph_data["stale_actor_resolutions"],
            "stale_or_unknown_references": graph_data["stale_or_unknown_references"],
            "source_policy_contract": (
                "scene_source_fragments_gated_by_source_policy_in_pov_graph_and_context_pack"),
        }
        if compare_result is not None:
            result["compare_branch"] = compare_result
        digest_payload = {
            key: result[key] for key in sorted(result) if key != "preview_digest"
        }
        result["preview_digest"] = hashlib.sha256(
            json.dumps(digest_payload, ensure_ascii=False, sort_keys=True,
                       separators=(",", ":")).encode("utf-8")).hexdigest()
        if return_internal:
            internal["impact"] = result
            return result, internal
        return result

    def _impact_compare_branch(self, branch_uid, norm, target_type, target_uid,
                               affected_scene_uids):
        compare = norm["compare_branch_uid"]
        origin = self.db.query(
            "SELECT story_uid FROM branches WHERE branch_uid=?", (branch_uid,))
        target = self.db.query(
            "SELECT story_uid FROM branches WHERE branch_uid=?", (compare,))
        if not target:
            raise StorageError("unknown branch " + compare)
        same_story = bool(origin and origin[0]["story_uid"] == target[0]["story_uid"])
        result = {
            "branch_uid": compare, "same_story": same_story, "available": False,
            "read_only": True, "mutates_manuscript": False, "mutates_canon": False,
            "model_called": False,
        }
        if not same_story:
            result["reason"] = "different_story"
            return result
        result["available"] = True
        result["state_version"] = self.get_state_version(compare)
        try:
            rows = self._branch_scene_rows(compare)
        except StorageError:
            rows = []
        target_rows = [
            r for r in rows
            if (r["scene_uid"] == target_uid if target_type == "scene"
                else r["chapter_uid"] == target_uid)
        ]
        if not target_rows:
            compare_affected = []
            result["target_present"] = False
            result["reason"] = "target_not_placed_in_compare_branch"
        else:
            _book_rows, compare_rows = self._impact_scope_rows(
                rows, target_type, target_uid, target_rows,
                norm["requested_scope"])
            compare_affected = [r["scene_uid"] for r in compare_rows]
            result["target_present"] = True
        current_set, compare_set = set(affected_scene_uids), set(compare_affected)
        result["affected_scene_count"] = len(compare_affected)
        result["affected_scene_uids"] = compare_affected
        result["divergence"] = {
            "only_in_branch": [x for x in affected_scene_uids if x not in compare_set],
            "only_in_compare": [x for x in compare_affected if x not in current_set],
            "shared": [x for x in affected_scene_uids if x in compare_set],
        }
        return result

    _IMPACT_LEDGER_COLUMNS = (
        "record_uid,branch_uid,entity_uid,rec_type,field_path,scope,ref_event_uid,"
        "now_value,was_value,cause,when_day,when_clock,certainty,assertion_status,"
        "lifecycle_state,known_by,reveal_condition,visibility,epistemic_role,record_version"
    )

    def _impact_fetch_entities(self, branch_uid, entity_uids=(), name_values=()):
        entities = {}
        chunk = self._impact_chunk_size(2)
        entity_list = sorted({x for x in entity_uids
                              if isinstance(x, str) and x.strip()})
        name_list = sorted({x for x in name_values
                            if isinstance(x, str) and x.strip()})

        def run(entity_chunk, name_chunk):
            clauses, params = [], [branch_uid]
            if entity_chunk:
                marks = ",".join("?" for _ in entity_chunk)
                clauses.append("entity_uid IN (" + marks + ")")
                params.extend(entity_chunk)
            if name_chunk:
                marks = ",".join("?" for _ in name_chunk)
                clauses.append("normalized_name IN (" + marks + ")")
                params.extend(name_chunk)
            if not clauses:
                return
            rows = self.db.query(
                "SELECT entity_uid,branch_uid,entity_type,normalized_name FROM entities "
                "WHERE branch_uid=? AND (" + " OR ".join(clauses) + ") ORDER BY entity_uid",
                tuple(params))
            for row in rows:
                entities[row["entity_uid"]] = dict(row)

        for offset in range(0, len(entity_list), chunk):
            run(entity_list[offset:offset + chunk], [])
        for offset in range(0, len(name_list), chunk):
            run([], name_list[offset:offset + chunk])
        return entities

    @staticmethod
    def _impact_ledger_summary(row):
        item = {key: row.get(key) for key in (
            "record_uid", "rec_type", "field_path", "entity_uid", "ref_event_uid",
            "scope", "certainty", "assertion_status", "lifecycle_state",
            "visibility", "epistemic_role", "now_value", "cause", "when_day",
            "when_clock")}
        item["never_drop"] = item.get("rec_type") in NEVER_DROP
        return item

    @staticmethod
    def _impact_event_summary(row):
        return {key: row.get(key) for key in (
            "event_uid", "seq", "when_day", "when_clock", "action", "outcome",
            "priority", "offscreen", "lifecycle_state")}

    def _impact_collect_graph(self, branch_uid, norm, book_rows, affected_rows,
                              target_rows, tc, limit, max_depth):
        pov = norm["pov_char"]
        scene_by_uid = {row["scene_uid"]: row for row in book_rows}
        scene_order = [row["scene_uid"] for row in book_rows]
        acl_state = {"filtered": False, "malformed_policy": 0}

        def mark_acl():
            acl_state["filtered"] = True

        scene_up = {uid: set() for uid in scene_order}
        scene_down = {uid: set() for uid in scene_order}
        for source, target, _kind in tc["prerequisite_edges"]:
            if source in scene_by_uid and target in scene_by_uid:
                scene_down[source].add(target)
                scene_up[target].add(source)

        # Source Policy gate runs BEFORE any traversal so a denied scene never
        # enters the graph, its counters or its paths.  Target scenes stay in
        # scope (the caller explicitly named them); every other scene whose
        # accepted draft is policy-denied for this POV is omitted generically
        # and only the boolean acl_filtered is exposed.
        target_uid_set = set()
        scene_gate = {}

        def scene_source_visible(uid):
            if pov is None or uid in target_uid_set:
                return True
            if uid in scene_gate:
                return scene_gate[uid]
            visible = True
            draft = self._impact_scene_accepted_draft(branch_uid, uid)
            if draft is not None:
                allowed, _reason, _row = self._impact_source_policy_state(
                    branch_uid, "scene_draft", draft["draft_uid"], norm)
                if not allowed:
                    visible = False
                    mark_acl()
            scene_gate[uid] = visible
            return visible

        def scene_walk(seeds, adjacency, cap):
            seeds = [uid for uid in seeds if scene_source_visible(uid)]
            depth_of = {uid: 0 for uid in seeds}
            parent_of = {uid: None for uid in seeds}
            frontier = list(seeds)
            depth_reached, depth_truncated, cap_truncated = 0, False, False
            depth = 0
            while frontier and depth < max_depth:
                depth += 1
                next_frontier = []
                for uid in sorted(frontier):
                    for nxt in sorted(adjacency.get(uid, ())):
                        if nxt in depth_of or not scene_source_visible(nxt):
                            continue
                        if len(depth_of) >= len(seeds) + cap:
                            cap_truncated = True
                            continue
                        depth_of[nxt] = depth
                        parent_of[nxt] = uid
                        next_frontier.append(nxt)
                if next_frontier:
                    depth_reached = depth
                frontier = next_frontier
            if frontier and depth >= max_depth:
                for uid in frontier:
                    if any(nxt not in depth_of and scene_source_visible(nxt)
                           for nxt in adjacency.get(uid, ())):
                        depth_truncated = True
                        break
            return depth_of, parent_of, depth_reached, depth_truncated, cap_truncated

        affected_uids = [row["scene_uid"] for row in affected_rows]
        target_uids = [row["scene_uid"] for row in target_rows]
        target_uid_set = set(target_uids)
        up_walk = scene_walk(target_uids, scene_up, limit)
        # Downstream traversal starts at the changed target(s), not at the whole
        # linear scope, so declared dependents outside the scope are found.
        down_walk = scene_walk(target_uids, scene_down, limit)
        scene_depth_truncated = up_walk[3] or down_walk[3]
        scene_cap_truncated = up_walk[4] or down_walk[4]
        graph_scene_set = (set(affected_uids) | set(target_uids)
                           | set(up_walk[0]) | set(down_walk[0]))
        graph_scene_set = {uid for uid in graph_scene_set if scene_source_visible(uid)}
        graph_scene_uids = [uid for uid in scene_order if uid in graph_scene_set]

        explicit_event_ids = sorted({
            event_id for scene_uid in graph_scene_uids
            for event_id in tc["scene_events"].get(scene_uid, set())})
        events_truncated = False
        if len(explicit_event_ids) > limit:
            events_truncated = True
            explicit_event_ids = explicit_event_ids[:limit]

        def fetch_active_events(uids):
            found = {}
            chunk = self._impact_chunk_size(1)
            ordered = sorted(set(uids))
            for offset in range(0, len(ordered), chunk):
                batch = ordered[offset:offset + chunk]
                marks = ",".join("?" for _ in batch)
                rows = self.db.query(
                    "SELECT event_uid,branch_uid,seq,when_day,when_clock,actors,action,"
                    "outcome,consequence,priority,offscreen,content_hash,lifecycle_state,"
                    "source_state_version FROM events WHERE branch_uid=? "
                    "AND lifecycle_state='active' AND event_uid IN (" + marks + ")",
                    (branch_uid, *batch))
                for row in rows:
                    found[row["event_uid"]] = dict(row)
            return found

        visible_events, hidden_event_uids = {}, set()
        candidate_events = fetch_active_events(explicit_event_ids)
        for event_uid in explicit_event_ids:
            row = candidate_events.get(event_uid)
            if row is None:
                continue
            visible, _actors, _malformed = self._impact_event_visibility(row, norm)
            if not visible:
                mark_acl()
                hidden_event_uids.add(event_uid)
                continue
            visible_events[event_uid] = row

        base_entity_uids = set()
        for scene_uid in graph_scene_uids:
            base_entity_uids.update(tc["scene_entities"].get(scene_uid, set()))

        def actor_strings(event_row):
            raw = event_row.get("actors")
            try:
                parsed = json.loads(raw) if raw else []
            except (TypeError, ValueError):
                return []
            if not isinstance(parsed, list):
                return []
            return [item.strip() for item in parsed
                    if isinstance(item, str) and item.strip()]

        actor_values = []
        for event_row in visible_events.values():
            actor_values.extend(actor_strings(event_row))
        entities = self._impact_fetch_entities(
            branch_uid, base_entity_uids, actor_values)

        def entity_matches_for(actor):
            return [entity for entity in entities.values()
                    if entity["entity_uid"] == actor
                    or entity["normalized_name"] == actor]

        resolutions = {}
        if visible_events:
            event_uids = sorted(visible_events)
            chunk = self._impact_chunk_size(1)
            raw_resolutions = {}
            for offset in range(0, len(event_uids), chunk):
                batch = event_uids[offset:offset + chunk]
                marks = ",".join("?" for _ in batch)
                rows = self.db.query(
                    "SELECT event_uid,actor_ref,resolved_entity_uid,event_digest "
                    "FROM event_actor_resolutions WHERE branch_uid=? "
                    "AND event_uid IN (" + marks + ")", (branch_uid, *batch))
                for row in rows:
                    raw_resolutions[(row["event_uid"], row["actor_ref"])] = dict(row)
            digest_matching_entities = set()
            for key, resolution in raw_resolutions.items():
                event = visible_events.get(resolution["event_uid"])
                if event is not None and resolution["event_digest"] == event_actor_source_digest(event):
                    digest_matching_entities.add(resolution["resolved_entity_uid"])
            extra_entities = self._impact_fetch_entities(
                branch_uid, digest_matching_entities, ())
            for uid, row in extra_entities.items():
                entities.setdefault(uid, row)
            for key, resolution in raw_resolutions.items():
                event = visible_events.get(resolution["event_uid"])
                if event is None:
                    continue
                if resolution["event_digest"] != event_actor_source_digest(event):
                    resolutions[key] = {"stale": True, "reason": "event_changed", "entity": None}
                elif resolution["resolved_entity_uid"] not in entities:
                    resolutions[key] = {"stale": True, "reason": "entity_missing", "entity": None}
                else:
                    resolutions[key] = {"stale": False, "reason": None,
                                        "entity": entities[resolution["resolved_entity_uid"]]}

        actor_resolution = []
        resolved_event_entities = {}
        applied_author_resolutions = []
        stale_actor_resolutions = []
        stale_resolution_keys = set()

        def resolve_event_actors(event):
            uid = event["event_uid"]
            raw = event.get("actors")
            try:
                parsed = json.loads(raw) if raw else []
            except (TypeError, ValueError):
                parsed = None
            if not isinstance(parsed, list):
                actor_resolution.append({
                    "event_uid": uid, "actor": None, "status": "malformed_actors"})
                return set()
            resolved_entities = set()
            for actor in parsed:
                if not isinstance(actor, str) or not actor.strip():
                    actor_resolution.append({
                        "event_uid": uid, "actor": actor, "status": "invalid"})
                    continue
                actor = actor.strip()
                matches = entity_matches_for(actor)
                if len(matches) == 1:
                    entity = matches[0]
                    resolved_entities.add(entity["entity_uid"])
                    actor_resolution.append({
                        "event_uid": uid, "actor": actor, "status": "resolved",
                        "entity_uid": entity["entity_uid"],
                        "resolution_source": "exact_unique"})
                    continue
                author = resolutions.get((uid, actor))
                if author is not None and not author["stale"]:
                    entity = author["entity"]
                    resolved_entities.add(entity["entity_uid"])
                    actor_resolution.append({
                        "event_uid": uid, "actor": actor, "status": "resolved",
                        "entity_uid": entity["entity_uid"],
                        "resolution_source": "author_explicit"})
                    applied_author_resolutions.append({
                        "event_uid": uid, "actor_ref": actor,
                        "resolved_entity_uid": entity["entity_uid"]})
                    continue
                entry = {"event_uid": uid, "actor": actor,
                         "status": "ambiguous" if matches else "unresolved"}
                if author is not None and author["stale"]:
                    entry["author_resolution_stale"] = True
                    entry["staleness_reason"] = author["reason"]
                    if (uid, actor) not in stale_resolution_keys:
                        stale_resolution_keys.add((uid, actor))
                        stale_actor_resolutions.append({
                            "event_uid": uid, "actor_ref": actor,
                            "staleness_reason": author["reason"]})
                actor_resolution.append(entry)
            return resolved_entities

        all_actor_entity_uids = set()
        for event_uid in sorted(visible_events):
            found = resolve_event_actors(visible_events[event_uid])
            resolved_event_entities[event_uid] = found
            all_actor_entity_uids.update(found)

        # ---- Ledger seeds from explicit SQL references only ----
        fact_ids = set()
        for scene_uid in graph_scene_uids:
            for _character, fact in tc["scene_facts"].get(scene_uid, set()):
                if isinstance(fact, str) and fact:
                    fact_ids.add(fact)

        seed_entity_uids = set()
        for scene_uid in graph_scene_uids:
            seed_entity_uids.update(tc["scene_entities"].get(scene_uid, set()))
        seed_entity_uids.update(all_actor_entity_uids)

        ledger_by_uid = {}

        def fetch_ledger(column, values):
            chunk = self._impact_chunk_size(2)
            ordered = sorted({x for x in values if isinstance(x, str) and x})
            for offset in range(0, len(ordered), chunk):
                batch = ordered[offset:offset + chunk]
                marks = ",".join("?" for _ in batch)
                rows = self.db.query(
                    "SELECT " + self._IMPACT_LEDGER_COLUMNS + " FROM ledger "
                    "WHERE branch_uid=? AND lifecycle_state='active' "
                    "AND " + column + " IN (" + marks + ")",
                    (branch_uid, *batch))
                for row in rows:
                    ledger_by_uid[row["record_uid"]] = dict(row)

        fetch_ledger("entity_uid", seed_entity_uids)
        fetch_ledger("ref_event_uid", set(visible_events))
        fetch_ledger("record_uid", fact_ids)

        gate_cache = {}
        hidden_ledger_uids = set()

        def ledger_gate(rec):
            uid = rec["record_uid"]
            if uid not in gate_cache:
                visible, _filtered, malformed = self._impact_ledger_visibility(rec, norm)
                if visible and malformed:
                    acl_state["malformed_policy"] += 1
                gate_cache[uid] = visible
                if not visible:
                    mark_acl()
                    hidden_ledger_uids.add(uid)
            return gate_cache[uid]

        def ledger_active_visible(uid):
            if uid not in ledger_by_uid:
                fetch_ledger("record_uid", [uid])
            rec = ledger_by_uid.get(uid)
            return rec is not None and ledger_gate(rec)

        seed_records = sorted(ledger_by_uid)
        ledger_seed_truncated = len(seed_records) > limit
        if ledger_seed_truncated:
            seed_records = seed_records[:limit]
        visible_ledger = {}
        gated_seeds = []
        for uid in seed_records:
            if ledger_gate(ledger_by_uid[uid]):
                gated_seeds.append(uid)
                visible_ledger[uid] = ledger_by_uid[uid]

        def dep_neighbors(direction, uids):
            anchor_col = "child_record_uid" if direction == "parent" else "parent_record_uid"
            neighbor_col = "parent_record_uid" if direction == "parent" else "child_record_uid"
            found = {}
            chunk = self._impact_chunk_size(1)
            ordered = sorted(set(uids))
            for offset in range(0, len(ordered), chunk):
                batch = ordered[offset:offset + chunk]
                marks = ",".join("?" for _ in batch)
                rows = self.db.query(
                    "SELECT " + anchor_col + " AS anchor, " + neighbor_col + " AS neighbor "
                    "FROM record_deps WHERE " + anchor_col + " IN (" + marks + ")",
                    tuple(batch))
                for row in rows:
                    found.setdefault(row["anchor"], set()).add(row["neighbor"])
            return found

        def ledger_walk(direction):
            depth_of = {uid: 0 for uid in gated_seeds}
            parent_of = {uid: None for uid in gated_seeds}
            frontier = list(gated_seeds)
            depth_reached, depth_truncated, cap_truncated = 0, False, False
            depth = 0
            while frontier and depth < max_depth:
                depth += 1
                neighbors = dep_neighbors(direction, frontier)
                next_frontier = []
                for uid in sorted(frontier):
                    for nxt in sorted(neighbors.get(uid, ())):
                        if nxt in depth_of:
                            continue
                        if len(depth_of) >= len(gated_seeds) + limit:
                            cap_truncated = True
                            continue
                        if not ledger_active_visible(nxt):
                            continue
                        depth_of[nxt] = depth
                        parent_of[nxt] = uid
                        visible_ledger[nxt] = ledger_by_uid[nxt]
                        next_frontier.append(nxt)
                if next_frontier:
                    depth_reached = depth
                frontier = next_frontier
            if frontier and depth >= max_depth:
                pending = dep_neighbors(direction, frontier)
                for uid in frontier:
                    if any(ledger_active_visible(nxt) and nxt not in depth_of
                           for nxt in pending.get(uid, ())):
                        depth_truncated = True
                        break
            return depth_of, parent_of, depth_reached, depth_truncated, cap_truncated

        ledger_up = ledger_walk("parent")
        ledger_down = ledger_walk("child")
        ledger_depth_truncated = ledger_up[3] or ledger_down[3]
        ledger_cap_truncated = (ledger_seed_truncated or ledger_up[4] or ledger_down[4])

        # ---- active Canon INIT cards matched to graph identity ----
        card_identity = set(seed_entity_uids)
        for entity in entities.values():
            card_identity.add(entity["entity_uid"])
            card_identity.add(entity["normalized_name"])
        card_identity.update(actor_values)
        all_cards, seen_cards = [], set()
        card_chunk = self._impact_chunk_size(1)
        identity_list = sorted(card_identity)
        for offset in range(0, len(identity_list), card_chunk):
            batch = identity_list[offset:offset + card_chunk]
            marks = ",".join("?" for _ in batch)
            rows = self.db.query(
                "SELECT card_uid,card_type,entity_id,content_hash,lifecycle_state "
                "FROM init_cards WHERE branch_uid=? AND lifecycle_state='active' "
                "AND entity_id IN (" + marks + ") "
                "ORDER BY card_type,entity_id,card_uid", (branch_uid, *batch))
            for row in rows:
                if row["card_uid"] not in seen_cards:
                    seen_cards.add(row["card_uid"])
                    all_cards.append(dict(row))
        canon_truncated = len(all_cards) > limit
        canon_cards = all_cards[:limit]

        # ---- explainable paths ----
        def walk_entries(walk, domain):
            depth_of, parent_of = walk[0], walk[1]
            entries = []
            for uid, depth in sorted(depth_of.items()):
                if depth == 0:
                    continue
                chain, cur = [], uid
                while cur is not None:
                    chain.append(domain + ":" + cur)
                    cur = parent_of.get(cur)
                entries.append({"id": uid, "domain": domain, "depth": depth,
                                "path": list(reversed(chain))})
            return entries

        upstream_prerequisites = (walk_entries(up_walk, "scene")
                                  + walk_entries(ledger_up, "ledger"))
        downstream_affected = (walk_entries(down_walk, "scene")
                               + walk_entries(ledger_down, "ledger"))

        # ---- edges over visible nodes only ----
        edges = []
        seen_edge = set()

        def add_edge(source, target, kind):
            if source == target:
                return
            key = (source, target, kind)
            if key not in seen_edge:
                seen_edge.add(key)
                edges.append({"source": source, "target": target, "kind": kind})

        for source, target, kind in tc["prerequisite_edges"]:
            if source in graph_scene_set and target in graph_scene_set:
                add_edge("scene:" + source, "scene:" + target, kind)
        for scene_uid in graph_scene_uids:
            for event_id in sorted(tc["scene_events"].get(scene_uid, set())):
                if event_id in visible_events:
                    add_edge("scene:" + scene_uid, "event:" + event_id,
                            "scene_event_reference")
            for _character, fact in sorted(tc["scene_facts"].get(scene_uid, set())):
                if fact in visible_ledger:
                    add_edge("scene:" + scene_uid, "ledger:" + fact,
                            "scene_fact_reference")
        for event_uid in sorted(visible_events):
            for entity_uid in sorted(resolved_event_entities.get(event_uid, set())):
                add_edge("event:" + event_uid, "entity:" + entity_uid, "event_actor")
        for walk, up_direction in ((ledger_up, True), (ledger_down, False)):
            depth_of, parent_of = walk[0], walk[1]
            for uid, depth in depth_of.items():
                anchor = parent_of.get(uid)
                if depth and anchor:
                    if up_direction:
                        add_edge("ledger:" + uid, "ledger:" + anchor, "ledger_dep")
                    else:
                        add_edge("ledger:" + anchor, "ledger:" + uid, "ledger_dep")
        for uid in sorted(visible_ledger):
            rec = visible_ledger[uid]
            if rec.get("entity_uid") and rec["entity_uid"] in entities:
                add_edge("ledger:" + uid, "entity:" + rec["entity_uid"], "ledger_entity")
            if rec.get("ref_event_uid") and rec["ref_event_uid"] in visible_events:
                add_edge("ledger:" + uid, "event:" + rec["ref_event_uid"],
                         "ledger_ref_event")
        for card in canon_cards:
            target_entity = None
            if card["entity_id"] in entities:
                target_entity = card["entity_id"]
            else:
                for entity in sorted(entities.values()):
                    if entity["normalized_name"] == card["entity_id"]:
                        target_entity = entity["entity_uid"]
                        break
            if target_entity:
                add_edge("card:" + card["card_uid"], "entity:" + target_entity,
                         "canon_card_entity")

        # ---- stale / unknown explicit references ----
        stale_refs = []
        for event_id in explicit_event_ids:
            if event_id in visible_events or event_id in hidden_event_uids:
                continue
            stale_refs.append({"domain": "event", "id": event_id,
                               "status": "event_missing_or_inactive"})
        if pov is None:
            # Author-mode only: a missing declared fact cannot be probed from a
            # POV response without turning the preview into an existence
            # oracle for ACL-hidden records.
            for fact in sorted(fact_ids):
                if fact not in ledger_by_uid:
                    stale_refs.append({"domain": "ledger", "id": fact,
                                       "status": "declared_fact_record_missing_or_inactive"})
        stale_refs.sort(key=lambda item: (item["domain"], item["id"]))

        # ---- node assembly ----
        scene_role = {}
        for uid in graph_scene_uids:
            if uid in target_uid_set:
                scene_role[uid] = "target"
            elif up_walk[0].get(uid):
                scene_role[uid] = "upstream_prerequisite"
            elif down_walk[0].get(uid):
                scene_role[uid] = "downstream_dependent"
            else:
                scene_role[uid] = "affected"
        nodes = {
            "scenes": [self._impact_scene_summary(scene_by_uid[uid], scene_role[uid])
                       for uid in graph_scene_uids],
            "events": [self._impact_event_summary(visible_events[uid])
                       for uid in sorted(visible_events)],
            "ledger_records": [self._impact_ledger_summary(visible_ledger[uid])
                               for uid in sorted(visible_ledger)],
            "canon_cards": canon_cards,
            "entities": [{"entity_uid": entities[uid]["entity_uid"],
                          "entity_type": entities[uid]["entity_type"],
                          "normalized_name": entities[uid]["normalized_name"]}
                         for uid in sorted(entities)],
        }

        truncated = {
            "scenes": bool(scene_depth_truncated or scene_cap_truncated),
            "events": events_truncated,
            "ledger": bool(ledger_depth_truncated or ledger_cap_truncated),
            "canon": canon_truncated,
        }
        truncated["any"] = any(truncated.values())
        limit_reached = bool(scene_cap_truncated or events_truncated
                             or ledger_cap_truncated or canon_truncated)
        max_depth_reached = max([up_walk[2], down_walk[2],
                                 ledger_up[2], ledger_down[2], 0])

        graph_data = {
            "nodes": nodes, "edges": edges, "truncated": truncated,
            "limit_reached": limit_reached,
            "max_dependency_depth": max_depth_reached,
            "acl_filtered": acl_state["filtered"],
            "malformed_policy_count": acl_state["malformed_policy"],
            "upstream_prerequisites": upstream_prerequisites,
            "downstream_affected": downstream_affected,
            "actor_resolution": actor_resolution,
            "applied_author_resolutions": applied_author_resolutions,
            "stale_actor_resolutions": stale_actor_resolutions,
            "stale_or_unknown_references": stale_refs,
        }
        omitted_scene_uids = {uid for uid in affected_uids
                              if uid not in graph_scene_set and uid not in target_uid_set}
        internal = {
            "norm": norm,
            "scene_by_uid": scene_by_uid,
            "scene_order": scene_order,
            "graph_scene_uids": graph_scene_uids,
            "target_uid_set": target_uid_set,
            "affected_uids": affected_uids,
            "visible_events": visible_events,
            "visible_ledger": visible_ledger,
            "canon_cards": canon_cards,
            "entities": entities,
            "hidden_event_uids": hidden_event_uids,
            "hidden_ledger_uids": hidden_ledger_uids,
            "omitted_scene_uids": omitted_scene_uids,
        }
        return graph_data, internal

    def _impact_scrub_continuity(self, continuity, internal):
        """Generic POV omission: drop items/findings that reference hidden ids."""
        hidden_tokens = sorted({
            token for token in (internal["hidden_event_uids"]
                               | internal["hidden_ledger_uids"]
                               | internal["omitted_scene_uids"])
            if isinstance(token, str) and token})
        omitted = internal["omitted_scene_uids"]
        scrubbed = []
        for item in continuity:
            if item["scene_uid"] in omitted:
                continue
            findings = []
            for finding in item["findings"]:
                text = json.dumps(finding, ensure_ascii=False, default=str)
                if any(token in text for token in hidden_tokens):
                    continue
                findings.append(finding)
            scrubbed.append({**item, "finding_count": len(findings),
                             "findings": findings})
        return scrubbed

    # ---------- Impact Context Pack ----------
    def _build_impact_context_pack_impl(self, impact, internal, norm, *, budget,
                                        tokenizer):
        """Bounded, policy-filtered, read-only pack over the impact snapshot.

        Filtering happens before the budget: ACL/Source Policy per source,
        then deterministic layer order (I1..I4), then the token budget.  POV
        responses omit policy-denied sources generically (no id, no reason,
        no count); author-mode responses may name dropped ids with reasons.
        ``reveal_condition`` is never evaluated: restricted knowledge fails
        closed unless the selected POV is explicitly present in ``known_by``.
        """
        branch_uid = norm["branch_uid"]
        pov = norm["pov_char"]
        scene_by_uid = internal["scene_by_uid"]
        scene_order = internal["scene_order"]
        graph_scene_uids = internal["graph_scene_uids"]
        acl_filtered = bool(impact["acl_filtered"])
        dropped = []
        candidates = []

        def add_candidate(layer, order_key, rec_type, field_path, now_value,
                          source_id, reason):
            block = {"rec_type": rec_type, "field_path": field_path,
                     "branch_uid": branch_uid, "scope": "mutable",
                     "assertion_status": "active", "now_value": now_value}
            candidates.append((layer, order_key, block, source_id, reason))

        # I1 - accepted scene fragments, gated by Source Policy.
        for position, scene_uid in enumerate(scene_order):
            if scene_uid not in graph_scene_uids:
                continue
            draft = self._impact_scene_accepted_draft(branch_uid, scene_uid)
            if draft is None:
                continue
            if pov is None:
                policies = self.db.query(
                    "SELECT visibility,epistemic_role FROM writing_source_policies "
                    "WHERE branch_uid=? AND source_kind='scene_draft' AND source_uid=?",
                    (branch_uid, draft["draft_uid"]))
                if policies:
                    role = policies[0]["epistemic_role"]
                    if (policies[0]["visibility"] == "author_only"
                            or role == "author_knowledge"):
                        dropped.append({"source_id": draft["draft_uid"],
                                        "layer": "I1_scene_fragment",
                                        "reason": "author_only_source_policy"})
                        continue
                    if role in ("character_belief", "rumor"):
                        dropped.append({"source_id": draft["draft_uid"],
                                        "layer": "I1_scene_fragment",
                                        "reason": "pov_required_for_restricted_source"})
                        continue
                reason = "accepted_scene_fragment_author_mode"
            else:
                allowed, why, _row = self._impact_source_policy_state(
                    branch_uid, "scene_draft", draft["draft_uid"], norm)
                if not allowed:
                    acl_filtered = True
                    continue
                reason = why
            add_candidate("I1_scene_fragment", position, "scene_fragment",
                          "scene:" + scene_uid, draft["content"],
                          draft["draft_uid"], reason)

        # I2 - Ledger records (ACL pre-filtered; restricted knowledge fails
        # closed without explicit POV membership in known_by).
        for record_uid in sorted(internal["visible_ledger"]):
            rec = internal["visible_ledger"][record_uid]
            if pov is None:
                if (rec.get("visibility") == "author_only"
                        or rec.get("epistemic_role") == "author_knowledge"):
                    # Author-only material is never eligible for generation
                    # context, even when the narration mode is omniscient.
                    dropped.append({"source_id": record_uid,
                                    "layer": "I2_ledger_record",
                                    "reason": "author_only_record"})
                    continue
                valid, why = self._impact_acl_policy_state(rec)
                if not valid:
                    dropped.append({"source_id": record_uid,
                                    "layer": "I2_ledger_record",
                                    "reason": "malformed_acl_metadata_" + why})
                    continue
            if rec.get("rec_type") in RESTRICTED_KNOWLEDGE_TYPES:
                valid_known, known = self._impact_known_by_strict(rec.get("known_by"))
                if pov is None:
                    dropped.append({"source_id": record_uid,
                                    "layer": "I2_ledger_record",
                                    "reason": "pov_required_for_restricted_knowledge"})
                    continue
                if not valid_known or pov not in known:
                    acl_filtered = True
                    continue
                reason = "restricted_knowledge_known_by_pov"
            else:
                reason = "acl_approved_ledger_record"
            add_candidate("I2_ledger_record", record_uid,
                          rec.get("rec_type") or "ledger",
                          rec.get("field_path") or record_uid,
                          rec.get("now_value"), record_uid, reason)

        # I3 - active Canon INIT cards only (never drafts or pending proposals).
        for position, card in enumerate(internal["canon_cards"]):
            rows = self.db.query(
                "SELECT payload FROM init_cards WHERE branch_uid=? AND card_uid=? "
                "AND lifecycle_state='active'", (branch_uid, card["card_uid"]))
            if not rows:
                continue
            try:
                fields = json.loads(rows[0]["payload"])
            except (TypeError, ValueError):
                fields = None
            if not isinstance(fields, dict):
                dropped.append({"source_id": card["card_uid"], "layer": "I3_canon_card",
                                "reason": "invalid_card_payload"})
                continue
            if (pov is not None and self.acl.pov_mode != "omniscient"
                    and card["card_type"] == "character"):
                identity_values = {str(card.get("entity_id") or ""),
                                   str(fields.get("id") or ""),
                                   str(fields.get("identity") or "")}
                if pov not in identity_values:
                    fields = self._strip_non_pov_private_fields(fields)
            add_candidate("I3_canon_card", (position, card["card_uid"]), "init",
                          "%s:%s" % (card["card_type"], card["entity_id"]),
                          json.dumps(fields, ensure_ascii=False, sort_keys=True),
                          card["card_uid"], "active_canon_init_card")

        # I4 - POV-visible events.
        for event_uid in sorted(internal["visible_events"]):
            event = internal["visible_events"][event_uid]
            summary = self._impact_event_summary(event)
            seq = event.get("seq")
            add_candidate("I4_event", (seq is None, seq if seq is not None else 0, event_uid),
                          "event", "E%s" % (seq if seq is not None else event_uid),
                          json.dumps(summary, ensure_ascii=False, sort_keys=True),
                          event_uid, "pov_visible_explicit_event")

        layer_rank = {name: index for index, name in enumerate(IMPACT_CONTEXT_LAYERS)}
        ordered = sorted(candidates, key=lambda item: (layer_rank[item[0]], item[1]))
        blocks, source_map, kept_tokens = [], [], 0
        budget_truncated = False
        for layer, _order, block, source_id, reason in ordered:
            cost = self._token_cost(block, tokenizer)
            if kept_tokens + cost > budget:
                budget_truncated = True
                dropped.append({"source_id": source_id, "layer": layer,
                                "reason": "budget_exhausted"})
                continue
            block = dict(block)
            block["_layer"] = layer
            blocks.append(block)
            source_map.append({"source_id": source_id, "layer": layer,
                               "reason": reason, "token_cost": cost})
            kept_tokens += cost
        layer_counts = {}
        for block in blocks:
            layer_counts[block["_layer"]] = layer_counts.get(block["_layer"], 0) + 1
        return {
            "branch_uid": branch_uid,
            "target_type": norm["target_type"],
            "target_uid": norm["target_uid"],
            "scope": impact["scope"],
            "state_version": impact["state_version"],
            "preview_digest": impact["preview_digest"],
            "pov_mode": self.acl.pov_mode,
            "pov_char": pov,
            "participants": list(norm["participants"]),
            "acl_filtered": bool(acl_filtered),
            "read_only": True, "mutates_manuscript": False, "mutates_canon": False,
            "model_called": False,
            "budget": budget, "est_tokens": kept_tokens,
            "truncated": {"token_budget_exhausted": budget_truncated,
                          "graph_truncated": impact["truncated"]},
            "blocks": blocks, "layers": layer_counts,
            "source_map": source_map, "dropped_sources": dropped,
            "accepted_canon_only": True,
            "knowledge_contract": (
                "reveal_condition_stored_not_evaluated; restricted knowledge "
                "requires explicit POV membership in known_by"),
            "impact_graph_contract": IMPACT_GRAPH_CONTRACT,
        }
