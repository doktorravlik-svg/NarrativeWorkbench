"""Impact context pack / scrub helpers (extracted from impact_graph.py)."""
from .common import *

IMPACT_GRAPH_CONTRACT = (
    "explicit-refs-only; no ledger.links inference; no natural-language inference"
)
IMPACT_CONTEXT_LAYERS = (
    "I1_scene_fragment", "I2_ledger_record", "I3_canon_card", "I4_event",
)


class ImpactGraphPackMixin:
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
