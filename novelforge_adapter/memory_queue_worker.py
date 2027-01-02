"""Memory queue worker lifecycle methods (extracted from memory_queue.py)."""
from .common import *
import hmac


class MemoryQueueWorkerMixin:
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
                hard_deadline_expired = (
                    row["hard_deadline_at"] is not None
                    and int(row["hard_deadline_at"]) <= now
                )
                if int(row["attempts"]) >= self.MEMORY_MAX_ATTEMPTS or hard_deadline_expired:
                    reason = ("hard deadline expired" if hard_deadline_expired
                              else "lease expired after maximum attempts")
                    self.db.exec(
                        "UPDATE memory_outbox SET status='quarantined',lease_token=NULL,lease_expires_at=NULL,"
                        "hard_deadline_at=NULL,heartbeat_at=NULL,quarantine_reason=?,last_error=?,updated_at=? "
                        "WHERE task_uid=? AND status='leased' AND lease_token=?",
                        (reason, reason, now, row["task_uid"], row["lease_token"]))
                else:
                    delay = self._memory_backoff(row["task_uid"], row["attempts"])
                    self.db.exec(
                        "UPDATE memory_outbox SET status='retry_wait',lease_token=NULL,lease_expires_at=NULL,"
                        "hard_deadline_at=NULL,heartbeat_at=NULL,available_at=?,last_error='lease expired',updated_at=? "
                        "WHERE task_uid=? AND status='leased' AND lease_token=?",
                        (now + delay, now, row["task_uid"], row["lease_token"]))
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
                projection = self._put_summary_projection_in_current_tx(
                    task["branch_uid"], task["target_type"], task["target_uid"],
                    result["summary_kind"], task["source_draft_uid"],
                    task["source_draft_hash"], current_version,
                    result["summary_text"], generator_version=task["model_id"],
                    profile_version=task["profile_version"], now=now,
                    schedule_rollup=False)
                completed = self.db.exec("UPDATE memory_outbox SET status='completed',result_payload=?,result_hash=?,completed_at=?,lease_token=NULL,lease_expires_at=NULL,hard_deadline_at=NULL,heartbeat_at=NULL,updated_at=? WHERE task_uid=? AND status='leased' AND lease_token=?", (encoded.decode("utf-8"), result_hash, now, now, task_uid, lease_token))
                if completed.rowcount != 1: raise VersionConflict("lease changed during Summary completion")
                if task["target_type"] == "scene":
                    if self._has_scene_placements():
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
            proposals = self._insert_canon_proposals_in_current_tx(task["branch_uid"], task["target_type"], task["target_uid"], task["source_draft_uid"], list(enumerate(result["records"])), int(task["source_state_version"]), "memory-worker", str(result.get("rationale") or "Extracted from immutable Candidate")[:1000])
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
