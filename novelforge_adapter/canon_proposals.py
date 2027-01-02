"""Explicit, auditable Canon Proposal workflow. Proposals never mutate Canon until apply."""
from .common import *


LEDGER_POLICY_PREFIX = "nf-ledger-policy-target:"


def _encode_ledger_policy_rationale(record_uid, reason=""):
    reason = str(reason or "")
    return LEDGER_POLICY_PREFIX + str(record_uid) + "\n" + reason


def _decode_ledger_policy_target(rationale):
    text = str(rationale or "")
    if not text.startswith(LEDGER_POLICY_PREFIX):
        return None
    first, _sep, _rest = text.partition("\n")
    record_uid = first[len(LEDGER_POLICY_PREFIX):].strip()
    return record_uid or None


class CanonProposalMixin:
    def _proposal_source_draft(self, branch_uid, target_type, target_uid, draft_uid):
        choices = {
            "freeform": ("writing_freeform_drafts", "document_uid"),
            "scene": ("writing_scene_drafts", "scene_uid"),
            "chapter": ("writing_chapter_drafts", "chapter_uid"),
        }
        if target_type not in choices:
            raise StorageError("target_type must be freeform, scene or chapter")
        table, owner_col = choices[target_type]
        rows = self.db.query(
            "SELECT * FROM %s WHERE branch_uid=? AND %s=? AND draft_uid=?" % (table, owner_col),
            (branch_uid, target_uid, draft_uid))
        if not rows:
            raise StorageError("source Candidate does not belong to this branch and manuscript target")
        draft = dict(rows[0])
        if draft.get("status") == "rejected":
            raise StorageError("rejected Candidate cannot produce Canon Proposals")
        if hashlib.sha256(draft["content"].encode("utf-8")).hexdigest() != draft["content_hash"]:
            raise StorageError("source Candidate content hash mismatch")
        return draft

    def create_canon_proposals_from_candidate(self, branch_uid, target_type, target_uid,
                                              draft_uid, expected_version, actor="user",
                                              user_correction=False):
        """Extract validated state blocks from an immutable Candidate into pending proposals."""
        if not isinstance(user_correction, bool):
            raise StorageError("user_correction must be a boolean")
        draft = self._proposal_source_draft(branch_uid, target_type, target_uid, draft_uid)
        metadata = json.loads(draft.get("metadata") or "{}")
        blocks = metadata.get("proposed_state") or []
        if not isinstance(blocks, list):
            raise StorageError("Candidate proposed_state must be an array")
        if not blocks:
            return {"created": [], "skipped": "Candidate contains no proposed Canon records"}
        for record in blocks:
            if not isinstance(record, dict):
                raise StorageError("Candidate proposed_state contains a non-object record")
            verdict, detail = self.validator.validate_update(record, user_correction)
            if verdict != "accept":
                raise StorageError("Candidate contains an invalid Canon record: %s" % detail)
        validated = []
        for index, record in enumerate(blocks):
            validated.append((index, record))
        return self._insert_canon_proposals(
            branch_uid, target_type, target_uid, draft_uid, validated,
            expected_version, actor,
            "Extracted from immutable Candidate version %s" % draft["version_no"])

    def _validate_canon_records(self, records, user_correction=False):
        """Validate a records batch; raise StorageError on the first bad record."""
        if not isinstance(user_correction, bool):
            raise StorageError("user_correction must be a boolean")
        if not isinstance(records, list):
            raise StorageError("Canon records must be an array")
        for record in records:
            if not isinstance(record, dict):
                raise StorageError("Canon records contain a non-object record")
            verdict, detail = self.validator.validate_update(record, user_correction)
            if verdict != "accept":
                raise StorageError("invalid Canon record: %s" % detail)
        return records

    def create_canon_proposals_from_records(self, branch_uid, target_type, target_uid,
                                            draft_uid, records, expected_version,
                                            actor="user", rationale=None, user_correction=False):
        """Create pending Canon Proposals from already-built records (LLM/OOC path).

        ``draft_uid`` (the immutable source Candidate) is required purely as
        provenance: apply re-reads it via _proposal_source_draft(). Nothing is
        written to Canon here; review/apply stay the only way in.
        """
        if not isinstance(user_correction, bool):
            raise StorageError("user_correction must be a boolean")
        self._proposal_source_draft(branch_uid, target_type, target_uid, draft_uid)
        self._validate_canon_records(records, user_correction=user_correction)
        indexed = list(enumerate(records))
        return self._insert_canon_proposals(
            branch_uid, target_type, target_uid, draft_uid, indexed,
            expected_version, actor, rationale or "Extracted by Canon Extractor")

    def _ledger_policy_target_row(self, branch_uid, record_uid):
        rows = self.db.query(
            "SELECT l.record_uid,l.idempotency_key,l.rec_type,l.field_path,l.scope,"
            "l.ref_event_uid,e.seq AS ref_seq,l.was_value,l.now_value,l.cause,"
            "l.when_day,l.when_clock,l.certainty,l.assertion_status,l.lifecycle_state,"
            "l.known_by,l.links,l.source,l.reveal_condition,l.visibility,l.epistemic_role,"
            "l.record_version,l.source_message_uid,l.source_swipe_uid,l.source_revision,"
            "l.source_state_version,l.content_hash "
            "FROM ledger l LEFT JOIN events e ON e.event_uid=l.ref_event_uid "
            "WHERE l.branch_uid=? AND l.record_uid=?",
            (branch_uid, record_uid))
        if not rows:
            raise StorageError("target Ledger record was not found in this branch")
        row = dict(rows[0])
        if row.get("lifecycle_state") != "active":
            raise StorageError("only active Ledger records can be edited via policy proposal")
        key = row.get("idempotency_key") or ""
        parts = key.split("|")
        if len(parts) < 2 or ":" not in parts[1]:
            raise StorageError("target Ledger record identity is malformed")
        row["entity_id"] = parts[1].split(":", 1)[1]
        row["ref"] = "E%d" % row["ref_seq"] if row.get("ref_seq") is not None else None
        return row

    @staticmethod
    def _reconstruct_when(when_day, when_clock):
        if when_day is not None and when_clock:
            return "Day %s, %s" % (when_day, when_clock)
        if when_day is not None:
            return "Day %s" % when_day
        if when_clock:
            return str(when_clock)
        return "unknown"

    def _ledger_policy_record_from_row(self, row, visibility, epistemic_role, known_by):
        record = {
            "type": row["rec_type"],
            "id": row["entity_id"],
            "field": row["field_path"],
            "scope": row["scope"],
            "ref": row["ref"],
            "was": row["was_value"],
            "now": row["now_value"],
            "cause": row["cause"],
            "when": self._reconstruct_when(row.get("when_day"), row.get("when_clock")),
            "certainty": row["certainty"],
            "status": row["assertion_status"],
            "visibility": visibility,
            "epistemic_role": epistemic_role,
        }
        if row.get("source"):
            record["source"] = row["source"]
        if row.get("reveal_condition"):
            record["reveal_condition"] = row["reveal_condition"]
        links = parse_known(row.get("links"))
        if links:
            record["links"] = links
        if known_by:
            record["known_by"] = list(known_by)
        elif row["rec_type"] in RESTRICTED_KNOWLEDGE_TYPES:
            existing = parse_known(row.get("known_by"))
            if existing:
                record["known_by"] = existing
        return record

    def create_ledger_policy_proposal(self, branch_uid, target_type, target_uid,
                                      draft_uid, target_record_uid, visibility,
                                      epistemic_role, expected_version,
                                      known_by=None, actor="user", rationale="",
                                      user_correction=False):
        """Propose a policy change to an existing Ledger row (no direct write)."""
        if not isinstance(user_correction, bool):
            raise StorageError("user_correction must be a boolean")
        if not isinstance(target_record_uid, str) or not target_record_uid.strip():
            raise StorageError("target_record_uid is required")
        if not isinstance(visibility, str) or not visibility:
            raise StorageError("visibility is required")
        if not isinstance(epistemic_role, str) or not epistemic_role:
            raise StorageError("epistemic_role is required")
        if known_by is None:
            known_by = []
        if not isinstance(known_by, list) or not all(isinstance(x, str) and x.strip() for x in known_by):
            raise StorageError("known_by must be an array of non-empty strings")
        self._proposal_source_draft(branch_uid, target_type, target_uid, draft_uid)
        target = self._ledger_policy_target_row(branch_uid, target_record_uid.strip())
        proposed = self._ledger_policy_record_from_row(target, visibility, epistemic_role, known_by)
        self._validate_canon_records([proposed], user_correction=user_correction)
        reason = str(rationale or "").strip()
        encoded = _encode_ledger_policy_rationale(target_record_uid.strip(), reason)
        indexed = [(0, proposed)]
        return self._insert_canon_proposals(
            branch_uid, target_type, target_uid, draft_uid, indexed,
            expected_version, actor, encoded)

    def _insert_canon_proposals(self, branch_uid, target_type, target_uid, draft_uid,
                                indexed_records, expected_version, actor, rationale, transaction_open=False):
        """Shared insertion core; compat wrapper (transaction_open kept for callers)."""
        if transaction_open:
            return self._insert_canon_proposals_in_current_tx(
                branch_uid, target_type, target_uid, draft_uid,
                indexed_records, expected_version, actor, rationale)
        self.db.begin()
        try:
            result = self._insert_canon_proposals_in_current_tx(
                branch_uid, target_type, target_uid, draft_uid,
                indexed_records, expected_version, actor, rationale)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def _insert_canon_proposals_in_current_tx(self, branch_uid, target_type, target_uid, draft_uid,
                                indexed_records, expected_version, actor, rationale):
        """Insert Canon Proposals inside an already-open transaction."""
        if self.get_state_version(branch_uid) != expected_version:
            raise VersionConflict("branch state changed")
        created = []
        new_count = 0
        for index, record in indexed_records:
            proposal_uid = "cprop-" + uuid.uuid4().hex
            record_json = json.dumps(record, ensure_ascii=False, sort_keys=True)
            source_hash = sha256({"draft": draft_uid, "index": index, "record": record})
            duplicate = self.db.query(
                "SELECT proposal_uid FROM writing_canon_proposals WHERE branch_uid=? "
                "AND source_draft_uid=? AND source_hash=?", (branch_uid, draft_uid, source_hash))
            if duplicate:
                created.append(duplicate[0]["proposal_uid"])
                continue
            self.db.exec(
                "INSERT INTO writing_canon_proposals "
                "(proposal_uid,branch_uid,target_type,target_uid,source_draft_uid,source_hash,"
                "proposed_record,rationale,status,created_by,created_at) "
                "VALUES (?,?,?,?,?,?,?,?, 'pending',?,?)",
                (proposal_uid, branch_uid, target_type, target_uid, draft_uid, source_hash,
                 record_json, rationale, actor, now_ts()))
            self._canon_proposal_audit(proposal_uid, branch_uid, "created", actor, "")
            created.append(proposal_uid)
            new_count += 1
        if new_count and self.db.exec("UPDATE branches SET state_version=state_version+1 "
                        "WHERE branch_uid=? AND state_version=?",
                        (branch_uid, expected_version)).rowcount != 1:
            raise VersionConflict("branch state changed while creating Canon Proposals")
        return {"created": created, "count": new_count, "existing": len(created) - new_count}

    def _canon_proposal_audit(self, proposal_uid, branch_uid, action, actor, reason):
        self.db.exec(
            "INSERT INTO writing_canon_proposal_audit "
            "(audit_uid,proposal_uid,branch_uid,action,actor,reason,created_at) VALUES (?,?,?,?,?,?,?)",
            ("cpaudit-" + uuid.uuid4().hex, proposal_uid, branch_uid, action, actor, reason, now_ts()))

    def list_canon_proposals(self, branch_uid, status=None, target_type=None, target_uid=None):
        clauses, params = ["branch_uid=?"], [branch_uid]
        if status:
            if status not in ("pending", "approved", "rejected", "applied"):
                raise StorageError("invalid Canon Proposal status filter")
            clauses.append("status=?"); params.append(status)
        if target_type:
            clauses.append("target_type=?"); params.append(target_type)
        if target_uid:
            clauses.append("target_uid=?"); params.append(target_uid)
        rows = self.db.query("SELECT * FROM writing_canon_proposals WHERE " +
                             " AND ".join(clauses) + " ORDER BY created_at,proposal_uid", tuple(params))
        result = []
        for row in rows:
            item = dict(row)
            item["proposed_record"] = json.loads(item["proposed_record"])
            result.append(item)
        return result

    def review_canon_proposal(self, branch_uid, proposal_uid, decision, expected_version,
                              reason="", actor="user"):
        if decision not in ("approved", "rejected"):
            raise StorageError("decision must be approved or rejected")
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            rows = self.db.query("SELECT * FROM writing_canon_proposals "
                                 "WHERE branch_uid=? AND proposal_uid=?", (branch_uid, proposal_uid))
            if not rows or rows[0]["status"] != "pending":
                raise StorageError("only pending Canon Proposals can be reviewed")
            self.db.exec(
                "UPDATE writing_canon_proposals SET status=?,reviewed_by=?,review_reason=?,reviewed_at=? "
                "WHERE proposal_uid=? AND branch_uid=? AND status='pending'",
                (decision, actor, reason, now_ts(), proposal_uid, branch_uid))
            self._canon_proposal_audit(proposal_uid, branch_uid, decision, actor, reason)
            if self.db.exec("UPDATE branches SET state_version=state_version+1 "
                            "WHERE branch_uid=? AND state_version=?",
                            (branch_uid, expected_version)).rowcount != 1:
                raise VersionConflict("branch state changed while reviewing Canon Proposal")
            result = dict(self.db.query("SELECT * FROM writing_canon_proposals WHERE proposal_uid=?",
                                        (proposal_uid,))[0])
            result["proposed_record"] = json.loads(result["proposed_record"])
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def apply_canon_proposal(self, branch_uid, proposal_uid, expected_version,
                             reason="", actor="user", user_correction=False):
        """Apply an approved proposal atomically with its Canon Ledger mutation.

        The Ledger commit and proposal status/audit transition share one
        BEGIN IMMEDIATE transaction. A failed finalization therefore rolls
        back both the Ledger mutation and the branch version increment.
        """
        if not isinstance(user_correction, bool):
            raise StorageError("user_correction must be a boolean")
        rows = self.db.query("SELECT * FROM writing_canon_proposals "
                             "WHERE branch_uid=? AND proposal_uid=?", (branch_uid, proposal_uid))
        if self.get_state_version(branch_uid) != expected_version:
            raise VersionConflict("branch state changed")
        if not rows or rows[0]["status"] != "approved":
            raise StorageError("only approved Canon Proposals can be applied")
        proposal = dict(rows[0])
        # The proposal and version reads are separate. A concurrent apply
        # may commit between them; commit() still performs the authoritative
        # version check under BEGIN IMMEDIATE.
        if self.get_state_version(branch_uid) != expected_version:
            raise VersionConflict("branch state changed")
        record = json.loads(proposal["proposed_record"])
        verdict, detail = self.validator.validate_update(record, user_correction)
        if verdict != "accept":
            raise StorageError("Canon Proposal no longer validates: %s" % detail)
        draft = self._proposal_source_draft(branch_uid, proposal["target_type"],
                                            proposal["target_uid"], proposal["source_draft_uid"])
        target_record_uid = _decode_ledger_policy_target(proposal.get("rationale"))
        if target_record_uid:
            return self._apply_ledger_policy_proposal(
                branch_uid, proposal, record, target_record_uid,
                expected_version, reason=reason, actor=actor)

        source_message_uid = draft.get("source_message_uid")
        source_swipe_uid = draft.get("source_swipe_uid")
        source_revision = draft.get("source_revision") or 1
        applied = {}

        def finalize_proposal():
            # Called by LedgerMixin.commit() while its write transaction is open.
            event_uid = self.resolve_ref(branch_uid, record["ref"])
            idempotency = "|".join([
                branch_uid, record["type"] + ":" + record["id"], record["field"],
                record["ref"], source_swipe_uid or ""])
            if source_revision != 1:
                idempotency += "|r%d" % source_revision
            ledger = self.db.query(
                "SELECT record_uid FROM ledger WHERE branch_uid=? AND idempotency_key=?",
                (branch_uid, idempotency))
            if not ledger:
                # A deduplicated/noop commit can resolve by canonical content identity.
                ledger = self.db.query(
                    "SELECT record_uid FROM ledger WHERE branch_uid=? AND rec_type=? "
                    "AND field_path=? AND ref_event_uid=? AND now_value=? "
                    "AND lifecycle_state='active' ORDER BY record_version DESC LIMIT 1",
                    (branch_uid, record["type"], record["field"], event_uid, record["now"]))
            if not ledger:
                raise StorageError("Canon commit completed without a resolvable Ledger record")

            cur = self.db.exec(
                "UPDATE writing_canon_proposals SET status='applied',applied_record_uid=?,"
                "applied_at=?,review_reason=CASE WHEN review_reason='' THEN ? ELSE review_reason END "
                "WHERE proposal_uid=? AND branch_uid=? AND status='approved'",
                (ledger[0]["record_uid"], now_ts(), reason, proposal_uid, branch_uid))
            if cur.rowcount != 1:
                raise VersionConflict("Canon Proposal was concurrently changed")
            self._canon_proposal_audit(proposal_uid, branch_uid, "applied", actor, reason)
            applied["record_uid"] = ledger[0]["record_uid"]

        result = self.commit(
            branch_uid, [record], source_message_uid, source_swipe_uid,
            expected_version, source_revision=source_revision,
            user_correction=user_correction,
            _finalize=finalize_proposal)
        if result not in ("committed", "noop"):
            raise StorageError("Canon ledger commit did not complete: %s" % result)
        if not applied.get("record_uid"):
            raise StorageError("Canon Proposal finalization did not resolve its Ledger record")
        return {"status": "applied", "proposal_uid": proposal_uid,
                "record_uid": applied["record_uid"], "ledger_result": result}

    def _apply_ledger_policy_proposal(self, branch_uid, proposal, record, target_record_uid,
                                      expected_version, reason="", actor="user"):
        """Atomically apply a policy-only update to an existing Ledger row."""
        proposal_uid = proposal["proposal_uid"]
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            rows = self.db.query("SELECT * FROM writing_canon_proposals "
                                 "WHERE branch_uid=? AND proposal_uid=?",
                                 (branch_uid, proposal_uid))
            if not rows or rows[0]["status"] != "approved":
                raise VersionConflict("Canon Proposal was concurrently changed")
            target = self._ledger_policy_target_row(branch_uid, target_record_uid)
            # Safety: the proposed record must describe the same logical fact.
            if (record.get("type") != target["rec_type"]
                    or record.get("id") != target["entity_id"]
                    or record.get("field") != target["field_path"]
                    or record.get("ref") != target["ref"]):
                raise StorageError("Canon Proposal target does not match the current Ledger record")
            new_visibility = record.get("visibility", "character")
            new_epistemic_role = record.get("epistemic_role", "unspecified")
            if "known_by" in record:
                new_known_by_list = parse_known(record.get("known_by"))
            else:
                new_known_by_list = parse_known(target.get("known_by"))
            if target["rec_type"] in RESTRICTED_KNOWLEDGE_TYPES:
                new_known_by = dump_known(new_known_by_list)
            else:
                new_known_by = dump_known(new_known_by_list) if new_known_by_list else (target.get("known_by") or "")
            effective = self._ledger_policy_record_from_row(
                target, new_visibility, new_epistemic_role, new_known_by_list)
            # Preserve optional fields exactly as proposed when present.
            if record.get("source"):
                effective["source"] = record["source"]
            elif target.get("source"):
                effective["source"] = target["source"]
            if record.get("reveal_condition"):
                effective["reveal_condition"] = record["reveal_condition"]
            elif target.get("reveal_condition"):
                effective["reveal_condition"] = target["reveal_condition"]
            if record.get("links"):
                effective["links"] = record["links"]
            elif parse_known(target.get("links")):
                effective["links"] = parse_known(target.get("links"))
            new_hash = sha256(effective)
            cur = self.db.exec(
                "UPDATE ledger SET visibility=?, epistemic_role=?, known_by=?, content_hash=?, "
                "record_version=record_version+1 "
                "WHERE branch_uid=? AND record_uid=? AND record_version=? AND lifecycle_state='active'",
                (new_visibility, new_epistemic_role, new_known_by, new_hash,
                 branch_uid, target_record_uid, int(target["record_version"])))
            if cur.rowcount != 1:
                raise VersionConflict("Ledger record changed before policy apply")
            # Read-back verification.
            check = self.db.query(
                "SELECT record_uid,record_version,visibility,epistemic_role,known_by,content_hash "
                "FROM ledger WHERE branch_uid=? AND record_uid=?",
                (branch_uid, target_record_uid))
            if (len(check) != 1
                    or check[0]["visibility"] != new_visibility
                    or check[0]["epistemic_role"] != new_epistemic_role
                    or check[0]["known_by"] != new_known_by
                    or check[0]["content_hash"] != new_hash
                    or int(check[0]["record_version"]) != int(target["record_version"]) + 1):
                raise StorageError("Ledger policy apply read-back verification failed")
            cur = self.db.exec(
                "UPDATE writing_canon_proposals SET status='applied',applied_record_uid=?,"
                "applied_at=?,review_reason=CASE WHEN review_reason='' THEN ? ELSE review_reason END "
                "WHERE proposal_uid=? AND branch_uid=? AND status='approved'",
                (target_record_uid, now_ts(), reason, proposal_uid, branch_uid))
            if cur.rowcount != 1:
                raise VersionConflict("Canon Proposal was concurrently changed")
            self._canon_proposal_audit(proposal_uid, branch_uid, "applied", actor, reason)
            cur = self.db.exec(
                "UPDATE branches SET state_version=state_version+1 WHERE branch_uid=? AND state_version=?",
                (branch_uid, expected_version))
            if cur.rowcount != 1:
                raise VersionConflict("branch state changed while applying Canon Proposal")
            self.db.commit()
            return {"status": "applied", "proposal_uid": proposal_uid,
                    "record_uid": target_record_uid, "ledger_result": "policy_updated"}
        except Exception:
            self.db.rollback()
            raise
