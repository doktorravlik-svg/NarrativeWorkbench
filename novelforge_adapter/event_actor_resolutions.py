"""Explicit author resolutions for ambiguous Event actor references (Schema 0.2.9).

Resolutions are pinned to a digest of the resolved Event row; a changed,
missing or inactive Event makes the stored decision stale instead of silently
applying it. Every write is CAS-fenced by the branch state version and recorded
in the append-only ``event_actor_resolution_audit`` table.
"""
from .common import *


def event_actor_source_digest(row):
    """Canonical digest binding a resolution to one exact Event revision."""
    payload = json.dumps([
        row["branch_uid"], row["event_uid"], int(row["seq"]),
        row["actors"] or "", row["action"] or "", row["outcome"] or "",
        row["content_hash"] or "", row["lifecycle_state"] or "",
    ], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class EventActorResolutionMixin:
    _EVENT_ACTOR_RESOLUTION_COLUMNS = ("event_uid,branch_uid,seq,actors,action,outcome,"
                                       "content_hash,lifecycle_state")

    def _event_actor_event_row(self, branch_uid, event_uid):
        rows = self.db.query(
            "SELECT " + self._EVENT_ACTOR_RESOLUTION_COLUMNS +
            " FROM events WHERE branch_uid=? AND event_uid=?", (branch_uid, event_uid))
        return dict(rows[0]) if rows else None

    def set_event_actor_resolution(self, branch_uid, event_uid, actor_ref, entity_uid, *,
                                   reason, actor, expected_version):
        """Record one explicit author decision for an ambiguous/unresolved actor ref."""
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        for name, value in (("event_uid", event_uid), ("actor_ref", actor_ref),
                            ("entity_uid", entity_uid), ("actor", actor)):
            if not isinstance(value, str) or not value.strip():
                raise StorageError(name + " is required")
        if not isinstance(reason, str) or not reason.strip():
            raise StorageError("resolution reason is required")
        reason = reason.strip()
        if len(reason) > 2000:
            raise StorageError("resolution reason is too long")
        if (isinstance(expected_version, bool) or not isinstance(expected_version, int)
                or expected_version < 0):
            raise StorageError("expected_version must be a non-negative integer")
        if self.db.conn.in_transaction:
            raise StorageError("event actor resolution write requires transaction ownership")
        self.db.begin()
        try:
            branch = self.db.query(
                "SELECT state_version FROM branches WHERE branch_uid=?", (branch_uid,))
            if not branch:
                raise StorageError("unknown branch " + branch_uid)
            current_version = branch[0]["state_version"]
            if current_version != expected_version:
                raise VersionConflict("expected %d, got %d" % (expected_version, current_version))
            event = self._event_actor_event_row(branch_uid, event_uid)
            if event is None:
                raise NotFoundError("unknown Event in branch")
            if event["lifecycle_state"] != "active":
                raise StorageError("Event is not lifecycle-active")
            try:
                actors = json.loads(event["actors"] or "[]")
            except (TypeError, ValueError):
                raise StorageError("Event actors are malformed")
            if not isinstance(actors, list) or actor_ref not in [a for a in actors if isinstance(a, str)]:
                raise StorageError("actor_ref is not an actor of this Event")
            entity = self.db.query(
                "SELECT entity_uid FROM entities WHERE branch_uid=? AND entity_uid=?",
                (branch_uid, entity_uid))
            if not entity:
                raise StorageError("resolved entity does not exist in this branch")
            digest = event_actor_source_digest(event)
            history = self.db.query(
                "SELECT MAX(resolution_revision) AS max_revision FROM event_actor_resolution_audit "
                "WHERE branch_uid=? AND event_uid=? AND actor_ref=?",
                (branch_uid, event_uid, actor_ref))
            revision = int(history[0]["max_revision"] or 0) + 1
            now = now_ts()
            self.db.exec(
                "INSERT INTO event_actor_resolutions(branch_uid,event_uid,actor_ref,resolved_entity_uid,"
                "event_digest,resolution_revision,changed_by,changed_at,reason) VALUES(?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(branch_uid,event_uid,actor_ref) DO UPDATE SET "
                "resolved_entity_uid=excluded.resolved_entity_uid,event_digest=excluded.event_digest,"
                "resolution_revision=excluded.resolution_revision,changed_by=excluded.changed_by,"
                "changed_at=excluded.changed_at,reason=excluded.reason",
                (branch_uid, event_uid, actor_ref, entity_uid, digest, revision,
                 actor.strip(), now, reason))
            self.db.exec(
                "INSERT INTO event_actor_resolution_audit(audit_uid,branch_uid,event_uid,actor_ref,"
                "resolution_revision,resolved_entity_uid,event_digest,actor,reason,expected_version,"
                "resulting_version,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                ("eares-" + uuid.uuid4().hex, branch_uid, event_uid, actor_ref, revision,
                 entity_uid, digest, actor.strip(), reason, expected_version,
                 expected_version + 1, now))
            cur = self.db.exec(
                "UPDATE branches SET state_version=state_version+1 WHERE branch_uid=? AND state_version=?",
                (branch_uid, expected_version))
            if cur.rowcount != 1:
                raise VersionConflict("branch version changed during actor resolution")
            self.db.commit()
            return {"branch_uid": branch_uid, "event_uid": event_uid, "actor_ref": actor_ref,
                    "resolved_entity_uid": entity_uid, "event_digest": digest,
                    "resolution_revision": revision, "reason": reason,
                    "changed_by": actor.strip()}
        except Exception:
            self.db.rollback()
            raise

    def list_event_actor_resolutions(self, branch_uid, event_uid=None, *,
                                     pov_char=None, participants=None):
        """Return explicit actor resolutions with live freshness and optional POV filter.

        Author mode (``pov_char=None``) returns every stored decision with its
        staleness state. POV mode returns only decisions bound to Events visible
        to that POV (the L2 rule: an event is visible when one of its actors is
        the POV or a participant, unless the ACL mode is omniscient); hidden
        Events are omitted without revealing that a decision exists.
        """
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if event_uid is not None and (not isinstance(event_uid, str) or not event_uid.strip()):
            raise StorageError("event_uid must be non-empty text when provided")
        if pov_char is not None and (not isinstance(pov_char, str) or not pov_char.strip()):
            raise StorageError("pov_char must be non-empty text when provided")
        with self.db.read_snapshot():
            sql = ("SELECT branch_uid,event_uid,actor_ref,resolved_entity_uid,event_digest,"
                   "resolution_revision,changed_by,changed_at,reason FROM event_actor_resolutions "
                   "WHERE branch_uid=?")
            params = [branch_uid]
            if event_uid is not None:
                sql += " AND event_uid=?"
                params.append(event_uid)
            sql += " ORDER BY event_uid,actor_ref"
            rows = [dict(r) for r in self.db.query(sql, tuple(params))]
            if not rows:
                return []
            events = {}
            for ev in self.db.query(
                    "SELECT event_uid,branch_uid,seq,actors,action,outcome,content_hash,lifecycle_state "
                    "FROM events WHERE branch_uid=?", (branch_uid,)):
                events[ev["event_uid"]] = dict(ev)
            allowed_actors = None
            omniscient = False
            if pov_char is not None:
                allowed_actors = {pov_char}
                for item in participants or []:
                    if isinstance(item, str) and item.strip():
                        allowed_actors.add(item)
                omniscient = getattr(self.acl, "pov_mode", "limited") == "omniscient"
            entities = {r["entity_uid"] for r in self.db.query(
                "SELECT entity_uid FROM entities WHERE branch_uid=?", (branch_uid,))}
            result = []
            for row in rows:
                event = events.get(row["event_uid"])
                staleness = None
                if event is None:
                    staleness = "event_missing"
                elif event["lifecycle_state"] != "active":
                    staleness = "event_inactive"
                elif event_actor_source_digest(event) != row["event_digest"]:
                    staleness = "event_changed"
                elif row["resolved_entity_uid"] not in entities:
                    staleness = "entity_missing"
                if staleness is None and allowed_actors is not None and not omniscient:
                    try:
                        actors = json.loads(event["actors"] or "[]")
                    except (TypeError, ValueError):
                        actors = []
                    if not isinstance(actors, list) or not any(
                            isinstance(a, str) and a in allowed_actors for a in actors):
                        continue
                row["stale"] = staleness is not None
                row["staleness_reason"] = staleness
                row["applied"] = staleness is None
                result.append(row)
            return result
