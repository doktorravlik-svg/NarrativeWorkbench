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
    "scene_beat": ("writing_scene_beats", "beat_uid", "scene_uid", "beat_type", "content", "lifecycle_state", ("active",)),
}
SUPPORTED_SOURCE_KINDS = frozenset(SOURCES) | frozenset({"scene_outline","chapter_outline","scene_structure","character_arc"})
ROLES = {"unspecified", "world_fact", "character_belief", "rumor", "author_knowledge"}


def source_digest(row):
    payload = json.dumps([row["branch_uid"], row["source_kind"], row["source_uid"],
                          row["parent_uid"], row["title"], row["body"], row.get("source_state")],
                         ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class SourcePolicyMixin:
    def _canonical_policy_source(self, branch_uid, kind, uid):
        if kind not in SUPPORTED_SOURCE_KINDS:
            raise ValueError("unsupported source kind")
        if kind in ("scene_outline","chapter_outline","scene_structure"):
            object_type = "chapter" if kind == "chapter_outline" else "scene"
            rows = self.db.query("SELECT branch_uid,? AS source_kind,object_uid AS source_uid,object_uid AS parent_uid,'' AS title,outline_text,metadata,status,lifecycle_state,updated_at FROM writing_object_state WHERE branch_uid=? AND object_type=? AND object_uid=? AND lifecycle_state='active'",(kind,branch_uid,object_type,uid))
            if len(rows)!=1: return None
            item=dict(rows[0])
            if kind=="scene_structure":
                try: structure=json.loads(item["metadata"] or "{}").get("scene_structure")
                except (ValueError,TypeError,AttributeError): return None
                if not isinstance(structure,dict) or not structure: return None
                body=json.dumps(structure,ensure_ascii=False,sort_keys=True,separators=(",",":"))
            else: body=item["outline_text"]
            if not isinstance(body,str) or not body.strip(): return None
            return {"branch_uid":branch_uid,"source_kind":kind,"source_uid":uid,"parent_uid":uid,"title":"","body":body,"source_state":[item["status"],item["lifecycle_state"],item["updated_at"]]}
        if kind=="character_arc":
            rows=self.db.query("SELECT branch_uid,character_uid,ghost,lie,truth,want,need,provenance,version,lifecycle_state FROM writing_character_arcs WHERE branch_uid=? AND character_uid=? AND lifecycle_state='active' AND version>0",(branch_uid,uid))
            if len(rows)!=1: return None
            item=dict(rows[0]); body=json.dumps({k:item[k] for k in ("ghost","lie","truth","want","need")},ensure_ascii=False,sort_keys=True,separators=(",",":"))
            return {"branch_uid":branch_uid,"source_kind":kind,"source_uid":uid,"parent_uid":uid,"title":"","body":body,"source_state":[item["provenance"],item["version"],item["lifecycle_state"]]}
        if kind=="scene_beat":
            rows=self.db.query("SELECT branch_uid,? AS source_kind,beat_uid AS source_uid,scene_uid AS parent_uid,beat_type AS title,content AS body,status,lifecycle_state,beat_order,is_optional FROM writing_scene_beats WHERE branch_uid=? AND beat_uid=? AND lifecycle_state='active' AND status<>'skipped'",(kind,branch_uid,uid))
            if len(rows)!=1: return None
            item=dict(rows[0]); item["source_state"]=[item["status"],item["lifecycle_state"],item["beat_order"],item["is_optional"]]
            return {k:item[k] for k in ("branch_uid","source_kind","source_uid","parent_uid","title","body","source_state")}
        spec=SOURCES.get(kind)
        if spec is None: raise ValueError("unsupported source kind")
        table,key,parent,title,body,state,required=spec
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
                "SELECT policy_revision,source_hash,visibility,epistemic_role,known_by,changed_by,changed_at "
                "FROM writing_source_policies WHERE branch_uid=? AND source_kind=? AND source_uid=?",
                (branch_uid, kind, uid))
            current = dict(policies[0]) if policies else None
            digest = source_digest(row)
            classified = bool(current and current["source_hash"] == digest)
            result = {"source_hash": digest,
                      "policy_revision": current["policy_revision"] if current else 0,
                      "classified": classified}
            if current:
                result["visibility"] = current.get("visibility")
                result["epistemic_role"] = current.get("epistemic_role")
                try:
                    result["known_by"] = json.loads(current.get("known_by") or "[]")
                except Exception:
                    result["known_by"] = []
                result["changed_by"] = current.get("changed_by")
                result["changed_at"] = current.get("changed_at")
                result["policy_source_hash"] = current.get("source_hash")
            return result

    def set_source_policy(self, branch_uid, kind, uid, *, visibility, epistemic_role,
                          known_by, actor, expected_revision, expected_source_hash,
                          reason=""):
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
        if reason is None:
            reason = ""
        if not isinstance(reason, str):
            raise ValueError("reason must be text")
        reason = reason.strip()
        if len(reason) > 2000:
            raise ValueError("reason is too long")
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
            history = self.db.query(
                "SELECT MAX(policy_revision) AS max_revision FROM writing_source_policy_audit WHERE branch_uid=? AND source_kind=? AND source_uid=?",
                (branch_uid, kind, uid))
            revision = max(expected_revision, history[0]["max_revision"] or 0) + 1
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
                "INSERT INTO writing_source_policy_audit(branch_uid,source_kind,source_uid,policy_revision,source_hash,visibility,epistemic_role,known_by,changed_by,changed_at,reason) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (branch_uid, kind, uid, revision, digest, visibility, epistemic_role, known, actor, now, reason))
            self.db.commit()
            return {"policy_revision": revision, "source_hash": digest, "reason": reason}
        except BaseException:
            self.db.rollback()
            raise

    def _authorized_writing_source(self, branch_uid, kind, uid, pov_char, participants=None,
                                   policy_override=None):
        """Return canonical source only when current policy and POV ACL both pass."""
        if (kind not in SUPPORTED_SOURCE_KINDS
                or not isinstance(pov_char, str) or not pov_char.strip()):
            return None
        row = self._canonical_policy_source(branch_uid, kind, uid)
        if row is None:
            return None
        if policy_override is None:
            policies = self.db.query(
                    "SELECT visibility,epistemic_role,known_by,source_hash FROM writing_source_policies "
                    "WHERE branch_uid=? AND source_kind=? AND source_uid=?", (branch_uid, kind, uid))
            if not policies:
                return None
            policy = dict(policies[0])
        else:
            # Caller may supply only metadata fetched from the canonical policy
            # table in the same request snapshot; source hash is still checked
            # against the freshly read canonical source below.
            if not isinstance(policy_override, dict):
                return None
            policy = dict(policy_override)
            if not all(k in policy for k in
                       ("visibility", "epistemic_role", "known_by", "source_hash")):
                return None
        if (policy["source_hash"] != source_digest(row)
                or policy["epistemic_role"] not in ROLES
                or policy["visibility"] not in ("character", "author_only")):
            return None
        # Author-only material is never eligible for generation context,
        # even when the active narration mode is omniscient.
        if policy["visibility"] == "author_only" or policy["epistemic_role"] == "author_knowledge":
            return None
        try:
            known = json.loads(policy["known_by"])
        except (ValueError, TypeError):
            return None
        if (not isinstance(known, list) or any(not isinstance(x, str) or not x.strip() for x in known)
                or len(set(known)) != len(known)):
            return None
        if policy["epistemic_role"] in ("character_belief", "rumor") and not known:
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

    def summary_source_policy_allows_egress(self, branch_uid, target_type, draft_uid):
        """Return False when Source Policy forbids LLM Summary/Synopsis egress.

        A source without a classification row keeps the pre-policy,
        author-triggered behaviour: the resulting Summary projection is still
        gated by ``_authorized_writing_source`` whenever it is read into POV
        context. An explicit author-only classification, restricted knowledge
        without ``known_by``, or a stale classification whose source hash no
        longer matches the canonical source fails closed before any provider
        call, and revalidation runs again on claim, heartbeat, retry and
        completion so a policy change after enqueue also blocks execution.
        """
        kind = {"scene": "scene_draft", "chapter": "chapter_draft"}.get(target_type)
        if kind is None or not isinstance(draft_uid, str) or not draft_uid.strip():
            return False
        rows = self.db.query(
            "SELECT visibility, epistemic_role, known_by, source_hash FROM writing_source_policies "
            "WHERE branch_uid=? AND source_kind=? AND source_uid=?",
            (branch_uid, kind, draft_uid))
        if not rows:
            return True
        policy = rows[0]
        if policy["visibility"] != "character" or policy["epistemic_role"] == "author_knowledge":
            return False
        if policy["epistemic_role"] not in ROLES:
            return False
        if policy["epistemic_role"] in ("character_belief", "rumor"):
            try:
                known = json.loads(policy["known_by"])
            except (TypeError, ValueError):
                return False
            if (not isinstance(known, list) or not known
                    or any(not isinstance(x, str) or not x.strip() for x in known)
                    or len(set(known)) != len(known)):
                return False
        canonical = self._canonical_policy_source(branch_uid, kind, draft_uid)
        return canonical is not None and source_digest(canonical) == policy["source_hash"]
