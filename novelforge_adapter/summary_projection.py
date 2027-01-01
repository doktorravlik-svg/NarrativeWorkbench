"""One-line and Detailed summary projections over accepted writing drafts."""
from .common import *


class SummaryProjectionMixin:
    SUMMARY_MAX_CHARS = 24000

    def _invalidate_summary_ancestors(self, summary_uid, now):
        self.db.exec("""WITH RECURSIVE ancestors(uid) AS (
            SELECT parent_summary_uid FROM memory_summary_lineage WHERE child_summary_uid=?
            UNION
            SELECT edge.parent_summary_uid FROM memory_summary_lineage edge
            JOIN ancestors a ON edge.child_summary_uid=a.uid
        ) UPDATE memory_summaries SET status='stale',updated_at=?
          WHERE status='ready' AND summary_uid IN (SELECT uid FROM ancestors)""",
          (summary_uid, now))

    def put_summary_projection(self, branch_uid, target_type, target_uid, summary_kind,
                               source_draft_uid, source_content_hash, expected_version,
                               summary_text, generator_version="1", profile_version="1", now=None,
                               transaction_open=False, reconcile_rollup=True):
        if target_type not in ("scene", "chapter"):
            raise StorageError("summary target_type must be scene or chapter")
        if summary_kind not in ("one_line", "detailed"):
            raise StorageError("summary_kind must be one_line or detailed")
        if not isinstance(summary_text, str) or not summary_text.strip() or len(summary_text) > self.SUMMARY_MAX_CHARS:
            raise StorageError("summary_text must contain 1..24000 characters")
        now = now_ts() if now is None else int(now)
        if transaction_open:
            return self._put_summary_projection_in_current_tx(
                branch_uid, target_type, target_uid, summary_kind,
                source_draft_uid, source_content_hash, expected_version,
                summary_text, generator_version=generator_version, profile_version=profile_version,
                now=now, schedule_rollup=False, reconcile_rollup=reconcile_rollup)
        self.db.begin()
        try:
            result = self._put_summary_projection_in_current_tx(
                branch_uid, target_type, target_uid, summary_kind,
                source_draft_uid, source_content_hash, expected_version,
                summary_text, generator_version=generator_version, profile_version=profile_version,
                now=now, schedule_rollup=True, reconcile_rollup=reconcile_rollup)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def _put_summary_projection_in_current_tx(self, branch_uid, target_type, target_uid, summary_kind,
                               source_draft_uid, source_content_hash, expected_version,
                               summary_text, generator_version="1", profile_version="1", now=None,
                               schedule_rollup=True, reconcile_rollup=True):
        """Core summary projection write; caller owns transaction boundaries."""
        if not isinstance(summary_text, str) or not summary_text.strip() or len(summary_text) > self.SUMMARY_MAX_CHARS:
            raise StorageError("summary_text must contain 1..24000 characters")
        now = now_ts() if now is None else int(now)
        if self.get_state_version(branch_uid) != int(expected_version):
            raise VersionConflict("branch state changed before summary persistence")
        if self._summary_taint_blocks(branch_uid, int(expected_version)):
            raise StorageError("Summary publication is blocked by branch Summary taint")
        table, owner = (("writing_scene_drafts", "scene_uid") if target_type == "scene"
                        else ("writing_chapter_drafts", "chapter_uid"))
        rows = self.db.query("SELECT content,content_hash,status FROM %s WHERE branch_uid=? AND %s=? AND draft_uid=?" % (table, owner),
                             (branch_uid, target_uid, source_draft_uid))
        if not rows:
            raise StorageError("summary source draft not found")
        draft = rows[0]
        actual_hash = hashlib.sha256(draft["content"].encode("utf-8")).hexdigest()
        accepted_state = self.db.query(
            "SELECT accepted_draft_uid FROM writing_object_state WHERE branch_uid=? "
            "AND object_type=? AND object_uid=? AND lifecycle_state='active'",
            (branch_uid, target_type, target_uid))
        current_accepted_uid = accepted_state[0]["accepted_draft_uid"] if accepted_state else None
        if (draft["status"] != "accepted" or current_accepted_uid != source_draft_uid
                or actual_hash != source_content_hash or draft["content_hash"] != source_content_hash):
            raise VersionConflict("summary source is not the current accepted source revision")
        found = self.db.query("SELECT summary_uid,summary_text,generator_version,profile_version,status FROM memory_summaries WHERE branch_uid=? AND target_type=? AND target_uid=? AND summary_kind=? AND source_draft_uid=? AND source_content_hash=?",
                              (branch_uid,target_type,target_uid,summary_kind,source_draft_uid,source_content_hash))
        uid = found[0]["summary_uid"] if found else "nfsum-" + uuid.uuid4().hex
        if found:
            previous = found[0]
            if (previous["summary_text"] != summary_text.strip()
                or previous["generator_version"] != str(generator_version)[:80]
                or previous["profile_version"] != str(profile_version)[:80]
                or previous["status"] != "ready"):
                self._invalidate_summary_ancestors(uid, now)
            self.db.exec("UPDATE memory_summaries SET summary_text=?,source_state_version=?,generator_version=?,profile_version=?,status='ready',updated_at=? WHERE summary_uid=?",
                         (summary_text.strip(),int(expected_version),str(generator_version)[:80],str(profile_version)[:80],now,uid))
        else:
            self.db.exec("INSERT INTO memory_summaries(summary_uid,branch_uid,target_type,target_uid,summary_kind,source_draft_uid,source_content_hash,source_state_version,generator_version,profile_version,summary_text,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,'ready',?,?)",
                         (uid,branch_uid,target_type,target_uid,summary_kind,source_draft_uid,source_content_hash,int(expected_version),str(generator_version)[:80],str(profile_version)[:80],summary_text.strip(),now,now))
        # Direct/manual scene publication owns its transaction here. Worker
        # callers already reconcile after marking their task completed.
        # Keep deterministic publication atomic with this projection write.
        if target_type == "scene" and reconcile_rollup:
            if self._has_scene_placements():
                parent = self.db.query(
                    "SELECT chapter_uid FROM writing_scene_placements WHERE branch_uid=? AND scene_uid=?",
                    (branch_uid,target_uid))
                if len(parent) != 1:
                    raise StorageError("scene placement missing or ambiguous in branch")
            else:
                parent = self.db.query(
                    "SELECT chapter_uid FROM writing_scenes WHERE scene_uid=?", (target_uid,))
            if parent:
                chapter_uid = parent[0]["chapter_uid"]
                if schedule_rollup:
                    self._schedule_chapter_rollup_in_transaction(
                        branch_uid, chapter_uid, int(expected_version), summary_kind)
                # The synopsis is a separate optional LLM job; its immutable
                # manifest is built from all ready scene projections in this
                # same transaction, so no partial chapter task can escape.
                self._maybe_auto_enqueue_chapter_llm_synopsis_in_transaction(
                    branch_uid, chapter_uid, summary_kind)
        return {"summary_uid":uid,"status":"ready","summary_kind":summary_kind}

    def _get_summary_projection_rows(self, branch_uid, target_type, target_uid, summary_kind):
        if self._summary_taint_blocks(branch_uid):
            return []
        if target_type not in ("scene", "chapter") or summary_kind not in ("one_line", "detailed"):
            raise StorageError("invalid summary lookup identity")
        rows = self.db.query("SELECT * FROM memory_summaries WHERE branch_uid=? AND target_type=? AND target_uid=? AND summary_kind=? ORDER BY updated_at DESC,summary_uid DESC",
                             (branch_uid,target_type,target_uid,summary_kind))
        ready = []
        table, owner = (("writing_scene_drafts","scene_uid") if target_type == "scene"
                        else ("writing_chapter_drafts","chapter_uid"))
        accepted_state = self.db.query(
            "SELECT accepted_draft_uid FROM writing_object_state WHERE branch_uid=? "
            "AND object_type=? AND object_uid=? AND lifecycle_state='active'",
            (branch_uid, target_type, target_uid))
        current_accepted_uid = accepted_state[0]["accepted_draft_uid"] if accepted_state else None
        for row in rows:
            item = dict(row)
            source = self.db.query(
                "SELECT content,content_hash,status FROM %s WHERE branch_uid=? AND %s=? AND draft_uid=?" % (table, owner),
                (branch_uid, target_uid, item["source_draft_uid"]))
            valid = bool(current_accepted_uid == item["source_draft_uid"] and source
                         and source[0]["status"] == "accepted"
                         and source[0]["content_hash"] == item["source_content_hash"]
                         and hashlib.sha256(source[0]["content"].encode("utf-8")).hexdigest() == item["source_content_hash"])
            if not valid and item["status"] == "ready":
                # One statement is atomic in autocommit and inside an existing
                # transaction. Include the child in the recursive seed so a
                # failure cannot leave ready ancestors behind.
                self.db.exec("""WITH RECURSIVE affected(uid) AS (
                    SELECT ?
                    UNION
                    SELECT edge.parent_summary_uid FROM memory_summary_lineage edge
                    JOIN affected a ON edge.child_summary_uid=a.uid
                )
                UPDATE memory_summaries SET status='stale',updated_at=?
                WHERE status='ready' AND summary_uid IN (SELECT uid FROM affected)""",
                    (item["summary_uid"], now_ts()))
                item["status"] = "stale"
            if item["status"] == "ready":
                ready.append(item)
        return ready


    def get_summary_projection(self, branch_uid, target_type, target_uid, summary_kind,
                               pov_char=None, participants=None):
        """Return projection text only when its accepted source has a current POV policy."""
        # Always run freshness/invalidation checks even for an unscoped caller;
        # only text delivery is denied when the caller has no explicit POV.
        rows = self._get_summary_projection_rows(branch_uid, target_type, target_uid, summary_kind)
        if not isinstance(pov_char, str) or not pov_char.strip():
            return []
        source_kind = "scene_draft" if target_type == "scene" else "chapter_draft"
        ready = []
        for item in rows:
            if self._authorized_writing_source(
                    branch_uid, source_kind, item.get("source_draft_uid"), pov_char, participants) is not None:
                ready.append(item)
        return ready

    def link_summary_lineage(self, parent_summary_uid, child_summary_uid, now=None):
        now = now_ts() if now is None else int(now)
        self.db.begin()
        try:
            parent = self.db.query("SELECT branch_uid,status FROM memory_summaries WHERE summary_uid=?",(parent_summary_uid,))
            child = self.db.query("SELECT branch_uid,status FROM memory_summaries WHERE summary_uid=?",(child_summary_uid,))
            if not parent or not child or parent[0]["branch_uid"] != child[0]["branch_uid"]:
                raise StorageError("summary lineage must stay within one branch")
            if parent[0]["status"] != "ready" or child[0]["status"] != "ready":
                raise VersionConflict("summary lineage requires fresh projections")
            for item in ((parent_summary_uid, "chapter"), (child_summary_uid, "scene")):
                identity = self.db.query(
                    "SELECT target_uid,summary_kind FROM memory_summaries WHERE summary_uid=?", (item[0],))[0]
                fresh = self._get_summary_projection_rows(parent[0]["branch_uid"], item[1],
                                                          identity["target_uid"], identity["summary_kind"])
                if not any(row["summary_uid"] == item[0] for row in fresh):
                    raise VersionConflict("summary lineage requires current accepted sources")
            details = self.db.query(
                "SELECT p.target_type AS parent_type,p.target_uid AS chapter_uid,"
                "c.target_type AS child_type,c.target_uid AS scene_uid "
                "FROM memory_summaries p CROSS JOIN memory_summaries c "
                "WHERE p.summary_uid=? AND c.summary_uid=?",
                (parent_summary_uid, child_summary_uid))
            if details[0]["parent_type"] != "chapter" or details[0]["child_type"] != "scene":
                raise StorageError("summary lineage currently requires chapter parent and scene child")
            if self._has_scene_placements():
                belongs = self.db.query(
                    "SELECT 1 FROM writing_scene_placements WHERE branch_uid=? AND scene_uid=? AND chapter_uid=? "
                    "AND visibility_state<>'tombstoned'",
                    (parent[0]["branch_uid"],details[0]["scene_uid"],details[0]["chapter_uid"]))
            else:
                belongs = self.db.query(
                    "SELECT 1 FROM writing_scenes WHERE scene_uid=? AND chapter_uid=?",
                    (details[0]["scene_uid"], details[0]["chapter_uid"]))
            if not belongs:
                raise StorageError("summary scene must belong to the linked chapter")
            cycle = self.db.query("""WITH RECURSIVE descendants(uid) AS (
                SELECT child_summary_uid FROM memory_summary_lineage WHERE parent_summary_uid=?
                UNION
                SELECT edge.child_summary_uid FROM memory_summary_lineage edge
                JOIN descendants d ON edge.parent_summary_uid=d.uid
            ) SELECT 1 AS found FROM descendants WHERE uid=? LIMIT 1""",
                (child_summary_uid, parent_summary_uid))
            if cycle:
                raise StorageError("summary lineage cycle is forbidden")
            self.db.exec("INSERT OR IGNORE INTO memory_summary_lineage(parent_summary_uid,child_summary_uid,created_at) VALUES(?,?,?)",
                         (parent_summary_uid,child_summary_uid,now))
            self.db.commit()
            return {"linked":True}
        except Exception:
            self.db.rollback()
            raise


    def _summary_taint_state(self, branch_uid):
        rows = self.db.query("SELECT * FROM branch_summary_taint WHERE branch_uid=?", (branch_uid,))
        if not rows:
            return {"branch_uid":branch_uid,"generation":0,"active":False,
                    "taint_state_version":0,"tainted_at":None,"cleared_at":None}
        state = dict(rows[0])
        state["active"] = bool(state["active"])
        return state

    def _summary_taint_blocks(self, branch_uid, source_state_version=None):
        state = self._summary_taint_state(branch_uid)
        if state["active"]:
            return True
        if source_state_version is not None:
            try:
                return int(source_state_version) < int(state["taint_state_version"])
            except (TypeError, ValueError):
                return True
        return False

    def _record_summary_taint_in_transaction(self, branch_uid, expected_version,
                                             source_record_uid, source_content_hash,
                                             actor, reason, now):
        branch = self.db.query("SELECT state_version FROM branches WHERE branch_uid=?", (branch_uid,))
        if not branch or int(branch[0]["state_version"]) != int(expected_version):
            raise VersionConflict("branch version changed before Summary taint")
        resulting_version = int(expected_version) + 1
        cur = self.db.exec(
            "UPDATE branches SET state_version=? WHERE branch_uid=? AND state_version=?",
            (resulting_version, branch_uid, expected_version))
        if cur.rowcount != 1:
            raise VersionConflict("branch version changed while raising Summary taint")
        previous = self._summary_taint_state(branch_uid)
        generation = int(previous["generation"]) + 1
        self.db.exec(
            "INSERT INTO branch_summary_taint(branch_uid,generation,active,taint_state_version,tainted_at,cleared_at,cleared_by,clear_reason,updated_at) "
            "VALUES(?,?,1,?,?,NULL,'','',?) ON CONFLICT(branch_uid) DO UPDATE SET "
            "generation=excluded.generation,active=1,taint_state_version=excluded.taint_state_version,"
            "tainted_at=excluded.tainted_at,cleared_at=NULL,cleared_by='',clear_reason='',updated_at=excluded.updated_at",
            (branch_uid,generation,resulting_version,now,now))
        self.db.exec(
            "INSERT INTO branch_summary_taint_audit(audit_uid,branch_uid,generation,action,source_record_uid,source_content_hash,actor,reason,expected_state_version,resulting_state_version,created_at) "
            "VALUES(?,?,?,'author_only_purge',?,?,?,?,?,?,?)",
            ("smt-audit-"+uuid.uuid4().hex,branch_uid,generation,source_record_uid,
             source_content_hash,actor,reason,expected_version,resulting_version,now))
        self.db.exec("UPDATE memory_summaries SET status='stale',updated_at=? WHERE branch_uid=? AND status='ready'",
                     (now,branch_uid))
        self.db.exec("UPDATE summaries SET lifecycle_state='tombstoned' WHERE branch_uid=? AND lifecycle_state='active'",
                     (branch_uid,))
        self.db.exec(
            "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,hard_deadline_at=NULL,heartbeat_at=NULL,"
            "cancelled_at=?,last_error='branch Summary taint raised after author-only Ledger purge',updated_at=? "
            "WHERE branch_uid=? AND task_type IN ('generate_summary','generate_chapter_summary_rollup') "
            "AND status IN ('pending','retry_wait','leased')",
            (now,now,branch_uid))
        return {"generation":generation,"active":True,"taint_state_version":resulting_version}

    def _summary_rebuild_manifest_in_transaction(self, branch_uid, expected_version):
        if self.get_state_version(branch_uid) != int(expected_version):
            raise VersionConflict("branch changed before trusted Summary rebuild")
        state = self._summary_taint_state(branch_uid)
        if not state["active"]:
            raise StorageError("branch has no active Summary taint")
        author_only = self.db.query(
            "SELECT 1 FROM ledger WHERE branch_uid=? AND "
            "(visibility='author_only' OR epistemic_role='author_knowledge') LIMIT 1",
            (branch_uid,))
        if author_only:
            raise StorageError("author-only Ledger rows remain; Summary taint cannot be cleared")
        ready = self.db.query(
            "SELECT 1 FROM memory_summaries WHERE branch_uid=? AND status='ready' LIMIT 1",
            (branch_uid,))
        legacy = self.db.query(
            "SELECT 1 FROM summaries WHERE branch_uid=? AND lifecycle_state='active' LIMIT 1",
            (branch_uid,))
        tasks = self.db.query(
            "SELECT 1 FROM memory_outbox WHERE branch_uid=? AND task_type IN "
            "('generate_summary','generate_chapter_summary_rollup') AND status IN "
            "('pending','retry_wait','leased') LIMIT 1", (branch_uid,))
        if ready or legacy or tasks:
            raise StorageError("trusted rebuild requires every old Summary and worker task to be invalidated")
        sources = []
        for object_type, table, owner in (
            ("scene","writing_scene_drafts","scene_uid"),
            ("chapter","writing_chapter_drafts","chapter_uid")):
            states = self.db.query(
                "SELECT object_uid,accepted_draft_uid FROM writing_object_state "
                "WHERE branch_uid=? AND object_type=? AND lifecycle_state='active' "
                "AND accepted_draft_uid IS NOT NULL ORDER BY object_uid",
                (branch_uid,object_type))
            for item in states:
                rows = self.db.query(
                    "SELECT content,content_hash,status FROM %s WHERE branch_uid=? AND %s=? AND draft_uid=?" % (table,owner),
                    (branch_uid,item["object_uid"],item["accepted_draft_uid"]))
                if len(rows) != 1 or rows[0]["status"] != "accepted":
                    raise StorageError("accepted Summary source is missing during trusted rebuild")
                digest = hashlib.sha256(rows[0]["content"].encode("utf-8")).hexdigest()
                if digest != rows[0]["content_hash"]:
                    raise StorageError("accepted Summary source hash mismatch during trusted rebuild")
                sources.append({"target_type":object_type,"target_uid":item["object_uid"],
                                "draft_uid":item["accepted_draft_uid"],"content_hash":digest})
        manifest = {"schema_version":1,"branch_uid":branch_uid,
                    "state_version":int(expected_version),"taint_generation":int(state["generation"]),
                    "sources":sources}
        return manifest, sha256(manifest)

    def build_summary_rebuild_manifest(self, branch_uid, expected_version):
        with self.db.read_snapshot():
            manifest, digest = self._summary_rebuild_manifest_in_transaction(branch_uid, expected_version)
            return {"manifest":manifest,"manifest_hash":digest}

    def get_summary_taint_status(self, branch_uid):
        """Read-only Summary taint status: generation, purge sources, tainted set, rebuild state."""
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        with self.db.read_snapshot():
            branch = self.db.query("SELECT state_version FROM branches WHERE branch_uid=?", (branch_uid,))
            if not branch:
                raise NotFoundError("unknown branch " + str(branch_uid))
            state_version = int(branch[0]["state_version"])
            state = self._summary_taint_state(branch_uid)
            audit_rows = self.db.query(
                "SELECT generation,action,source_record_uid,source_content_hash,actor,reason,"
                "expected_state_version,resulting_state_version,created_at "
                "FROM branch_summary_taint_audit WHERE branch_uid=? "
                "ORDER BY created_at,generation,action,audit_uid", (branch_uid,))
            stale_projections = self.db.query(
                "SELECT COUNT(*) AS n FROM memory_summaries WHERE branch_uid=? AND status='stale'",
                (branch_uid,))[0]["n"]
            tombstoned_legacy = self.db.query(
                "SELECT COUNT(*) AS n FROM summaries WHERE branch_uid=? AND lifecycle_state='tombstoned'",
                (branch_uid,))[0]["n"]
            cancelled_tasks = self.db.query(
                "SELECT COUNT(*) AS n FROM memory_outbox WHERE branch_uid=? "
                "AND task_type IN ('generate_summary','generate_chapter_summary_rollup') "
                "AND status='cancelled' AND last_error LIKE 'branch Summary taint%'",
                (branch_uid,))[0]["n"]
            author_only = self.db.query(
                "SELECT COUNT(*) AS n FROM ledger WHERE branch_uid=? "
                "AND (visibility='author_only' OR epistemic_role='author_knowledge')",
                (branch_uid,))[0]["n"]
            ready_projections = self.db.query(
                "SELECT COUNT(*) AS n FROM memory_summaries WHERE branch_uid=? AND status='ready'",
                (branch_uid,))[0]["n"]
            legacy_active = self.db.query(
                "SELECT COUNT(*) AS n FROM summaries WHERE branch_uid=? AND lifecycle_state='active'",
                (branch_uid,))[0]["n"]
            active_tasks = self.db.query(
                "SELECT COUNT(*) AS n FROM memory_outbox WHERE branch_uid=? AND task_type IN "
                "('generate_summary','generate_chapter_summary_rollup') AND status IN "
                "('pending','retry_wait','leased')", (branch_uid,))[0]["n"]
            blockers = []
            if author_only:
                blockers.append({"code": "author_only_ledger_rows_remaining", "count": int(author_only)})
            if ready_projections:
                blockers.append({"code": "ready_summary_projections_remaining", "count": int(ready_projections)})
            if legacy_active:
                blockers.append({"code": "legacy_summaries_remaining", "count": int(legacy_active)})
            if active_tasks:
                blockers.append({"code": "active_summary_tasks_remaining", "count": int(active_tasks)})
            active = bool(state["active"])
            rebuild = {
                "required": active,
                "ready": bool(active and not blockers),
                "blockers": blockers,
                "author_only_ledger_rows": int(author_only),
                "ready_summary_projections": int(ready_projections),
                "legacy_active_summaries": int(legacy_active),
                "active_summary_tasks": int(active_tasks),
                "manifest_hash": None,
                "source_count": 0,
            }
            if active and not blockers:
                manifest, digest = self._summary_rebuild_manifest_in_transaction(branch_uid, state_version)
                rebuild["manifest_hash"] = digest
                rebuild["source_count"] = len(manifest["sources"])
            return {
                "branch_uid": branch_uid,
                "state_version": state_version,
                "generation": int(state["generation"]),
                "active": active,
                "taint_state_version": int(state["taint_state_version"]),
                "tainted_at": state.get("tainted_at"),
                "cleared_at": state.get("cleared_at"),
                "cleared_by": state.get("cleared_by", ""),
                "clear_reason": state.get("clear_reason", ""),
                "updated_at": state.get("updated_at"),
                "sources": [dict(row) for row in audit_rows],
                "tainted_set": {
                    "stale_summary_projections": int(stale_projections),
                    "tombstoned_legacy_summaries": int(tombstoned_legacy),
                    "cancelled_summary_tasks": int(cancelled_tasks),
                },
                "rebuild": rebuild,
            }

    def clear_summary_taint_after_rebuild(self, branch_uid, expected_version,
                                          expected_manifest_hash, actor, reason, now=None):
        if type(expected_version) is not int or expected_version < 0:
            raise StorageError("expected_version must be a nonnegative integer")
        actor, reason = str(actor or "").strip(), str(reason or "").strip()
        if not actor or not reason:
            raise StorageError("trusted rebuild actor and reason are required")
        if not isinstance(expected_manifest_hash,str) or len(expected_manifest_hash)!=64:
            raise StorageError("trusted rebuild manifest hash must be SHA-256")
        now = now_ts() if now is None else int(now)
        self.db.begin()
        try:
            state = self._summary_taint_state(branch_uid)
            if not state["active"]:
                if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
                    raise StorageError("unknown branch " + str(branch_uid))
                self.db.commit()
                return {"status":"already_clear","generation":int(state["generation"])}
            manifest, actual_hash = self._summary_rebuild_manifest_in_transaction(branch_uid, expected_version)
            if actual_hash != expected_manifest_hash:
                raise VersionConflict("trusted Summary rebuild manifest changed")
            resulting = expected_version + 1
            cur = self.db.exec(
                "UPDATE branches SET state_version=? WHERE branch_uid=? AND state_version=?",
                (resulting,branch_uid,expected_version))
            if cur.rowcount != 1:
                raise VersionConflict("branch changed while clearing Summary taint")
            self.db.exec(
                "UPDATE branch_summary_taint SET active=0,cleared_at=?,cleared_by=?,clear_reason=?,updated_at=? "
                "WHERE branch_uid=? AND generation=? AND active=1",
                (now,actor,reason,now,branch_uid,state["generation"]))
            self.db.exec(
                "INSERT INTO branch_summary_taint_audit(audit_uid,branch_uid,generation,action,source_record_uid,source_content_hash,actor,reason,expected_state_version,resulting_state_version,created_at) "
                "VALUES(?,?,?,'trusted_rebuild','','',?,?,?,?,?)",
                ("smt-audit-"+uuid.uuid4().hex,branch_uid,state["generation"],actor,reason,
                 expected_version,resulting,now))
            self.db.commit()
            return {"status":"cleared","generation":int(state["generation"]),
                    "state_version":resulting,"manifest_hash":actual_hash}
        except Exception:
            self.db.rollback()
            raise
