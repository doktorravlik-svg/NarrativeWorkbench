"""Impact graph visibility/ACL/continuity-graph helper methods (extracted from impact_graph.py)."""
from .common import *


class ImpactGraphVisibilityMixin:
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

