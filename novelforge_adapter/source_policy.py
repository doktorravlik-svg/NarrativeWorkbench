"""Explicit canonical source-policy foundation. No automatic classification."""
import hashlib
import json
from datetime import datetime, timezone

from .common import StorageError, VersionConflict

SOURCES = {
    "scene_draft": ("writing_scene_drafts", "draft_uid", "scene_uid", "''", "content", "status", ("accepted", "review", "candidate")),
    "chapter_draft": ("writing_chapter_drafts", "draft_uid", "chapter_uid", "''", "content", "status", ("accepted", "review", "candidate")),
    "freeform_draft": ("writing_freeform_drafts", "draft_uid", "document_uid", "''", "content", "status", ("accepted", "review", "candidate")),
    "scene_note": ("writing_scene_notes", "note_uid", "scene_uid", "note_type", "content", "lifecycle_state", ("active",)),
}
ROLES = {"unspecified", "world_fact", "character_belief", "rumor", "author_knowledge"}


def source_digest(row):
    payload = json.dumps([row["branch_uid"], row["source_kind"], row["source_uid"],
                          row["parent_uid"], row["title"], row["body"], row.get("source_state")],
                         ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class SourcePolicyMixin:
    def _canonical_policy_source(self, branch_uid, kind, uid):
        spec = SOURCES.get(kind)
        if spec is None:
            raise ValueError("unsupported source kind")
        table, key, parent, title, body, state, required = spec
        rows = self.db.query(
            f"SELECT branch_uid, ? AS source_kind, {key} AS source_uid, "
            f"{parent} AS parent_uid, {title} AS title, {body} AS body, {state} AS source_state "
            f"FROM {table} WHERE branch_uid=? AND {key}=?",
            (kind, branch_uid, uid))
        return dict(rows[0]) if rows and rows[0]["source_state"] in (required if isinstance(required, tuple) else (required,)) else None

    def inspect_source_policy(self, branch_uid, kind, uid):
        """Return revision and canonical digest only, never source text."""
        with self.db.read_snapshot():
            row = self._canonical_policy_source(branch_uid, kind, uid)
            if row is None:
                return None
            policies = self.db.query(
                "SELECT policy_revision,source_hash FROM writing_source_policies "
                "WHERE branch_uid=? AND source_kind=? AND source_uid=?", (branch_uid, kind, uid))
            return {"source_hash": source_digest(row),
                    "policy_revision": policies[0]["policy_revision"] if policies else 0,
                    "classified": bool(policies and policies[0]["source_hash"] == source_digest(row))}

    def set_source_policy(self, branch_uid, kind, uid, *, visibility, epistemic_role,
                          known_by, actor, expected_revision, expected_source_hash):
        """Standalone atomic compare-and-swap; nested write transactions are rejected."""
        if (visibility not in ("character", "author_only") or epistemic_role not in ROLES
                or ((visibility == "author_only") != (epistemic_role == "author_knowledge"))):
            raise ValueError("invalid visibility/role pair")
        if (not isinstance(known_by, list) or any(not isinstance(x, str) or not x.strip() for x in known_by)
                or len(set(known_by)) != len(known_by)):
            raise ValueError("known_by must be a unique string list")
        if epistemic_role in ("character_belief", "rumor") and not known_by:
            raise ValueError("restricted knowledge requires known_by")
        if not isinstance(actor, str) or not actor.strip() or type(expected_revision) is not int or expected_revision < 0:
            raise ValueError("invalid actor or revision")
        if (not isinstance(expected_source_hash, str) or len(expected_source_hash) != 64
                or any(c not in "0123456789abcdef" for c in expected_source_hash)):
            raise ValueError("expected source hash required")
        if self.db.conn.in_transaction:
            raise StorageError("source policy write requires transaction ownership")
        self.db.begin()
        try:
            row = self._canonical_policy_source(branch_uid, kind, uid)
            if row is None:
                raise StorageError("canonical source not found")
            digest = source_digest(row)
            if digest != expected_source_hash:
                raise VersionConflict("canonical source changed")
            current = self.db.query(
                "SELECT policy_revision FROM writing_source_policies WHERE branch_uid=? AND source_kind=? AND source_uid=?",
                (branch_uid, kind, uid))
            if (current[0]["policy_revision"] if current else 0) != expected_revision:
                raise VersionConflict("source policy revision changed")
            revision = expected_revision + 1
            known = json.dumps(known_by, ensure_ascii=False, separators=(",", ":"))
            now = datetime.now(timezone.utc).isoformat()
            values = (visibility, epistemic_role, known, revision, actor, now, digest)
            self.db.exec(
                "INSERT INTO writing_source_policies(branch_uid,source_kind,source_uid,visibility,epistemic_role,known_by,policy_revision,changed_by,changed_at,source_hash) "
                "VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(branch_uid,source_kind,source_uid) DO UPDATE SET "
                "visibility=excluded.visibility,epistemic_role=excluded.epistemic_role,known_by=excluded.known_by,"
                "policy_revision=excluded.policy_revision,changed_by=excluded.changed_by,changed_at=excluded.changed_at,source_hash=excluded.source_hash",
                (branch_uid, kind, uid, *values))
            self.db.exec(
                "INSERT INTO writing_source_policy_audit(branch_uid,source_kind,source_uid,policy_revision,source_hash,visibility,epistemic_role,known_by,changed_by,changed_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (branch_uid, kind, uid, revision, digest, visibility, epistemic_role, known, actor, now))
            self.db.commit()
            return {"policy_revision": revision, "source_hash": digest}
        except BaseException:
            self.db.rollback()
            raise

    def _authorized_writing_source(self, branch_uid, kind, uid, pov_char, participants=None):
        """Return canonical source only when current policy and POV ACL both pass."""
        if kind not in SOURCES:
            return None
        row = self._canonical_policy_source(branch_uid, kind, uid)
        if row is None:
            return None
        policies = self.db.query(
                "SELECT visibility,epistemic_role,known_by,source_hash FROM writing_source_policies "
                "WHERE branch_uid=? AND source_kind=? AND source_uid=?", (branch_uid, kind, uid))
        if not policies:
            return None
        policy = dict(policies[0])
        if policy["source_hash"] != source_digest(row) or policy["epistemic_role"] not in ROLES:
            return None
        try:
            known = json.loads(policy["known_by"])
        except (ValueError, TypeError):
            return None
        if (not isinstance(known, list) or any(not isinstance(x, str) or not x.strip() for x in known)
                or len(set(known)) != len(known)):
            return None
        rec = dict(policy, rec_type="writing_source")
        ok, _ = self.acl.can_inject(rec, pov_char, participants)
        if not ok or not self.acl.can_narrate(rec, pov_char):
            return None
        return row

    def can_read_writing_source(self, branch_uid, kind, uid, pov_char, participants=None):
        """Fail closed for missing, stale or invalid policy; never infer from prose."""
        with self.db.read_snapshot():
            return self._authorized_writing_source(branch_uid, kind, uid, pov_char, participants) is not None
