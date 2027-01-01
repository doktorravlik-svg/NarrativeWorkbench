"""Ledger author-only purge/listing methods (extracted from ledger.py)."""
from .common import *


class LedgerPurgeMixin:
    def _author_only_purge_blockers(self, record, record_uid):
        """Structured blockers for an author-only Ledger purge (no record content)."""
        blockers = []
        if record["visibility"] != "author_only" and record["epistemic_role"] != "author_knowledge":
            blockers.append({"code": "not_author_only", "count": 1})
        deps = self.db.query(
            "SELECT 1 FROM record_deps WHERE parent_record_uid=? OR child_record_uid=?",
            (record_uid,record_uid))
        audits = self.db.query(
            "SELECT 1 FROM record_dep_audit WHERE parent_record_uid=? OR child_record_uid=?",
            (record_uid,record_uid))
        if deps:
            blockers.append({"code": "record_dependencies", "count": len(deps)})
        if audits:
            blockers.append({"code": "record_dependency_audit", "count": len(audits)})
        return blockers

    def list_ledger_records(self, branch_uid, lifecycle_state="active", limit=200):
        """Read-only list of Ledger rows for policy inspection/editing."""
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if lifecycle_state not in ("active", "tombstoned", "superseded", "retracted"):
            raise StorageError("lifecycle_state must be active, tombstoned, superseded or retracted")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1 or limit > 1000:
            raise StorageError("limit must be an integer between 1 and 1000")
        if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
            raise NotFoundError("unknown branch " + str(branch_uid))
        rows = self.db.query(
            "SELECT l.record_uid,l.idempotency_key,l.rec_type,l.field_path,l.scope,"
            "l.ref_event_uid,e.seq AS ref_seq,l.was_value,l.now_value,l.cause,"
            "l.when_day,l.when_clock,l.certainty,l.assertion_status,l.lifecycle_state,"
            "l.known_by,l.links,l.source,l.reveal_condition,l.visibility,l.epistemic_role,"
            "l.record_version,l.source_message_uid,l.source_swipe_uid,l.source_revision,"
            "l.source_state_version,l.content_hash "
            "FROM ledger l LEFT JOIN events e ON e.event_uid=l.ref_event_uid "
            "WHERE l.branch_uid=? AND l.lifecycle_state=? "
            "ORDER BY l.rec_type,l.field_path,l.record_version DESC,l.record_uid LIMIT ?",
            (branch_uid, lifecycle_state, limit))
        out = []
        for row in rows:
            item = dict(row)
            entity_id = parse_ledger_entity_id(item.get("idempotency_key"))
            if entity_id is None:
                entity_id = ""
            item["entity_id"] = entity_id
            item["id"] = entity_id
            item["type"] = item.get("rec_type")
            item["field"] = item.get("field_path")
            item["ref"] = "E%d" % item["ref_seq"] if item.get("ref_seq") is not None else None
            when_day = item.get("when_day")
            when_clock = item.get("when_clock")
            if when_day is not None and when_clock:
                item["when"] = "Day %s, %s" % (when_day, when_clock)
            elif when_day is not None:
                item["when"] = "Day %s" % when_day
            elif when_clock:
                item["when"] = str(when_clock)
            else:
                item["when"] = ""
            item["was"] = item.get("was_value")
            item["now"] = item.get("now_value")
            item["status"] = item.get("assertion_status")
            item["known_by"] = parse_known(item.get("known_by"))
            out.append(item)
        return out

    def preview_author_only_ledger_purge(self, branch_uid, record_uid):
        """Read-only purge eligibility with structured blockers (never record content)."""
        if (not isinstance(branch_uid,str) or not branch_uid.strip()
                or not isinstance(record_uid,str) or not record_uid.strip()):
            raise StorageError("branch_uid and record_uid are required")
        with self.db.read_snapshot():
            branch = self.db.query("SELECT state_version FROM branches WHERE branch_uid=?", (branch_uid,))
            if not branch:
                raise NotFoundError("unknown branch " + str(branch_uid))
            rows = self.db.query(
                "SELECT record_uid,record_version,visibility,epistemic_role,content_hash "
                "FROM ledger WHERE branch_uid=? AND record_uid=?", (branch_uid,record_uid))
            if len(rows) != 1:
                raise NotFoundError("author-only Ledger record not found in branch")
            record = dict(rows[0])
            blockers = self._author_only_purge_blockers(record, record_uid)
            taint = self._summary_taint_state(branch_uid)
            return {"branch_uid":branch_uid,"record_uid":record_uid,
                    "state_version":int(branch[0]["state_version"]),
                    "record_version":int(record["record_version"]),
                    "visibility":record["visibility"],
                    "epistemic_role":record["epistemic_role"],
                    "content_hash":record["content_hash"],
                    "eligible":not blockers,"blockers":blockers,
                    "summary_taint":{"active":bool(taint["active"]),
                                     "generation":int(taint["generation"])}}

    def purge_author_only_ledger_record(self, branch_uid, record_uid, expected_version,
                                        expected_record_version, actor, reason, now=None):
        """Physically purge one author-only Ledger row and taint every branch Summary atomically."""
        if type(expected_version) is not int or expected_version < 0:
            raise StorageError("expected_version must be a nonnegative integer")
        if type(expected_record_version) is not int or expected_record_version < 1:
            raise StorageError("expected_record_version must be a positive integer")
        actor, reason = str(actor or "").strip(), str(reason or "").strip()
        if not actor or not reason:
            raise StorageError("purge actor and reason are required")
        if not isinstance(branch_uid,str) or not branch_uid.strip() or not isinstance(record_uid,str) or not record_uid.strip():
            raise StorageError("branch_uid and record_uid are required")
        now = now_ts() if now is None else int(now)
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed before author-only purge")
            rows = self.db.query("SELECT * FROM ledger WHERE branch_uid=? AND record_uid=?",
                                 (branch_uid,record_uid))
            if len(rows) != 1:
                raise StorageError("author-only Ledger record not found in branch")
            record = dict(rows[0])
            if record["visibility"] != "author_only" and record["epistemic_role"] != "author_knowledge":
                raise StorageError("physical purge is restricted to author-only Ledger records")
            if int(record["record_version"]) != expected_record_version:
                raise VersionConflict("Ledger record version changed before purge")
            blockers = self._author_only_purge_blockers(record, record_uid)
            if blockers:
                raise LedgerPurgeBlocked(blockers)
            cur = self.db.exec(
                "DELETE FROM ledger WHERE branch_uid=? AND record_uid=? AND record_version=?",
                (branch_uid,record_uid,expected_record_version))
            if cur.rowcount != 1:
                raise VersionConflict("Ledger record changed during physical purge")
            taint = self._record_summary_taint_in_transaction(
                branch_uid,expected_version,record_uid,str(record.get("content_hash") or ""),
                actor,reason,now)
            self.db.commit()
            return {"deleted":True,"record_uid":record_uid,"branch_uid":branch_uid,
                    "summary_taint":taint,"state_version":taint["taint_state_version"]}
        except Exception:
            self.db.rollback()
            raise
