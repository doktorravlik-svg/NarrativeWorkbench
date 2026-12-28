"""Durable Candidate-scoped memory extraction queue.

This module stores bounded task snapshots and coordinates leases only. Provider
calls belong to the host worker and must happen outside SQLite transactions.
Worker output is converted to Canon Proposals, never applied directly.
"""
from .common import *
import hmac


class ChapterRollupSourcesPending(VersionConflict):
    """Expected readiness barrier; invalid targets and integrity errors stay distinct."""
    def __init__(self, reason, scene_uid=None):
        self.reason = reason
        self.scene_uid = scene_uid
        super().__init__(reason)


class MemoryQueueMixin:
    # Legacy SQL identifier reserved exclusively for the future LLM synopsis.
    # Deterministic rollup remains outside the outbox; no worker is enabled here.
    MEMORY_TASK_CHAPTER_SYNOPSIS = "generate_chapter_summary_rollup"
    CHAPTER_SYNOPSIS_DISPATCH_META_KEY = "chapter_synopsis_dispatch"

    def get_chapter_synopsis_dispatch(self):
        """Read the persisted, opt-in auto-dispatch policy (disabled by default)."""
        rows = self.db.query("SELECT value FROM meta WHERE key=?",
                             (self.CHAPTER_SYNOPSIS_DISPATCH_META_KEY,))
        if not rows:
            return {"enabled": False, "profile_id": "summary", "profile_version": "1"}
        try:
            value = json.loads(rows[0]["value"])
        except (TypeError, ValueError) as exc:
            raise StorageError("chapter synopsis dispatch settings are corrupt") from exc
        if (not isinstance(value, dict) or set(value) != {"enabled", "profile_id", "profile_version"}
                or type(value.get("enabled")) is not bool
                or not isinstance(value.get("profile_id"), str) or not value["profile_id"]
                or len(value["profile_id"]) > 120
                or not isinstance(value.get("profile_version"), str) or not value["profile_version"]
                or len(value["profile_version"]) > 80):
            raise StorageError("chapter synopsis dispatch settings are invalid")
        return value

    def set_chapter_synopsis_dispatch(self, enabled, profile_id="summary", profile_version="1"):
        """Persist an explicit auto-dispatch opt-in without changing schema or branch state."""
        if type(enabled) is not bool:
            raise StorageError("enabled must be a boolean")
        if (not isinstance(profile_id, str) or not profile_id.strip() or len(profile_id) > 120
                or not isinstance(profile_version, str) or not profile_version.strip()
                or len(profile_version) > 80):
            raise StorageError("invalid chapter synopsis profile identity")
        value = {"enabled": enabled, "profile_id": profile_id.strip(),
                 "profile_version": profile_version.strip()}
        self.db.begin()
        try:
            self.db.exec(
                "INSERT INTO meta(key,value) VALUES(?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (self.CHAPTER_SYNOPSIS_DISPATCH_META_KEY,
                 self._memory_json_bytes(value).decode("utf-8")))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return value

    def _observer_fallback_active_in_transaction(self):
        """Fail closed on a corrupt persisted observer baseline; absent means opt-out."""
        rows = self.db.query("SELECT value FROM meta WHERE key='observer_baseline'")
        if not rows:
            return False
        try:
            value = json.loads(rows[0]["value"])
            if (not isinstance(value, dict) or value.get("bundle_version") != 1
                    or type(value.get("generation")) is not int or value["generation"] < 0
                    or type(value.get("unhealthy")) is not int or not 0 <= value["unhealthy"] <= 3
                    or type(value.get("healthy")) is not int or not 0 <= value["healthy"] <= 6
                    or type(value.get("fallback")) is not bool):
                return True
            return value["fallback"]
        except (TypeError, ValueError):
            return True

    def _enqueue_chapter_llm_synopsis_in_transaction(
            self, branch_uid, chapter_uid, expected_version, summary_kind,
            profile_id, profile_version, config):
        """Insert a provider-pinned synopsis while caller owns the write transaction."""
        from novelforge_runtime.providers import provider_config_fingerprint
        snapshot = self._build_chapter_scene_summary_rollup_manifest_snapshot(
            branch_uid, chapter_uid, expected_version, summary_kind)
        if len(snapshot["manifest"]["scenes"]) < 2:
            raise StorageError("LLM synopsis requires at least two scenes")
        pin = dict(provider_id=str(config["id"]), provider_type=str(config["type"]),
                   model_id=str(config["model"]),
                   config_fingerprint=provider_config_fingerprint(config),
                   provider_config_version=1, pin_policy="strict")
        digest = snapshot["manifest_hash"]
        payload = dict(snapshot, mode="scene_summary_rollup", summary_kind=summary_kind,
                       model_call_required=True, chapter_projection_created=False)
        encoded = self._memory_json_bytes(payload)
        if len(encoded) > self.MEMORY_INPUT_MAX_BYTES or self._memory_json_depth(payload) > self.MEMORY_JSON_MAX_DEPTH:
            raise StorageError("synopsis input exceeds queue limits")
        key = sha256(dict(branch_uid=branch_uid, chapter_uid=chapter_uid,
                          task_type=self.MEMORY_TASK_CHAPTER_SYNOPSIS,
                          manifest_hash=digest, profile_id=str(profile_id),
                          profile_version=str(profile_version), **pin))
        rows = self.db.query("SELECT task_uid,status FROM memory_outbox WHERE idempotency_key=?",
                             (key,))
        if rows:
            return {"created": False, "task_uid": rows[0]["task_uid"], "status": rows[0]["status"]}
        uid, now = "mtask-" + uuid.uuid4().hex, now_ts()
        self.db.exec("""INSERT INTO memory_outbox
            (task_uid,branch_uid,source_content_hash,source_state_version,task_type,
             task_schema_version,result_schema_version,target_type,target_uid,profile_id,profile_version,
             provider_id,provider_type,model_id,config_fingerprint,provider_config_version,pin_policy,
             idempotency_key,input_payload,input_hash,status,attempts,max_attempts,available_at,created_at,updated_at)
            VALUES (?,?,?,?,?,1,1,'chapter',?,?,?,?,?,?,?,?,?,?,?,?,'pending',0,5,?,?,?)""",
            (uid, branch_uid, digest, int(expected_version), self.MEMORY_TASK_CHAPTER_SYNOPSIS,
             chapter_uid, str(profile_id), str(profile_version), pin["provider_id"], pin["provider_type"],
             pin["model_id"], pin["config_fingerprint"], pin["provider_config_version"], pin["pin_policy"],
             key, encoded.decode("utf-8"), hashlib.sha256(encoded).hexdigest(), now, now, now))
        return {"created": True, "task_uid": uid, "status": "pending"}

    def _maybe_auto_enqueue_chapter_llm_synopsis_in_transaction(
            self, branch_uid, chapter_uid, summary_kind):
        """Feature-gated enqueue after scene Summary readiness; never masks source waiting."""
        from novelforge_adapter.memory_queue import ChapterRollupSourcesPending
        setting = self.get_chapter_synopsis_dispatch()
        if not setting["enabled"]:
            return {"status": "disabled"}
        if self._observer_fallback_active_in_transaction():
            return {"status": "deterministic_fallback_active"}
        try:
            from novelforge_runtime.providers import load_provider_config
            config = load_provider_config()
        except Exception as exc:
            # A temporary provider/config failure must not roll back a valid
            # immutable scene Summary. Another scene Summary publication can retry.
            return {"status": "provider_unavailable", "error_code": type(exc).__name__}
        expected_version = self.get_state_version(branch_uid)
        try:
            return self._enqueue_chapter_llm_synopsis_in_transaction(
                branch_uid, chapter_uid, expected_version, summary_kind,
                setting["profile_id"], setting["profile_version"], config)
        except ChapterRollupSourcesPending as exc:
            return {"status": "waiting_for_sources", "reason": exc.reason,
                    "scene_uid": exc.scene_uid}

    def reconcile_auto_chapter_synopsis(self, branch_uid, chapter_uid, summary_kind="detailed"):
        """Explicitly retry the configured auto-dispatch policy for one chapter."""
        if summary_kind not in ("one_line", "detailed"):
            raise StorageError("summary_kind must be one_line or detailed")
        self.db.begin()
        try:
            result = self._maybe_auto_enqueue_chapter_llm_synopsis_in_transaction(
                branch_uid, chapter_uid, summary_kind)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise


    MEMORY_OPERATION_CHAPTER_SYNOPSIS = "chapter_llm_synopsis"
    MEMORY_TASK_TYPE = "extract_proposals_from_candidate"
    MEMORY_TASK_SCHEMA = 1
    MEMORY_RESULT_SCHEMA = 1
    MEMORY_INPUT_MAX_BYTES = 256 * 1024
    MEMORY_RESULT_MAX_BYTES = 128 * 1024
    MEMORY_JSON_MAX_DEPTH = 12
    MEMORY_LEASE_SECONDS = 120
    MEMORY_HARD_TIMEOUT_SECONDS = 15 * 60
    MEMORY_MAX_ATTEMPTS = 5
    MEMORY_COMPLETED_RETENTION = 30 * 86400
    MEMORY_CANCELLED_RETENTION = 7 * 86400
    MEMORY_QUARANTINE_RETENTION = 30 * 86400

    def _chapter_summary_scene_rows(self, branch_uid, chapter_uid):
        """Ordered source scenes for a branch-local Chapter Summary."""
        if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
            return self.db.query(
                "SELECT s.scene_uid,"
                "ROW_NUMBER() OVER(ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid)-1 AS order_index,"
                "st.accepted_draft_uid,st.lifecycle_state "
                "FROM writing_scene_placements pl JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                "LEFT JOIN writing_object_state st ON st.branch_uid=pl.branch_uid "
                "AND st.object_type='scene' AND st.object_uid=s.scene_uid "
                "WHERE pl.branch_uid=? AND pl.chapter_uid=? AND pl.visibility_state<>'tombstoned' "
                "ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid",
                (branch_uid,chapter_uid))
        return self.db.query(
            "SELECT s.scene_uid,s.order_index,st.accepted_draft_uid,st.lifecycle_state "
            "FROM writing_scenes s LEFT JOIN writing_object_state st "
            "ON st.branch_uid=? AND st.object_type='scene' AND st.object_uid=s.scene_uid "
            "WHERE s.chapter_uid=? ORDER BY s.order_index,s.scene_uid",
            (branch_uid,chapter_uid))

    @staticmethod
    def _memory_json_depth(value, depth=0):
        if depth > MemoryQueueMixin.MEMORY_JSON_MAX_DEPTH:
            return depth
        if isinstance(value, dict):
            return max([depth] + [MemoryQueueMixin._memory_json_depth(v, depth + 1) for v in value.values()])
        if isinstance(value, list):
            return max([depth] + [MemoryQueueMixin._memory_json_depth(v, depth + 1) for v in value])
        return depth

    @staticmethod
    def _memory_json_bytes(value):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

    @staticmethod
    def _memory_backoff(task_uid, attempts):
        base = min(5 * (2 ** max(0, int(attempts) - 1)), 900)
        digest = hashlib.sha256(("%s:%s" % (task_uid, attempts)).encode("utf-8")).digest()
        jitter = int.from_bytes(digest[:2], "big") % max(1, base // 5 + 1)
        return base + jitter

    def _memory_task_source_is_current(self, task):
        branch = self.db.query(
            "SELECT state_version FROM branches WHERE branch_uid=?", (task["branch_uid"],))
        if not branch:
            return False
        if task["task_type"] in (self.MEMORY_TASK_CHAPTER_SYNOPSIS, "generate_summary"):
            if self._summary_taint_blocks(task["branch_uid"], task.get("source_state_version")):
                return False
        # Summary work is fenced by its immutable accepted Draft or complete
        # chapter source manifest, not by unrelated edits elsewhere on the branch.
        if task["task_type"] == self.MEMORY_TASK_CHAPTER_SYNOPSIS:
            return self._chapter_synopsis_source_is_current(task)
        if task["task_type"] == "generate_summary":
            if task["target_type"] not in ("scene", "chapter"): return False
            table, owner = (("writing_scene_drafts", "scene_uid") if task["target_type"] == "scene" else ("writing_chapter_drafts", "chapter_uid"))
            drafts = self.db.query("SELECT content,content_hash,status FROM %s WHERE branch_uid=? AND %s=? AND draft_uid=?" % (table, owner), (task["branch_uid"], task["target_uid"], task["source_draft_uid"]))
            state = self.db.query("SELECT accepted_draft_uid,lifecycle_state FROM writing_object_state WHERE branch_uid=? AND object_type=? AND object_uid=?", (task["branch_uid"], task["target_type"], task["target_uid"]))
            if not drafts or not state or state[0]["lifecycle_state"] != "active": return False
            d = drafts[0]
            if not (d["status"] == "accepted" and state[0]["accepted_draft_uid"] == task["source_draft_uid"] and d["content_hash"] == task["source_draft_hash"] == task["source_content_hash"] and hashlib.sha256(d["content"].encode("utf-8")).hexdigest() == task["source_draft_hash"]):
                return False
            return self.summary_source_policy_allows_egress(
                task["branch_uid"], task["target_type"], task["source_draft_uid"])
        if task["task_type"] != "extract_proposals_from_candidate": return False
        if int(branch[0]["state_version"]) != int(task["source_state_version"]):
            return False
        message = self.db.query(
            "SELECT branch_uid,current_revision,current_swipe_uid,content_hash FROM messages "
            "WHERE message_uid=?", (task["source_message_uid"],))
        if not message:
            return False
        m = message[0]
        if (m["branch_uid"] != task["branch_uid"] or
                int(m["current_revision"]) != int(task["source_revision"]) or
                m["current_swipe_uid"] != task["source_swipe_uid"] or
                m["content_hash"] != task["source_content_hash"]):
            return False
        revisions = self.db.query(
            "SELECT content_hash,lifecycle_state FROM message_revisions "
            "WHERE message_uid=? AND branch_uid=? AND swipe_uid=? AND revision=?",
            (task["source_message_uid"], task["branch_uid"],
             task["source_swipe_uid"], task["source_revision"]))
        if not revisions or revisions[0]["lifecycle_state"] != "active" or (
                revisions[0]["content_hash"] != task["source_content_hash"]):
            return False
        choices = {
            "freeform": ("writing_freeform_drafts", "document_uid"),
            "scene": ("writing_scene_drafts", "scene_uid"),
            "chapter": ("writing_chapter_drafts", "chapter_uid"),
        }
        # Corrupt or future task payloads must fail closed rather than crash
        # the dispatcher and starve every valid task behind them.
        target = choices.get(task["target_type"])
        if target is None:
            return False
        table, owner_col = target
        drafts = self.db.query(
            "SELECT content,content_hash,status,source_message_uid,source_swipe_uid,source_revision "
            "FROM %s WHERE branch_uid=? AND %s=? AND draft_uid=?" % (table, owner_col),
            (task["branch_uid"], task["target_uid"], task["source_draft_uid"]))
        if not drafts:
            return False
        draft = drafts[0]
        return (
            draft["status"] != "rejected" and
            draft["content_hash"] == task["source_draft_hash"] and
            hashlib.sha256(draft["content"].encode("utf-8")).hexdigest() == task["source_draft_hash"] and
            draft["source_message_uid"] == task["source_message_uid"] and
            draft["source_swipe_uid"] == task["source_swipe_uid"] and
            int(draft["source_revision"] or 0) == int(task["source_revision"])
        )

    def _cancel_summary_tasks_for_target_in_transaction(self, branch_uid, target_type, target_uid,
                                                        accepted_draft_uid, now=None):
        """Eagerly cancel queued Summary work superseded by an accepted Draft pointer."""
        now = now_ts() if now is None else int(now)
        changed = self.db.exec(
            "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
            "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,last_error=?,updated_at=? "
            "WHERE branch_uid=? AND task_type='generate_summary' AND target_type=? AND target_uid=? "
            "AND source_draft_uid<>? AND status IN ('pending','retry_wait','leased')",
            (now, "accepted Draft pointer replaced", now, branch_uid, target_type, target_uid,
             accepted_draft_uid)).rowcount
        return changed


    def _cancel_scene_summary_tasks_for_lifecycle_in_transaction(self, branch_uid, scene_uid, now=None):
        """Fence active scene Summary leases; completed history is immutable."""
        now = now_ts() if now is None else int(now)
        return self.db.exec(
            "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
            "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,"
            "last_error='scene lifecycle changed',updated_at=? "
            "WHERE branch_uid=? AND task_type='generate_summary' AND target_type='scene' "
            "AND target_uid=? AND status IN ('pending','retry_wait','leased')",
            (now, now, branch_uid, scene_uid)).rowcount

    def _cancel_chapter_summary_tasks_for_scene_change_in_transaction(self, branch_uid, chapter_uid, now=None):
        """Cancel chapter Summary work when one of its scene sources changes."""
        now = now_ts() if now is None else int(now)
        return self.db.exec(
            "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
            "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,"
            "last_error='chapter scene aggregate changed',updated_at=? "
            "WHERE branch_uid=? AND task_type='generate_summary' AND target_type='chapter' "
            "AND target_uid=? AND status IN ('pending','retry_wait','leased')",
            (now, now, branch_uid, chapter_uid)).rowcount

    def _cancel_memory_tasks_for_source_in_transaction(self, branch_uid, source_message_uid, now=None):
        """Lifecycle hook; caller already owns the branch's BEGIN IMMEDIATE transaction."""
        now = now_ts() if now is None else int(now)
        rows = self.db.query(
            "SELECT * FROM memory_outbox WHERE branch_uid=? AND source_message_uid=? "
            "AND status IN ('pending','retry_wait','leased')",
            (branch_uid, source_message_uid))
        cancelled = 0
        for row in rows:
            task = dict(row)
            if self._memory_task_source_is_current(task):
                continue
            cur = self.db.exec(
                "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
                "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,"
                "last_error='source lifecycle transition',updated_at=? "
                "WHERE task_uid=? AND status IN ('pending','retry_wait','leased')",
                (now, now, task["task_uid"]))
            cancelled += cur.rowcount
        return cancelled

    def enqueue_memory_extraction(self, branch_uid, target_type, target_uid, draft_uid,
                                  source_message_uid, source_swipe_uid, source_revision,
                                  source_content_hash, expected_version, profile_id="default",
                                  profile_version="1"):
        """Persist an immutable bounded Candidate snapshot; does no inference."""
        if target_type not in ("freeform", "scene", "chapter"):
            raise StorageError("target_type must be freeform, scene or chapter")
        if not profile_id or len(str(profile_id)) > 120 or not profile_version or len(str(profile_version)) > 80:
            raise StorageError("invalid extraction profile identity")
        from novelforge_runtime.providers import load_provider_config, provider_config_fingerprint
        pinned_config = load_provider_config()
        provider_pin = {
            "provider_id": str(pinned_config["id"]), "provider_type": str(pinned_config["type"]),
            "model_id": str(pinned_config["model"]),
            "config_fingerprint": provider_config_fingerprint(pinned_config),
            "provider_config_version": 1, "pin_policy": "strict",
        }
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed before queue enqueue")
            draft = self._proposal_source_draft(branch_uid, target_type, target_uid, draft_uid)
            if (draft.get("source_message_uid") != source_message_uid or
                    draft.get("source_swipe_uid") != source_swipe_uid or
                    int(draft.get("source_revision") or 0) != int(source_revision)):
                raise VersionConflict("Candidate source provenance does not match requested task")
            message = self.db.query(
                "SELECT branch_uid,current_revision,current_swipe_uid,content_hash FROM messages "
                "WHERE message_uid=?", (source_message_uid,))
            revision = self.db.query(
                "SELECT content_hash,lifecycle_state FROM message_revisions "
                "WHERE message_uid=? AND branch_uid=? AND swipe_uid=? AND revision=?",
                (source_message_uid, branch_uid, source_swipe_uid, source_revision))
            if (not message or message[0]["branch_uid"] != branch_uid or
                    int(message[0]["current_revision"]) != int(source_revision) or
                    message[0]["current_swipe_uid"] != source_swipe_uid or
                    message[0]["content_hash"] != source_content_hash or
                    not revision or revision[0]["lifecycle_state"] != "active" or
                    revision[0]["content_hash"] != source_content_hash):
                raise VersionConflict("source message revision/swipe is no longer current")
            if hashlib.sha256(draft["content"].encode("utf-8")).hexdigest() != draft["content_hash"]:
                raise StorageError("source Candidate content hash mismatch")
            metadata = json.loads(draft.get("metadata") or "{}")
            snapshot = {
                "candidate_content": draft["content"],
                "candidate_metadata": metadata,
                "candidate_hash": draft["content_hash"],
                "target_type": target_type,
                "target_uid": target_uid,
                "draft_uid": draft_uid,
                "profile_id": str(profile_id),
                "profile_version": str(profile_version),
            }
            if self._memory_json_depth(snapshot) > self.MEMORY_JSON_MAX_DEPTH:
                raise StorageError("queue input JSON exceeds maximum depth 12")
            encoded = self._memory_json_bytes(snapshot)
            if len(encoded) > self.MEMORY_INPUT_MAX_BYTES:
                raise StorageError("queue input snapshot exceeds 256 KiB")
            identity = {
                "branch_uid": branch_uid, "source_message_uid": source_message_uid,
                "source_swipe_uid": source_swipe_uid, "source_revision": int(source_revision),
                "source_content_hash": source_content_hash, "task_type": self.MEMORY_TASK_TYPE,
                "task_schema_version": self.MEMORY_TASK_SCHEMA, "result_schema_version": self.MEMORY_RESULT_SCHEMA,
                "target_type": target_type, "target_uid": target_uid, "source_draft_uid": draft_uid,
                "source_draft_hash": draft["content_hash"], "profile_id": str(profile_id),
                "profile_version": str(profile_version),
                **provider_pin,
            }
            idempotency_key = sha256(identity)
            existing = self.db.query(
                "SELECT task_uid,status,idempotency_key FROM memory_outbox WHERE idempotency_key=?",
                (idempotency_key,))
            if existing:
                self.db.commit()
                return {"created": False, "task_uid": existing[0]["task_uid"],
                        "status": existing[0]["status"], "idempotency_key": idempotency_key}
            task_uid = "mtask-" + uuid.uuid4().hex
            now = now_ts()
            self.db.exec(
                "INSERT INTO memory_outbox "
                "(task_uid,branch_uid,source_message_uid,source_swipe_uid,source_revision,"
                "source_content_hash,source_state_version,task_type,task_schema_version,result_schema_version,"
                "target_type,target_uid,source_draft_uid,source_draft_hash,profile_id,profile_version,provider_id,provider_type,model_id,config_fingerprint,provider_config_version,pin_policy,"
                "idempotency_key,input_payload,input_hash,status,attempts,max_attempts,available_at,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',0,5,?,?,?)",
                (task_uid, branch_uid, source_message_uid, source_swipe_uid, int(source_revision),
                 source_content_hash, int(expected_version), self.MEMORY_TASK_TYPE, self.MEMORY_TASK_SCHEMA,
                 self.MEMORY_RESULT_SCHEMA, target_type, target_uid, draft_uid, draft["content_hash"],
                 str(profile_id), str(profile_version), provider_pin["provider_id"], provider_pin["provider_type"], provider_pin["model_id"], provider_pin["config_fingerprint"], provider_pin["provider_config_version"], provider_pin["pin_policy"], idempotency_key, encoded.decode("utf-8"),
                 hashlib.sha256(encoded).hexdigest(), now, now, now))
            self.db.commit()
            return {"created": True, "task_uid": task_uid, "status": "pending",
                    "idempotency_key": idempotency_key}
        except Exception:
            self.db.rollback()
            raise


    def inspect_chapter_scene_summary_rollup(self, branch_uid, chapter_uid, expected_version,
                                             summary_kind="detailed"):
        """Read-only readiness result; never returns partial source text or enqueues work.

        Version conflicts unrelated to missing source material, invalid targets and
        integrity errors propagate rather than being mislabeled as waiting.
        """
        try:
            snapshot = self.build_chapter_scene_summary_rollup_manifest(
                branch_uid, chapter_uid, expected_version, summary_kind)
        except ChapterRollupSourcesPending as exc:
            return {"status": "waiting_for_sources", "reason": exc.reason,
                    "scene_uid": exc.scene_uid, "snapshot": None}
        return {"status": "ready", "reason": None, "scene_uid": None,
                "snapshot": snapshot}

    def build_chapter_scene_summary_rollup_manifest(self, branch_uid, chapter_uid, expected_version,
                                                    summary_kind="detailed"):
        """Build a rollup from one SQLite read snapshot.

        The source manifest spans hierarchy, accepted-Draft and Projection
        records. Read them under one transaction so a concurrent writer cannot
        produce a mixed-time manifest assembled from different lifecycle states.
        This remains a read-only snapshot builder, not a durable queue task.
        Multi-scene output is deterministic source assembly, not model inference.
        One-scene output reuses the existing projection without chapter writes.
        """
        self.db.begin_read_only()
        try:
            snapshot = self._build_chapter_scene_summary_rollup_manifest_snapshot(
                branch_uid, chapter_uid, expected_version, summary_kind)
            self.db.commit()
            return snapshot
        except Exception:
            self.db.rollback()
            raise

    def _build_chapter_scene_summary_rollup_manifest_snapshot(self, branch_uid, chapter_uid, expected_version,
                                                              summary_kind="detailed"):
        """Build a scene-summary rollup without inventing a chapter Draft/projection.

        Every visible scene must have a current accepted Draft and a ready
        Summary Projection sourced from that exact Draft. A one-scene chapter
        returns a reuse instruction and its existing projection; multi-scene
        chapters return deterministic, bounded context text. This helper does
        not enqueue inference, persist a chapter summary, or accept Canon.
        """
        if expected_version is None or self.get_state_version(branch_uid) != int(expected_version):
            raise VersionConflict("branch state changed before Chapter Summary rollup")
        if self._summary_taint_blocks(branch_uid, int(expected_version)):
            raise StorageError("Chapter Summary rollup is blocked by branch Summary taint")
        if summary_kind not in ("one_line", "detailed"):
            raise StorageError("summary_kind must be one_line or detailed")
        if not self._writing_object_belongs(branch_uid, "chapter", chapter_uid):
            raise StorageError("chapter does not belong to branch story")
        chapter_state = self.db.query(
            "SELECT lifecycle_state FROM writing_object_state "
            "WHERE branch_uid=? AND object_type='chapter' AND object_uid=?",
            (branch_uid, chapter_uid))
        if chapter_state and chapter_state[0]["lifecycle_state"] != "active":
            raise VersionConflict("Chapter Summary target is not active")
        scenes = self._chapter_summary_scene_rows(branch_uid,chapter_uid)
        entries = []
        sections = []
        for scene in scenes:
            if scene["lifecycle_state"] == "tombstoned":
                continue
            if scene["lifecycle_state"] != "active" or not scene["accepted_draft_uid"]:
                raise ChapterRollupSourcesPending("scene_not_accepted", scene["scene_uid"])
            draft_rows = self.db.query(
                "SELECT content,content_hash,status FROM writing_scene_drafts "
                "WHERE branch_uid=? AND scene_uid=? AND draft_uid=?",
                (branch_uid, scene["scene_uid"], scene["accepted_draft_uid"]))
            if not draft_rows or draft_rows[0]["status"] != "accepted":
                raise ChapterRollupSourcesPending("accepted_draft_not_ready", scene["scene_uid"])
            draft = draft_rows[0]
            draft_hash = hashlib.sha256(draft["content"].encode("utf-8")).hexdigest()
            if draft_hash != draft["content_hash"]:
                raise StorageError("Chapter Summary scene Draft content hash mismatch")
            if not self.summary_source_policy_allows_egress(
                    branch_uid, "scene", scene["accepted_draft_uid"]):
                raise StorageError("Chapter Summary rollup source is blocked by Source Policy")
            projections = self.db.query(
                "SELECT * FROM memory_summaries WHERE branch_uid=? AND target_type='scene' "
                "AND target_uid=? AND summary_kind=? AND status='ready' "
                "ORDER BY updated_at DESC,summary_uid DESC",
                (branch_uid, scene["scene_uid"], summary_kind))
            projection = next((dict(row) for row in projections
                if row["source_draft_uid"] == scene["accepted_draft_uid"]
                and row["source_content_hash"] == draft_hash), None)
            if projection is None:
                raise ChapterRollupSourcesPending("scene_summary_not_ready", scene["scene_uid"])
            summary_text = projection["summary_text"]
            if not isinstance(summary_text, str) or not summary_text.strip():
                raise StorageError("scene Summary Projection contains empty text")
            entries.append({
                "scene_uid": scene["scene_uid"],
                "order_index": int(scene["order_index"]),
                "draft_uid": scene["accepted_draft_uid"],
                "draft_hash": draft_hash,
                "summary_uid": projection["summary_uid"],
                "summary_hash": hashlib.sha256(summary_text.encode("utf-8")).hexdigest(),
                "summary_kind": summary_kind,
                "summary_source_draft_uid": projection["source_draft_uid"],
                "summary_source_content_hash": projection["source_content_hash"],
            })
            sections.append("## Scene %s\n%s" % (scene["scene_uid"], summary_text.strip()))
        if not entries:
            raise ChapterRollupSourcesPending("no_visible_scenes")
        manifest = {
            "manifest_version": 2,
            "policy": "scene_summary_rollup",
            "branch_uid": branch_uid,
            "chapter_uid": chapter_uid,
            "source_state_version": int(expected_version),
            "summary_kind": summary_kind,
            "scenes": entries,
        }
        manifest_hash = hashlib.sha256(self._memory_json_bytes(manifest)).hexdigest()
        source_content = sections[0].split("\n", 1)[1] if len(entries) == 1 else "\n\n".join(sections)
        snapshot = {
            "manifest": manifest,
            "manifest_hash": manifest_hash,
            "source_content": source_content,
            "mode": "reuse_scene_projection" if len(entries) == 1 else "scene_summary_rollup",
            "model_call_required": False,
            "chapter_projection_created": False,
        }
        encoded = self._memory_json_bytes(snapshot)
        if self._memory_json_depth(snapshot) > self.MEMORY_JSON_MAX_DEPTH or len(encoded) > self.MEMORY_INPUT_MAX_BYTES:
            raise StorageError("Chapter Summary rollup exceeds durable queue limits")
        return snapshot

    def validate_chapter_scene_summary_rollup_manifest(self, snapshot):
        """Rebuild and verify an ephemeral rollup snapshot against every live source.

        This is a completion-time validation primitive, not durable queue support:
        callers must still persist the manifest atomically with any future task.
        """
        required = {"manifest", "manifest_hash", "source_content", "mode",
                    "model_call_required", "chapter_projection_created"}
        if not isinstance(snapshot, dict) or set(snapshot) != required:
            raise StorageError("invalid Chapter Summary rollup snapshot envelope")
        manifest = snapshot.get("manifest")
        if not isinstance(manifest, dict) or manifest.get("manifest_version") != 2:
            raise StorageError("unsupported Chapter Summary rollup manifest version")
        if manifest.get("policy") != "scene_summary_rollup":
            raise StorageError("invalid Chapter Summary rollup policy")
        supplied_hash = snapshot.get("manifest_hash")
        actual_hash = hashlib.sha256(self._memory_json_bytes(manifest)).hexdigest()
        if not isinstance(supplied_hash, str) or supplied_hash != actual_hash:
            raise StorageError("Chapter Summary rollup manifest hash mismatch")
        if snapshot.get("model_call_required") is not False or snapshot.get("chapter_projection_created") is not False:
            raise StorageError("Chapter Summary rollup snapshot has unsupported side-effect flags")
        rebuilt = self.build_chapter_scene_summary_rollup_manifest(
            manifest.get("branch_uid"), manifest.get("chapter_uid"),
            manifest.get("source_state_version"), manifest.get("summary_kind"))
        if (rebuilt["manifest_hash"] != supplied_hash
                or rebuilt["manifest"] != manifest
                or rebuilt["source_content"] != snapshot.get("source_content")
                or rebuilt["mode"] != snapshot.get("mode")):
            raise VersionConflict("Chapter Summary rollup sources changed after manifest creation")
        return True

    def build_chapter_summary_manifest(self, branch_uid, chapter_uid, expected_version):
        """Build a deterministic snapshot of every currently visible accepted scene.

        This is the source contract for a future Chapter Summary aggregate task.
        It deliberately does not enqueue work or manufacture a chapter Draft.
        Callers must persist the returned manifest in the same transaction as
        any future queue insert, then revalidate it before projection writes.
        """
        if expected_version is None:
            raise VersionConflict("expected_version is mandatory")
        if self.get_state_version(branch_uid) != int(expected_version):
            raise VersionConflict("branch state changed before Chapter Summary manifest")
        if not self._writing_object_belongs(branch_uid, "chapter", chapter_uid):
            raise StorageError("chapter does not belong to branch story")
        chapter_state = self.db.query(
            "SELECT lifecycle_state FROM writing_object_state "
            "WHERE branch_uid=? AND object_type='chapter' AND object_uid=?",
            (branch_uid, chapter_uid))
        if chapter_state and chapter_state[0]["lifecycle_state"] != "active":
            raise VersionConflict("Chapter Summary target is not active")
        scenes = self._chapter_summary_scene_rows(branch_uid,chapter_uid)
        entries = []
        sections = []
        for scene in scenes:
            # A branch-tombstoned scene was merged away and is not part of the
            # visible manuscript aggregate. Missing state is not silently skipped.
            if scene["lifecycle_state"] == "tombstoned":
                continue
            if scene["lifecycle_state"] != "active" or not scene["accepted_draft_uid"]:
                raise VersionConflict(
                    "Chapter Summary requires an active accepted Draft for every visible scene")
            drafts = self.db.query(
                "SELECT content,content_hash,status FROM writing_scene_drafts "
                "WHERE branch_uid=? AND scene_uid=? AND draft_uid=?",
                (branch_uid, scene["scene_uid"], scene["accepted_draft_uid"]))
            if not drafts or drafts[0]["status"] != "accepted":
                raise VersionConflict("Chapter Summary scene pointer is not an accepted Draft")
            draft = drafts[0]
            actual_hash = hashlib.sha256(draft["content"].encode("utf-8")).hexdigest()
            if actual_hash != draft["content_hash"]:
                raise StorageError("Chapter Summary scene Draft content hash mismatch")
            entries.append({
                "scene_uid": scene["scene_uid"],
                "order_index": int(scene["order_index"]),
                "draft_uid": scene["accepted_draft_uid"],
                "content_hash": actual_hash,
            })
            sections.append("## Scene %s\n%s" % (scene["scene_uid"], draft["content"]))
        if not entries:
            raise VersionConflict("Chapter Summary requires at least one visible accepted scene")
        manifest = {
            "manifest_version": 1,
            "branch_uid": branch_uid,
            "chapter_uid": chapter_uid,
            "source_state_version": int(expected_version),
            "scenes": entries,
        }
        manifest_hash = hashlib.sha256(
            self._memory_json_bytes(manifest)).hexdigest()
        source_content = "\n\n".join(sections)
        snapshot = {
            "manifest": manifest,
            "manifest_hash": manifest_hash,
            "source_content": source_content,
        }
        encoded = self._memory_json_bytes(snapshot)
        if self._memory_json_depth(snapshot) > self.MEMORY_JSON_MAX_DEPTH or len(encoded) > self.MEMORY_INPUT_MAX_BYTES:
            raise StorageError("Chapter Summary aggregate exceeds durable queue limits")
        return snapshot

    def enqueue_summary_generation(self, branch_uid, target_type, target_uid, draft_uid,
                                   expected_version, summary_kind="detailed",
                                   profile_id="summary", profile_version="1"):
        """Queue an immutable snapshot of the current accepted scene/chapter Draft."""
        if target_type not in ("scene", "chapter") or summary_kind not in ("one_line", "detailed"):
            raise StorageError("Summary target must be scene/chapter and kind one_line/detailed")
        if not profile_id or len(str(profile_id)) > 120 or not profile_version or len(str(profile_version)) > 80:
            raise StorageError("invalid Summary profile identity")
        from novelforge_runtime.providers import load_provider_config, provider_config_fingerprint
        config = load_provider_config()
        pin = {"provider_id": str(config["id"]), "provider_type": str(config["type"]), "model_id": str(config["model"]),
               "config_fingerprint": provider_config_fingerprint(config), "provider_config_version": 1, "pin_policy": "strict"}
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != int(expected_version):
                raise VersionConflict("branch state changed before Summary enqueue")
            if self._summary_taint_blocks(branch_uid, int(expected_version)):
                raise StorageError("Summary enqueue is blocked by branch Summary taint")
            table, owner = (("writing_scene_drafts", "scene_uid") if target_type == "scene" else ("writing_chapter_drafts", "chapter_uid"))
            drafts = self.db.query("SELECT content,content_hash,status FROM %s WHERE branch_uid=? AND %s=? AND draft_uid=?" % (table, owner), (branch_uid, target_uid, draft_uid))
            state = self.db.query("SELECT accepted_draft_uid,lifecycle_state FROM writing_object_state WHERE branch_uid=? AND object_type=? AND object_uid=?", (branch_uid, target_type, target_uid))
            if not drafts or not state or drafts[0]["status"] != "accepted" or state[0]["lifecycle_state"] != "active" or state[0]["accepted_draft_uid"] != draft_uid:
                raise VersionConflict("Summary source is not the current accepted Draft")
            draft = drafts[0]
            digest = hashlib.sha256(draft["content"].encode("utf-8")).hexdigest()
            if draft["content_hash"] != digest: raise StorageError("accepted Draft content hash mismatch")
            if not self.summary_source_policy_allows_egress(branch_uid, target_type, draft_uid):
                raise StorageError("Summary source is blocked by Source Policy")
            snapshot = {"source_content": draft["content"], "source_draft_uid": draft_uid, "source_content_hash": digest,
                        "target_type": target_type, "target_uid": target_uid, "summary_kind": summary_kind,
                        "profile_id": str(profile_id), "profile_version": str(profile_version)}
            encoded = self._memory_json_bytes(snapshot)
            if self._memory_json_depth(snapshot) > self.MEMORY_JSON_MAX_DEPTH or len(encoded) > self.MEMORY_INPUT_MAX_BYTES:
                raise StorageError("Summary input exceeds durable queue limits")
            identity = {"branch_uid": branch_uid, "task_type": "generate_summary", "task_schema_version": 1,
                        "result_schema_version": 1, "target_type": target_type, "target_uid": target_uid,
                        "source_draft_uid": draft_uid, "source_draft_hash": digest, "source_content_hash": digest,
                        "source_state_version": int(expected_version), "summary_kind": summary_kind,
                        "profile_id": str(profile_id), "profile_version": str(profile_version), **pin}
            key = sha256(identity)
            existing = self.db.query("SELECT task_uid,status FROM memory_outbox WHERE idempotency_key=?", (key,))
            if existing:
                self.db.commit()
                return {"created": False, "task_uid": existing[0]["task_uid"], "status": existing[0]["status"], "idempotency_key": key}
            uid, now = "mtask-" + uuid.uuid4().hex, now_ts()
            self.db.exec("INSERT INTO memory_outbox (task_uid,branch_uid,source_message_uid,source_swipe_uid,source_revision,source_content_hash,source_state_version,task_type,task_schema_version,result_schema_version,target_type,target_uid,source_draft_uid,source_draft_hash,profile_id,profile_version,provider_id,provider_type,model_id,config_fingerprint,provider_config_version,pin_policy,idempotency_key,input_payload,input_hash,status,attempts,max_attempts,available_at,created_at,updated_at) VALUES (?,?,NULL,NULL,NULL,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',0,5,?,?,?)",
                (uid, branch_uid, digest, int(expected_version), "generate_summary", 1, 1, target_type, target_uid, draft_uid, digest,
                 str(profile_id), str(profile_version), pin["provider_id"], pin["provider_type"], pin["model_id"], pin["config_fingerprint"],
                 pin["provider_config_version"], pin["pin_policy"], key, encoded.decode("utf-8"), hashlib.sha256(encoded).hexdigest(), now, now, now))
            self.db.commit()
            return {"created": True, "task_uid": uid, "status": "pending", "idempotency_key": key}
        except Exception:
            self.db.rollback()
            raise

    def _chapter_synopsis_source_is_current(self, task):
        """Rebuild the live manifest; never trust the queued source text alone."""
        try:
            payload = task["input_payload"]
            raw = payload.encode("utf-8") if isinstance(payload, str) else self._memory_json_bytes(payload)
            if len(raw) > self.MEMORY_INPUT_MAX_BYTES or hashlib.sha256(raw).hexdigest() != task["input_hash"]:
                return False
            if isinstance(payload, str):
                payload = json.loads(payload)
            manifest = payload["manifest"]
            if (task["target_type"] != "chapter"
                    or task["target_uid"] != manifest["chapter_uid"]
                    or task["branch_uid"] != manifest["branch_uid"]
                    or task["source_content_hash"] != payload["manifest_hash"]
                    or int(task["source_state_version"]) != manifest["source_state_version"]):
                return False
            current_version = self.get_state_version(task["branch_uid"])
            summary_kind = payload["summary_kind"]
            if summary_kind not in ("one_line","detailed"):
                return False
            rebuilt = self._build_chapter_scene_summary_rollup_manifest_snapshot(
                task["branch_uid"], task["target_uid"], current_version,
                summary_kind)
            # The original payload/hash remain immutable provenance. Compare
            # every live source field except the branch-wide audit counter.
            if hashlib.sha256(self._memory_json_bytes(manifest)).hexdigest() != payload["manifest_hash"]:
                return False
            original_identity = {k: v for k, v in manifest.items() if k != "source_state_version"}
            live_identity = {k: v for k, v in rebuilt["manifest"].items() if k != "source_state_version"}
            return (payload.get("mode") == "scene_summary_rollup"
                    and payload.get("model_call_required") is True
                    and payload.get("chapter_projection_created") is False
                    and len(manifest["scenes"]) >= 2
                    and live_identity == original_identity
                    and rebuilt["source_content"] == payload["source_content"])
        except (KeyError, TypeError, ValueError, StorageError, VersionConflict):
            return False

    def enqueue_chapter_llm_synopsis(self, branch_uid, chapter_uid, expected_version,
                                     summary_kind="detailed", profile_id="summary",
                                     profile_version="1"):
        """Explicitly queue one provider-pinned synopsis, independent of auto-dispatch."""
        from novelforge_runtime.providers import load_provider_config
        if (not isinstance(profile_id, str) or not profile_id.strip() or len(profile_id)>120
                or not isinstance(profile_version, str) or not profile_version.strip()
                or len(profile_version)>80):
            raise StorageError("missing or invalid synopsis profile identity")
        config = load_provider_config()
        self.db.begin()
        try:
            result = self._enqueue_chapter_llm_synopsis_in_transaction(
                branch_uid, chapter_uid, expected_version, summary_kind,
                profile_id, profile_version, config)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def _complete_chapter_llm_synopsis(self, task_uid, lease_token, result, now):
        """Persist synopsis as immutable completed outbox result, atomically fenced."""
        from .contracts.chapter_summary import decode_chapter_synopsis
        try:
            encoded = self._memory_json_bytes(result)
            decoded = decode_chapter_synopsis(encoded, max_bytes=self.MEMORY_RESULT_MAX_BYTES, max_chars=self.SUMMARY_MAX_CHARS)
        except (TypeError, ValueError) as exc:
            # Existing quarantine API fences by active lease.
            if not self.quarantine_memory_task(task_uid, lease_token, "invalid synopsis: " + str(exc), now=now):
                raise VersionConflict("synopsis lease expired or replaced")
            return {"status": "quarantined", "task_uid": task_uid}
        self.db.begin()
        try:
            rows = self.db.query("SELECT * FROM memory_outbox WHERE task_uid=? AND task_type=? "
                                 "AND status='leased' AND lease_token=? AND lease_expires_at>? AND hard_deadline_at>?",
                                 (task_uid, self.MEMORY_TASK_CHAPTER_SYNOPSIS, lease_token, now, now))
            if not rows:
                raise VersionConflict("synopsis lease expired or replaced")
            task = dict(rows[0])
            if self._quarantine_invalid_leased_input(task, lease_token, now):
                self.db.commit()
                return {"status": "quarantined", "task_uid": task_uid}
            if not self._memory_task_source_is_current(task):
                self.db.exec("UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
                             "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,last_error='synopsis source changed',updated_at=? "
                             "WHERE task_uid=? AND status='leased' AND lease_token=?", (now, now, task_uid, lease_token))
                self.db.commit()
                return {"status": "cancelled", "task_uid": task_uid}
            if (decoded.source_manifest_hash != task["source_content_hash"]
                    or decoded.generator_version != task["model_id"]
                    or decoded.profile_version != task["profile_version"]):
                self.db.exec("UPDATE memory_outbox SET status='quarantined',lease_token=NULL,lease_expires_at=NULL,"
                             "hard_deadline_at=NULL,heartbeat_at=NULL,quarantine_reason='synopsis identity mismatch',updated_at=? "
                             "WHERE task_uid=? AND status='leased' AND lease_token=?", (now, task_uid, lease_token))
                self.db.commit()
                return {"status": "quarantined", "task_uid": task_uid}
            cur = self.db.exec("UPDATE memory_outbox SET status='completed',result_payload=?,result_hash=?,"
                               "completed_at=?,lease_token=NULL,lease_expires_at=NULL,hard_deadline_at=NULL,heartbeat_at=NULL,updated_at=? "
                               "WHERE task_uid=? AND status='leased' AND lease_token=?",
                               (encoded.decode("utf-8"), hashlib.sha256(encoded).hexdigest(), now, now, task_uid, lease_token))
            if cur.rowcount != 1:
                raise VersionConflict("synopsis lease changed")
            self.db.commit()
            return {"status": "completed", "task_uid": task_uid, "synopsis": dict(result)}
        except Exception:
            self.db.rollback()
            raise

    def get_current_chapter_llm_synopsis(self, task_uid):
        """Read completed durable result only while its source manifest remains current."""
        rows = self.db.query("SELECT * FROM memory_outbox WHERE task_uid=? AND task_type=? AND status='completed'",
                             (task_uid, self.MEMORY_TASK_CHAPTER_SYNOPSIS))
        if not rows or not self._memory_task_source_is_current(dict(rows[0])):
            return None
        return json.loads(rows[0]["result_payload"])

    def _validated_queue_input(self, task):
        """Validate bounded durable bytes before task-specific source lookup."""
        raw = task["input_payload"]
        if not isinstance(raw, str):
            raise ValueError("input payload must be text")
        encoded = raw.encode("utf-8")
        if len(encoded) > self.MEMORY_INPUT_MAX_BYTES:
            raise ValueError("input payload exceeds limit")
        if not hmac.compare_digest(hashlib.sha256(encoded).hexdigest(), task["input_hash"]):
            raise ValueError("input payload hash mismatch")
        payload = json.loads(raw)
        if not isinstance(payload, dict) or self._memory_json_depth(payload) > self.MEMORY_JSON_MAX_DEPTH:
            raise ValueError("invalid input payload shape")
        if task["task_type"] == "generate_summary":
            # Hash integrity alone does not bind the worker's input to the
            # independently stored immutable task identity. Validate both before
            # dispatch, retry, or publication.
            expected = {
                "target_type": task["target_type"],
                "target_uid": task["target_uid"],
                "source_draft_uid": task["source_draft_uid"],
                "source_content_hash": task["source_draft_hash"],
                "profile_id": task["profile_id"],
                "profile_version": task["profile_version"],
            }
            if any(payload.get(k) != v for k, v in expected.items()):
                raise ValueError("Summary input identity mismatch")
            if (task["source_content_hash"] != task["source_draft_hash"]
                    or payload.get("summary_kind") not in ("one_line", "detailed")):
                raise ValueError("Summary input source mismatch")
            content = payload.get("source_content")
            if not isinstance(content, str) or hashlib.sha256(content.encode("utf-8")).hexdigest() != task["source_draft_hash"]:
                raise ValueError("Summary input content hash mismatch")
        return payload

    def _quarantine_invalid_leased_input(self, task, lease_token, now):
        """Fail closed on damaged durable input; caller owns the write transaction."""
        try:
            self._validated_queue_input(task)
            return False
        except (KeyError, TypeError, ValueError, RecursionError, UnicodeError):
            cur = self.db.exec(
                "UPDATE memory_outbox SET status='quarantined',lease_token=NULL,"
                "lease_expires_at=NULL,hard_deadline_at=NULL,heartbeat_at=NULL,"
                "quarantine_reason='invalid input payload',last_error='invalid input payload',updated_at=? "
                "WHERE task_uid=? AND status='leased' AND lease_token=?",
                (now, task["task_uid"], lease_token))
            if cur.rowcount != 1:
                raise VersionConflict("lease changed during input quarantine")
            return True

    def claim_memory_task(self, now=None):
        """Claim one current task using BEGIN IMMEDIATE and a unique lease token."""
        now = now_ts() if now is None else int(now)
        self.db.begin()
        try:
            expired = self.db.query(
                "SELECT * FROM memory_outbox WHERE status='leased' AND (lease_expires_at<=? OR hard_deadline_at<=?) ORDER BY MIN(COALESCE(lease_expires_at,hard_deadline_at),COALESCE(hard_deadline_at,lease_expires_at)),created_at,task_uid",
                (now, now))
            for row in expired:
                try:
                    self._validated_queue_input(dict(row))
                except (KeyError, TypeError, ValueError, RecursionError, UnicodeError):
                    self.db.exec(
                        "UPDATE memory_outbox SET status='quarantined',lease_token=NULL,lease_expires_at=NULL,"
                        "hard_deadline_at=NULL,heartbeat_at=NULL,quarantine_reason='invalid input payload',"
                        "last_error='invalid input payload',updated_at=? WHERE task_uid=? AND status='leased' AND lease_token=?",
                        (now, row["task_uid"], row["lease_token"]))
                    continue
                # Expiry must not turn obsolete work back into a retry. Recheck
                # source identity while holding the same writer lock as the lease.
                if not self._memory_task_source_is_current(dict(row)):
                    self.db.exec(
                        "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
                        "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,last_error='source lifecycle/version changed',updated_at=? "
                        "WHERE task_uid=? AND status='leased' AND lease_token=?",
                        (now, now, row["task_uid"], row["lease_token"]))
                    continue
                if int(row["attempts"]) >= self.MEMORY_MAX_ATTEMPTS:
                    self.db.exec(
                        "UPDATE memory_outbox SET status='quarantined',lease_token=NULL,lease_expires_at=NULL,"
                        "hard_deadline_at=NULL,heartbeat_at=NULL,quarantine_reason='lease expired after maximum attempts',"
                        "last_error='lease expired',updated_at=? WHERE task_uid=? AND status='leased'",
                        (now, row["task_uid"]))
                else:
                    delay = self._memory_backoff(row["task_uid"], row["attempts"])
                    self.db.exec(
                        "UPDATE memory_outbox SET status='retry_wait',lease_token=NULL,lease_expires_at=NULL,"
                        "hard_deadline_at=NULL,heartbeat_at=NULL,available_at=?,last_error='lease expired',updated_at=? "
                        "WHERE task_uid=? AND status='leased'",
                        (now + delay, now, row["task_uid"]))
            candidates = self.db.query(
                "SELECT * FROM memory_outbox WHERE status IN ('pending','retry_wait') AND available_at<=? "
                "ORDER BY available_at,created_at,task_uid", (now,))
            selected = None
            for row in candidates:
                task = dict(row)
                # Validate durable bytes before source lookup.
                try:
                    payload = self._validated_queue_input(task)
                except (KeyError, TypeError, ValueError, RecursionError, UnicodeError):
                    self.db.exec(
                        "UPDATE memory_outbox SET status='quarantined',quarantine_reason='invalid input payload',"
                        "last_error='invalid input payload',updated_at=? WHERE task_uid=? "
                        "AND status IN ('pending','retry_wait')", (now, task["task_uid"]))
                    continue
                if not self._memory_task_source_is_current(task):
                    self.db.exec(
                        "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
                        "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,last_error='source lifecycle/version changed',updated_at=? "
                        "WHERE task_uid=? AND status IN ('pending','retry_wait')",
                        (now, now, task["task_uid"]))
                    continue
                selected = task
                break
            if selected is None:
                self.db.commit()
                return None
            token = uuid.uuid4().hex
            self.db.exec(
                "UPDATE memory_outbox SET status='leased',attempts=attempts+1,lease_token=?,"
                "lease_expires_at=?,hard_deadline_at=?,heartbeat_at=?,updated_at=? "
                "WHERE task_uid=? AND status IN ('pending','retry_wait')",
                (token, now + self.MEMORY_LEASE_SECONDS, now + self.MEMORY_HARD_TIMEOUT_SECONDS, now, now, selected["task_uid"]))
            claimed = dict(self.db.query(
                "SELECT * FROM memory_outbox WHERE task_uid=?", (selected["task_uid"],))[0])
            claimed["input_payload"] = payload
            claimed["lease_token"] = token
            self.db.commit()
            return claimed
        except Exception:
            self.db.rollback()
            raise

    def heartbeat_memory_task(self, task_uid, lease_token, now=None):
        now = now_ts() if now is None else int(now)
        self.db.begin()
        try:
            rows = self.db.query(
                "SELECT * FROM memory_outbox WHERE task_uid=? AND status='leased' "
                "AND lease_token=? AND lease_expires_at>? AND hard_deadline_at>?", (task_uid, lease_token, now, now))
            if not rows:
                self.db.commit()
                return False
            task = dict(rows[0])
            if self._quarantine_invalid_leased_input(task, lease_token, now):
                self.db.commit()
                return False
            if not self._memory_task_source_is_current(task):
                self.db.exec(
                    "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
                    "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,last_error='source lifecycle/version changed',updated_at=? "
                    "WHERE task_uid=? AND status='leased' AND lease_token=?",
                    (now, now, task_uid, lease_token))
                self.db.commit()
                return False
            self.db.exec(
                "UPDATE memory_outbox SET lease_expires_at=MIN(?,hard_deadline_at),heartbeat_at=?,updated_at=? "
                "WHERE task_uid=? AND status='leased' AND lease_token=? AND lease_expires_at>? AND hard_deadline_at>?",
                (now + self.MEMORY_LEASE_SECONDS, now, now, task_uid, lease_token, now, now))
            self.db.commit()
            return True
        except Exception:
            self.db.rollback()
            raise

    def retry_memory_task(self, task_uid, lease_token, error, now=None):
        now = now_ts() if now is None else int(now)
        message = str(error or "worker failure")[:1000]
        self.db.begin()
        try:
            rows = self.db.query(
                "SELECT * FROM memory_outbox WHERE task_uid=? AND status='leased' "
                "AND lease_token=? AND lease_expires_at>? AND hard_deadline_at>?", (task_uid, lease_token, now, now))
            if not rows:
                self.db.commit()
                return False
            task = dict(rows[0])
            if self._quarantine_invalid_leased_input(task, lease_token, now):
                self.db.commit()
                return False
            # A failed provider call must not reschedule obsolete work.
            # Source validation and cancellation share the writer transaction.
            if not self._memory_task_source_is_current(task):
                cur = self.db.exec(
                    "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
                    "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,"
                    "last_error='source lifecycle/version changed',updated_at=? "
                    "WHERE task_uid=? AND status='leased' AND lease_token=? "
                    "AND lease_expires_at>? AND hard_deadline_at>?",
                    (now, now, task_uid, lease_token, now, now))
                if cur.rowcount != 1:
                    raise VersionConflict("lease changed during retry cancellation")
                self.db.commit()
                return False
            attempts = int(task["attempts"])
            if attempts >= self.MEMORY_MAX_ATTEMPTS:
                self.db.exec(
                    "UPDATE memory_outbox SET status='quarantined',lease_token=NULL,lease_expires_at=NULL,hard_deadline_at=NULL,"
                    "heartbeat_at=NULL,quarantine_reason=?,last_error=?,updated_at=? "
                    "WHERE task_uid=? AND status='leased' AND lease_token=?",
                    (message, message, now, task_uid, lease_token))
            else:
                self.db.exec(
                    "UPDATE memory_outbox SET status='retry_wait',lease_token=NULL,lease_expires_at=NULL,hard_deadline_at=NULL,"
                    "heartbeat_at=NULL,available_at=?,last_error=?,updated_at=? "
                    "WHERE task_uid=? AND status='leased' AND lease_token=?",
                    (now + self._memory_backoff(task_uid, attempts), message, now, task_uid, lease_token))
            self.db.commit()
            return True
        except Exception:
            self.db.rollback()
            raise

    def quarantine_memory_task(self, task_uid, lease_token, reason, now=None):
        now = now_ts() if now is None else int(now)
        reason = str(reason or "invalid worker result")[:1000]
        self.db.begin()
        try:
            cur = self.db.exec(
                "UPDATE memory_outbox SET status='quarantined',lease_token=NULL,lease_expires_at=NULL,hard_deadline_at=NULL,"
                "heartbeat_at=NULL,quarantine_reason=?,last_error=?,updated_at=? "
                "WHERE task_uid=? AND status='leased' AND lease_token=? AND lease_expires_at>? AND hard_deadline_at>?",
                (reason, reason, now, task_uid, lease_token, now, now))
            self.db.commit()
            return cur.rowcount == 1
        except Exception:
            self.db.rollback()
            raise


    def complete_memory_task(self, task_uid, lease_token, result, now=None):
        """Atomically persist Summary + completion, or Candidate proposals + completion."""
        now = now_ts() if now is None else int(now)
        hint = self.db.query("SELECT task_type FROM memory_outbox WHERE task_uid=?", (task_uid,))
        if not hint: raise VersionConflict("memory task does not exist")
        kind = hint[0]["task_type"]
        if kind == self.MEMORY_TASK_CHAPTER_SYNOPSIS:
            return self._complete_chapter_llm_synopsis(task_uid, lease_token, result, now)
        if kind == "generate_summary":
            keys = {"summary_kind", "summary_text", "source_draft_uid", "source_content_hash"}
            if not isinstance(result, dict) or set(result) != keys: raise StorageError("invalid Summary result schema")
            if result["summary_kind"] not in ("one_line", "detailed") or not isinstance(result["summary_text"], str): raise StorageError("invalid Summary result fields")
            if not isinstance(result["source_draft_uid"], str) or not isinstance(result["source_content_hash"], str): raise StorageError("invalid Summary source identity")
            if not result["summary_text"].strip() or len(result["summary_text"]) > self.SUMMARY_MAX_CHARS: raise StorageError("Summary result text exceeds allowed bounds")
        elif kind == "extract_proposals_from_candidate":
            if not isinstance(result, dict) or set(result) - {"records", "rationale"} or "records" not in result or not isinstance(result["records"], list): raise StorageError("invalid Candidate extraction result schema")
            self._validate_canon_records(result["records"])
        else: raise StorageError("unsupported memory task type")
        if self._memory_json_depth(result) > self.MEMORY_JSON_MAX_DEPTH: raise StorageError("worker result JSON exceeds maximum depth 12")
        encoded = self._memory_json_bytes(result)
        if len(encoded) > self.MEMORY_RESULT_MAX_BYTES: raise StorageError("worker result exceeds 128 KiB")
        result_hash = hashlib.sha256(encoded).hexdigest()
        self.db.begin()
        try:
            rows = self.db.query("SELECT * FROM memory_outbox WHERE task_uid=? AND status='leased' AND lease_token=? AND lease_expires_at>? AND hard_deadline_at>?", (task_uid, lease_token, now, now))
            if not rows: raise VersionConflict("memory task lease is expired, replaced or no longer active")
            task = dict(rows[0])
            if self._quarantine_invalid_leased_input(task, lease_token, now):
                self.db.commit()
                return {"status": "quarantined", "task_uid": task_uid}
            if task["task_type"] != kind: raise VersionConflict("memory task type changed")
            if not self._memory_task_source_is_current(task):
                self.db.exec("UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,last_error='source lifecycle/version changed',updated_at=? WHERE task_uid=? AND status='leased' AND lease_token=?", (now, now, task_uid, lease_token))
                self.db.commit()
                return {"status": "cancelled", "task_uid": task_uid}
            if kind == "generate_summary":
                payload = json.loads(task["input_payload"])
                if result["summary_kind"] != payload.get("summary_kind") or result["source_draft_uid"] != task["source_draft_uid"] or result["source_content_hash"] != task["source_draft_hash"]:
                    raise StorageError("Summary result identity does not match immutable task source")
                # Source freshness was revalidated under this write transaction.
                # The projection API fences the current branch version, while the
                # outbox retains the original version as immutable provenance.
                current_version = self.get_state_version(task["branch_uid"])
                projection = self.put_summary_projection(
                    task["branch_uid"], task["target_type"], task["target_uid"],
                    result["summary_kind"], task["source_draft_uid"],
                    task["source_draft_hash"], current_version,
                    result["summary_text"], generator_version=task["model_id"],
                    profile_version=task["profile_version"], now=now,
                    transaction_open=True)
                completed = self.db.exec("UPDATE memory_outbox SET status='completed',result_payload=?,result_hash=?,completed_at=?,lease_token=NULL,lease_expires_at=NULL,hard_deadline_at=NULL,heartbeat_at=NULL,updated_at=? WHERE task_uid=? AND status='leased' AND lease_token=?", (encoded.decode("utf-8"), result_hash, now, now, task_uid, lease_token))
                if completed.rowcount != 1: raise VersionConflict("lease changed during Summary completion")
                if task["target_type"] == "scene":
                    if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
                        parent = self.db.query(
                            "SELECT chapter_uid FROM writing_scene_placements WHERE branch_uid=? AND scene_uid=?",
                            (task["branch_uid"],task["target_uid"]))
                    else:
                        parent = self.db.query("SELECT chapter_uid FROM writing_scenes WHERE scene_uid=?",
                                               (task["target_uid"],))
                    if parent:
                        self._schedule_chapter_rollup_in_transaction(
                            task["branch_uid"], parent[0]["chapter_uid"],
                            self.get_state_version(task["branch_uid"]), result["summary_kind"])
                self.db.commit()
                return {"status": "completed", "task_uid": task_uid, "summary": projection}
            draft = self._proposal_source_draft(task["branch_uid"], task["target_type"], task["target_uid"], task["source_draft_uid"])
            if draft["content_hash"] != task["source_draft_hash"] or hashlib.sha256(draft["content"].encode("utf-8")).hexdigest() != task["source_draft_hash"]: raise StorageError("Candidate changed or failed its immutable content hash")
            proposals = self._insert_canon_proposals(task["branch_uid"], task["target_type"], task["target_uid"], task["source_draft_uid"], list(enumerate(result["records"])), int(task["source_state_version"]), "memory-worker", str(result.get("rationale") or "Extracted from immutable Candidate")[:1000], transaction_open=True)
            completed = self.db.exec("UPDATE memory_outbox SET status='completed',result_payload=?,result_hash=?,completed_at=?,lease_token=NULL,lease_expires_at=NULL,hard_deadline_at=NULL,heartbeat_at=NULL,updated_at=? WHERE task_uid=? AND status='leased' AND lease_token=?", (encoded.decode("utf-8"), result_hash, now, now, task_uid, lease_token))
            if completed.rowcount != 1: raise VersionConflict("lease changed during completion")
            self.db.commit()
            return {"status": "completed", "task_uid": task_uid, "proposals": proposals["created"], "created_count": proposals["count"], "existing_count": proposals["existing"]}
        except Exception:
            self.db.rollback()
            raise

    def cancel_stale_memory_tasks(self, branch_uid=None, now=None):
        """Cancel pending/leased tasks whose immutable source envelope is stale."""
        now = now_ts() if now is None else int(now)
        self.db.begin()
        try:
            sql = "SELECT * FROM memory_outbox WHERE status IN ('pending','retry_wait','leased')"
            params = ()
            if branch_uid is not None:
                sql += " AND branch_uid=?"
                params = (branch_uid,)
            rows = self.db.query(sql, params)
            cancelled = 0
            for row in rows:
                task = dict(row)
                if self._memory_task_source_is_current(task):
                    continue
                cur = self.db.exec(
                    "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
                    "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,last_error='source lifecycle/version changed',updated_at=? "
                    "WHERE task_uid=? AND status IN ('pending','retry_wait','leased')",
                    (now, now, task["task_uid"]))
                cancelled += cur.rowcount
            self.db.commit()
            return cancelled
        except Exception:
            self.db.rollback()
            raise

    def replay_quarantined_memory_task(self, task_uid, actor="admin", now=None):
        """Create a new auditable task generation from a quarantined task."""
        now = now_ts() if now is None else int(now)
        actor = str(actor or "").strip()
        if not actor or len(actor) > 120:
            raise StorageError("replay actor must be 1..120 characters")
        self.db.begin()
        try:
            rows = self.db.query(
                "SELECT * FROM memory_outbox WHERE task_uid=? AND status='quarantined'",
                (task_uid,))
            if not rows:
                raise StorageError("only quarantined memory tasks can be replayed")
            original = dict(rows[0])
            # Replay must never create a fresh generation from corrupted bytes.
            # Keep the original quarantined row unchanged and roll back on failure.
            try:
                self._validated_queue_input(original)
            except (KeyError, TypeError, ValueError, RecursionError, UnicodeError) as exc:
                raise StorageError("quarantined task input integrity check failed; replay refused") from exc
            if not self._memory_task_source_is_current(original):
                raise VersionConflict("quarantined task source is stale; replay is not permitted")
            replay_uid = "mtask-" + uuid.uuid4().hex
            # Explicit replay is the only automatic rebind path for legacy tasks.
            # Strictly pinned tasks retain their original provider identity.
            provider_pin = {
                "provider_id": original["provider_id"],
                "provider_type": original["provider_type"],
                "model_id": original["model_id"],
                "config_fingerprint": original["config_fingerprint"],
                "provider_config_version": original["provider_config_version"],
                "pin_policy": original["pin_policy"],
            }
            if original["pin_policy"] != "strict":
                from novelforge_runtime.providers import load_provider_config, provider_config_fingerprint
                active = load_provider_config()
                provider_pin = {
                    "provider_id": str(active["id"]), "provider_type": str(active["type"]),
                    "model_id": str(active["model"]),
                    "config_fingerprint": provider_config_fingerprint(active),
                    "provider_config_version": 1, "pin_policy": "strict",
                }
            replay_key = sha256({
                "replay_of": task_uid, "replay_uid": replay_uid,
                "original_idempotency_key": original["idempotency_key"],
                **provider_pin,
            })
            self.db.exec(
                "INSERT INTO memory_outbox "
                "(task_uid,replay_of_task_uid,replay_actor,branch_uid,source_message_uid,source_swipe_uid,"
                "source_revision,source_content_hash,source_state_version,task_type,task_schema_version,"
                "result_schema_version,target_type,target_uid,source_draft_uid,source_draft_hash,profile_id,"
                "profile_version,provider_id,provider_type,model_id,config_fingerprint,provider_config_version,pin_policy,idempotency_key,input_payload,input_hash,status,attempts,max_attempts,"
                "available_at,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',0,5,?,?,?)",
                (replay_uid, task_uid, actor, original["branch_uid"], original["source_message_uid"],
                 original["source_swipe_uid"], original["source_revision"], original["source_content_hash"],
                 original["source_state_version"], original["task_type"], original["task_schema_version"],
                 original["result_schema_version"], original["target_type"], original["target_uid"],
                 original["source_draft_uid"], original["source_draft_hash"], original["profile_id"],
                 original["profile_version"], provider_pin["provider_id"], provider_pin["provider_type"], provider_pin["model_id"], provider_pin["config_fingerprint"], provider_pin["provider_config_version"], provider_pin["pin_policy"], replay_key, original["input_payload"], original["input_hash"],
                 now, now, now))
            self.db.commit()
            return {"created": True, "task_uid": replay_uid, "replay_of_task_uid": task_uid,
                    "status": "pending", "idempotency_key": replay_key}
        except Exception:
            self.db.rollback()
            raise

    def purge_memory_outbox(self, now=None):
        """Purge terminal rows only after their approved retention windows."""
        now = now_ts() if now is None else int(now)
        self.db.begin()
        try:
            completed = self.db.exec(
                "DELETE FROM memory_outbox WHERE status='completed' AND completed_at<=?",
                (now - self.MEMORY_COMPLETED_RETENTION,)).rowcount
            cancelled = self.db.exec(
                "DELETE FROM memory_outbox WHERE status='cancelled' AND cancelled_at<=?",
                (now - self.MEMORY_CANCELLED_RETENTION,)).rowcount
            quarantined = self.db.exec(
                "DELETE FROM memory_outbox WHERE status='quarantined' AND updated_at<=? "
                "AND NOT EXISTS (SELECT 1 FROM memory_outbox child WHERE child.replay_of_task_uid=memory_outbox.task_uid)",
                (now - self.MEMORY_QUARANTINE_RETENTION,)).rowcount
            self.db.commit()
            return {"completed": completed, "cancelled": cancelled, "quarantined": quarantined}
        except Exception:
            self.db.rollback()
            raise
