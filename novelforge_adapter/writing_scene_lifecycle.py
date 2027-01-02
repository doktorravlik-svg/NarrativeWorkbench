"""Scene lifecycle/delete/archive/restore helpers (extracted from writing.py)."""
from .common import *


class WritingSceneLifecycleMixin:
    def _sm_branch_scenes(self, branch_uid, chapter_uid):
        """Visible scenes of one chapter for this branch, in order.

        A scene hidden for this branch (merged away: tombstoned state row)
        is excluded here and at every read surface (hierarchy, timeline,
        context window, continuity reviews/index, audits, compile).
        """
        if self._branch_placements_enabled():
            rows = self.db.query(
                "SELECT s.*,pl.chapter_uid AS branch_chapter_uid,pl.sort_key AS branch_sort_key,"
                "ROW_NUMBER() OVER(ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid)-1 AS branch_order_index "
                "FROM writing_scene_placements pl JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                "WHERE pl.branch_uid=? AND pl.chapter_uid=? AND pl.visibility_state<>'tombstoned' "
                "ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid",
                (branch_uid,chapter_uid))
            result = []
            for row in rows:
                item = dict(row)
                item["chapter_uid"] = item.pop("branch_chapter_uid")
                item["sort_key"] = item.pop("branch_sort_key")
                item["order_index"] = item.pop("branch_order_index")
                item["scene_number"] = item["order_index"] + 1
                result.append(item)
            return result
        return [dict(r) for r in self.db.query(
            "SELECT s.* FROM writing_scenes s JOIN writing_chapters c "
            "ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid "
            "JOIN writing_projects p ON p.project_uid=b.project_uid "
            "JOIN branches br ON br.branch_uid=? WHERE s.chapter_uid=? AND p.story_uid=br.story_uid "
            "AND NOT EXISTS (SELECT 1 FROM writing_object_state st WHERE st.branch_uid=? "
            "AND st.object_type='scene' AND st.object_uid=s.scene_uid "
            "AND st.lifecycle_state='tombstoned') "
            "ORDER BY s.order_index,s.scene_uid",
            (branch_uid, chapter_uid, branch_uid))]

    def _sm_accepted(self, branch_uid, scene_uid):
        rows = self.db.query(
            "SELECT accepted_draft_uid FROM writing_object_state WHERE branch_uid=? "
            "AND object_type='scene' AND object_uid=? AND lifecycle_state='active'",
            (branch_uid, scene_uid))
        if not rows or not rows[0]["accepted_draft_uid"]:
            return None
        drafts = self.db.query(
            "SELECT * FROM writing_scene_drafts WHERE branch_uid=? AND scene_uid=? "
            "AND draft_uid=? AND status='accepted'",
            (branch_uid, scene_uid, rows[0]["accepted_draft_uid"]))
        if not drafts:
            return None
        return dict(drafts[0])

    def _sm_insert_accepted(self, branch_uid, scene_uid, content, parent_draft_uid,
                            reason, now):
        # Raw fork-style insert INSIDE the caller's transaction: create_draft
        # would open its own transaction and re-check expected_version.
        version_no = self.db.query(
            "SELECT COALESCE(MAX(version_no),0)+1 AS n FROM writing_scene_drafts "
            "WHERE branch_uid=? AND scene_uid=?", (branch_uid, scene_uid))[0]["n"]
        draft_uid = "sdraft-" + uuid.uuid4().hex
        self.db.exec(
            "INSERT INTO writing_scene_drafts (draft_uid,branch_uid,scene_uid,version_no,"
            "content,content_hash,status,source_type,source_message_uid,source_swipe_uid,"
            "source_revision,parent_draft_uid,reason,metadata,created_at,accepted_at) "
            "VALUES (?,?,?,?,?,?, 'accepted','manual',NULL,NULL,NULL,?,?,?,?,?)",
            (draft_uid, branch_uid, scene_uid, version_no, content,
             hashlib.sha256(content.encode("utf-8")).hexdigest(), parent_draft_uid,
             reason, "{}", now, now))
        return draft_uid

    def _sm_point_state(self, branch_uid, scene_uid, draft_uid, content, now):
        self.db.exec(
            "INSERT INTO writing_object_state (branch_uid,object_type,object_uid,status,"
            "outline_text,accepted_draft_uid,metadata,content_hash,lifecycle_state,updated_at) "
            "VALUES (?,?,?,'accepted','',?,'{}',?,'active',?) "
            "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET "
            "accepted_draft_uid=excluded.accepted_draft_uid,status='accepted',"
            "content_hash=excluded.content_hash,lifecycle_state='active',updated_at=excluded.updated_at",
            (branch_uid, "scene", scene_uid, draft_uid,
             hashlib.sha256(content.encode("utf-8")).hexdigest(), now))

    def _scene_delete_inventory(self, branch_uid, scene_uid):
        """Complete dependency inventory for branch-local physical scene delete."""
        if self._branch_placements_enabled():
            placements = [dict(row) for row in self.db.query(
                "SELECT branch_uid,chapter_uid,sort_key,visibility_state "
                "FROM writing_scene_placements WHERE scene_uid=? ORDER BY branch_uid",
                (scene_uid,))]
            own = [p for p in placements if p["branch_uid"] == branch_uid]
            if len(own) != 1:
                raise StorageError("scene placement is missing or ambiguous in this branch")
            chapter_uid = own[0]["chapter_uid"]
            other_branch_placements = [p for p in placements if p["branch_uid"] != branch_uid]
        else:
            scenes = self.db.query("SELECT chapter_uid FROM writing_scenes WHERE scene_uid=?", (scene_uid,))
            if not scenes:
                raise StorageError("scene not found")
            chapter_uid = scenes[0]["chapter_uid"]
            placements = []
            other_branch_placements = []
        has_rollup = bool(self.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='chapter_rollup_sources'"))
        counts = {
            "drafts": self.db.query(
                "SELECT COUNT(*) AS n FROM writing_scene_drafts WHERE scene_uid=?", (scene_uid,))[0]["n"],
            "branch_states": self.db.query(
                "SELECT COUNT(*) AS n FROM writing_object_state WHERE object_type='scene' AND object_uid=?",
                (scene_uid,))[0]["n"],
            "notes": self.db.query(
                "SELECT COUNT(*) AS n FROM writing_scene_notes WHERE scene_uid=?", (scene_uid,))[0]["n"],
            "beats": self.db.query(
                "SELECT COUNT(*) AS n FROM writing_scene_beats WHERE scene_uid=?", (scene_uid,))[0]["n"],
            "scene_queue": self.db.query(
                "SELECT COUNT(*) AS n FROM memory_outbox WHERE target_type='scene' AND target_uid=?",
                (scene_uid,))[0]["n"],
            "scene_queue_active": self.db.query(
                "SELECT COUNT(*) AS n FROM memory_outbox WHERE target_type='scene' AND target_uid=? "
                "AND status IN ('pending','retry_wait','leased')", (scene_uid,))[0]["n"],
            "placements": len(placements),
            "other_branch_placements": len(other_branch_placements),
            "other_branch_states": self.db.query(
                "SELECT COUNT(*) AS n FROM writing_object_state WHERE object_type='scene' "
                "AND object_uid=? AND branch_uid<>?", (scene_uid, branch_uid))[0]["n"],
            "summaries": self.db.query(
                "SELECT COUNT(*) AS n FROM memory_summaries WHERE branch_uid=? AND target_type='scene' "
                "AND target_uid=?", (branch_uid, scene_uid))[0]["n"],
            "agent_reports": self.db.query(
                "SELECT COUNT(*) AS n FROM agent_reports WHERE target_type='scene' AND target_uid=?",
                (scene_uid,))[0]["n"],
            "canon_proposals": self.db.query(
                "SELECT COUNT(*) AS n FROM writing_canon_proposals WHERE target_type='scene' AND target_uid=?",
                (scene_uid,))[0]["n"],
            "writing_audit": self.db.query(
                "SELECT COUNT(*) AS n FROM writing_audit WHERE object_type='scene' AND object_uid=?",
                (scene_uid,))[0]["n"],
            "chapter_rollup_sources": self.db.query(
                "SELECT COUNT(*) AS n FROM chapter_rollup_sources WHERE scene_uid=?",
                (scene_uid,))[0]["n"] if has_rollup else 0,
            "ledger_refs": self.db.query(
                "SELECT COUNT(*) AS n FROM ledger WHERE branch_uid=? AND entity_uid=?",
                (branch_uid, scene_uid))[0]["n"],
            "init_card_refs": self.db.query(
                "SELECT COUNT(*) AS n FROM init_cards WHERE branch_uid=? AND entity_id=?",
                (branch_uid, scene_uid))[0]["n"],
            "source_policies": self.db.query(
                "SELECT COUNT(*) AS n FROM writing_source_policies WHERE "
                "(branch_uid=? AND source_kind IN ('scene_outline','scene_structure') AND source_uid=?) "
                "OR (source_kind='scene_note' AND source_uid IN (SELECT note_uid FROM writing_scene_notes WHERE scene_uid=?)) "
                "OR (source_kind='scene_beat' AND source_uid IN (SELECT beat_uid FROM writing_scene_beats WHERE scene_uid=?))",
                (branch_uid, scene_uid, scene_uid, scene_uid))[0]["n"],
        }
        blockers = []
        if counts["drafts"]:
            blockers.append("immutable_drafts")
        if counts["agent_reports"]:
            blockers.append("agent_reports")
        if counts["canon_proposals"]:
            blockers.append("canon_proposals")
        if counts["writing_audit"]:
            blockers.append("writing_audit")
        if counts["chapter_rollup_sources"]:
            blockers.append("chapter_rollup_sources")
        if counts["other_branch_placements"] or counts["other_branch_states"]:
            blockers.append("shared_scene_branches")
        if counts["ledger_refs"]:
            blockers.append("ledger_references")
        if counts["init_card_refs"]:
            blockers.append("init_card_references")
        return {"chapter_uid": chapter_uid, "branch_placements": placements,
                "counts": counts, "blockers": blockers}

    def _scene_delete_preview_snapshot(self, branch_uid, scene_uid):
        """Read-only complete inventory, blockers and digest for permanent delete."""
        if not self._writing_object_belongs(branch_uid, "scene", scene_uid):
            raise StorageError("scene does not belong to branch story")
        version = self.get_state_version(branch_uid)
        inventory = self._scene_delete_inventory(branch_uid, scene_uid)
        chapter_uid = inventory["chapter_uid"]
        counts = inventory["counts"]
        blockers = inventory["blockers"]
        states = self.db.query(
            "SELECT lifecycle_state FROM writing_object_state WHERE branch_uid=? "
            "AND object_type='scene' AND object_uid=?", (branch_uid, scene_uid))
        parent = self.db.query(
            "SELECT lifecycle_state FROM writing_object_state WHERE branch_uid=? "
            "AND object_type='chapter' AND object_uid=?", (branch_uid, chapter_uid))
        payload = {
            "branch_uid": branch_uid, "scene_uid": scene_uid, "chapter_uid": chapter_uid,
            "chapter_lifecycle_state": parent[0]["lifecycle_state"] if parent else "active",
            "branch_placements": inventory["branch_placements"],
            "inventory_complete": True,
            "state_version": version,
            "lifecycle_state": states[0]["lifecycle_state"] if states else "active",
            "references": counts, "delete_enabled": not blockers,
            "blockers": blockers,
            "requires": {"explicit_confirmation": True, "idempotency_key": True,
                         "preview_digest": True, "expected_version": True},
        }
        payload["preview_digest"] = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return payload

    def preview_scene_permanent_delete(self, branch_uid, scene_uid):
        """Consistent read-only complete inventory for irreversible scene deletion."""
        self.db.begin_read_only()
        try:
            return self._scene_delete_preview_snapshot(branch_uid, scene_uid)
        finally:
            # No commit: preview must release the snapshot without writing.
            self.db.rollback()

    def delete_scene_permanently(self, branch_uid, scene_uid, expected_version,
                                 preview_digest, idempotency_key, *,
                                 explicit_confirmation=False,
                                 actor="author", reason="explicit scene permanent delete"):
        """Irreversibly remove an eligible scene and its mutable branch-local artifacts.

        Blocked when immutable history (drafts, audit, agent reports, canon
        proposals, chapter rollup archive), shared branch usage, or ledger/INIT
        references exist; such attempts fail closed with SceneDeleteBlocked and
        never touch protected rows. A successful operation persists an immutable
        receipt replayable by idempotency_key.
        """
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if not isinstance(scene_uid, str) or not scene_uid.strip():
            raise StorageError("scene_uid is required")
        if (isinstance(expected_version, bool) or not isinstance(expected_version, int)
                or expected_version < 0):
            raise StorageError("expected_version must be a non-negative integer")
        if not isinstance(preview_digest, str) or len(preview_digest) != 64:
            raise StorageError("preview_digest must be a SHA-256 digest")
        if (not isinstance(idempotency_key, str) or not idempotency_key.strip()
                or len(idempotency_key) > 128):
            raise StorageError("idempotency_key must be 1-128 characters")
        if explicit_confirmation is not True:
            raise StorageError("explicit_confirmation must be true")
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 200:
            raise StorageError("actor must be 1-200 characters")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2000:
            raise StorageError("a reason of 1-2000 characters is required")
        actor = actor.strip()
        reason = reason.strip()
        key = idempotency_key.strip()
        self.db.begin()
        try:
            receipt_cols = ("receipt_uid,branch_uid,scene_uid,idempotency_key,preview_digest,"
                            "expected_version,resulting_version,actor,reason,deleted_counts,created_at")
            existing = self.db.query(
                "SELECT " + receipt_cols + " FROM scene_delete_receipts "
                "WHERE branch_uid=? AND idempotency_key=?", (branch_uid, key))
            if existing:
                receipt = dict(existing[0])
                if receipt["scene_uid"] != scene_uid:
                    raise VersionConflict("idempotency_key already belongs to another scene delete")
                receipt["deleted_counts"] = json.loads(receipt["deleted_counts"])
                receipt["status"] = "completed"
                receipt["replayed"] = True
                self.db.rollback()
                return receipt
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch changed after scene delete preview; refresh the preview")
            fresh = self._scene_delete_preview_snapshot(branch_uid, scene_uid)
            if fresh["state_version"] != expected_version or fresh["preview_digest"] != preview_digest:
                raise VersionConflict("scene delete preview is stale; refresh before confirming")
            if fresh["blockers"]:
                raise SceneDeleteBlocked(fresh["blockers"])
            now = now_ts()
            cancelled_tasks = self.db.exec(
                "UPDATE memory_outbox SET status='cancelled',lease_token=NULL,lease_expires_at=NULL,"
                "hard_deadline_at=NULL,heartbeat_at=NULL,cancelled_at=?,last_error='scene permanently deleted',updated_at=? "
                "WHERE branch_uid=? AND target_type='scene' AND target_uid=? "
                "AND status IN ('pending','retry_wait','leased')",
                (now, now, branch_uid, scene_uid)).rowcount
            summary_rows = self.db.query(
                "SELECT summary_uid FROM memory_summaries WHERE branch_uid=? AND target_type='scene' "
                "AND target_uid=?", (branch_uid, scene_uid))
            summary_uids = [row["summary_uid"] for row in summary_rows]
            deleted_summary_lineage = 0
            if summary_uids:
                marks = ",".join("?" for _ in summary_uids)
                deleted_summary_lineage = self.db.exec(
                    "DELETE FROM memory_summary_lineage WHERE parent_summary_uid IN (" + marks + ") "
                    "OR child_summary_uid IN (" + marks + ")", (*summary_uids, *summary_uids)).rowcount
            deleted_summaries = self.db.exec(
                "DELETE FROM memory_summaries WHERE branch_uid=? AND target_type='scene' AND target_uid=?",
                (branch_uid, scene_uid)).rowcount
            deleted_policies = self.db.exec(
                "DELETE FROM writing_source_policies WHERE "
                "(branch_uid=? AND source_kind IN ('scene_outline','scene_structure') AND source_uid=?) "
                "OR (source_kind='scene_note' AND source_uid IN (SELECT note_uid FROM writing_scene_notes WHERE scene_uid=?)) "
                "OR (source_kind='scene_beat' AND source_uid IN (SELECT beat_uid FROM writing_scene_beats WHERE scene_uid=?))",
                (branch_uid, scene_uid, scene_uid, scene_uid)).rowcount
            deleted_notes = self.db.exec(
                "DELETE FROM writing_scene_notes WHERE branch_uid=? AND scene_uid=?",
                (branch_uid, scene_uid)).rowcount
            deleted_beats = self.db.exec(
                "DELETE FROM writing_scene_beats WHERE branch_uid=? AND scene_uid=?",
                (branch_uid, scene_uid)).rowcount
            deleted_placements = self.db.exec(
                "DELETE FROM writing_scene_placements WHERE branch_uid=? AND scene_uid=?",
                (branch_uid, scene_uid)).rowcount
            deleted_states = self.db.exec(
                "DELETE FROM writing_object_state WHERE branch_uid=? AND object_type='scene' AND object_uid=?",
                (branch_uid, scene_uid)).rowcount
            deleted_scenes = self.db.exec(
                "DELETE FROM writing_scenes WHERE scene_uid=?", (scene_uid,)).rowcount
            if deleted_scenes != 1:
                raise VersionConflict("scene row changed during permanent delete")
            current_version = self.get_state_version(branch_uid)
            if current_version == expected_version:
                cur = self.db.exec(
                    "UPDATE branches SET state_version=state_version+1 "
                    "WHERE branch_uid=? AND state_version=?", (branch_uid, expected_version))
                if cur.rowcount != 1:
                    raise VersionConflict("branch version changed during permanent delete")
                current_version = expected_version + 1
            deleted_counts = {
                "scene": deleted_scenes, "notes": deleted_notes, "beats": deleted_beats,
                "placements": deleted_placements, "branch_states": deleted_states,
                "source_policies": deleted_policies, "summaries": deleted_summaries,
                "summary_lineage": deleted_summary_lineage,
                "cancelled_outbox_tasks": cancelled_tasks,
            }
            receipt_uid = "sdel-" + uuid.uuid4().hex
            self.db.exec(
                "INSERT INTO scene_delete_receipts(receipt_uid,branch_uid,scene_uid,idempotency_key,"
                "preview_digest,expected_version,resulting_version,actor,reason,deleted_counts,created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (receipt_uid, branch_uid, scene_uid, key, preview_digest,
                 expected_version, current_version, actor, reason,
                 json.dumps(deleted_counts, ensure_ascii=False, sort_keys=True), now))
            if self.db.query("PRAGMA foreign_key_check"):
                raise StorageError("foreign_key_check failed after scene permanent delete")
            self.db.commit()
            return {"status": "completed", "replayed": False, "receipt_uid": receipt_uid,
                    "branch_uid": branch_uid, "scene_uid": scene_uid,
                    "idempotency_key": key, "preview_digest": preview_digest,
                    "expected_version": expected_version, "resulting_version": current_version,
                    "actor": actor, "reason": reason, "deleted_counts": deleted_counts,
                    "created_at": now}
        except Exception:
            self.db.rollback()
            raise

    def set_scene_archived(self, branch_uid, scene_uid, archived, expected_version):
        """Reversibly hide/show a scene in one branch; never delete shared history.

        The state mutation, cancellation of obsolete scene/chapter work and
        deterministic rollup reconciliation share one write transaction.
        Repeating the same state at the current version is a true no-op.
        """
        if type(archived) is not bool:
            raise StorageError("archived must be a boolean")
        if type(expected_version) is not int or expected_version < 0:
            raise StorageError("expected_version must be a nonnegative integer")
        self.db.begin()
        try:
            # Membership and physical parent are story-shared: read them under
            # the same writer lock as the branch version and lifecycle mutation.
            if not self._writing_object_belongs(branch_uid, "scene", scene_uid):
                raise StorageError("scene does not belong to branch story")
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            if self._branch_placements_enabled():
                chapter_uid = self._branch_scene_placement(branch_uid,scene_uid)["chapter_uid"]
            else:
                scenes = self.db.query(
                    "SELECT chapter_uid FROM writing_scenes WHERE scene_uid=?", (scene_uid,))
                if not scenes:
                    raise StorageError("scene not found")
                chapter_uid = scenes[0]["chapter_uid"]
            parent = self.db.query(
                "SELECT 1 FROM writing_object_state WHERE branch_uid=? AND object_type='chapter' "
                "AND object_uid=? AND lifecycle_state='tombstoned'", (branch_uid, chapter_uid))
            if parent:
                raise StorageError("scene chapter is archived in this branch")
            states = self.db.query(
                "SELECT lifecycle_state FROM writing_object_state WHERE branch_uid=? "
                "AND object_type='scene' AND object_uid=?", (branch_uid, scene_uid))
            current = states[0]["lifecycle_state"] if states else "active"
            target = "tombstoned" if archived else "active"
            if current not in ("active", "tombstoned"):
                raise StorageError("unsupported scene lifecycle state: " + str(current))
            if current == target:
                self.db.commit()
                return {"scene_uid": scene_uid, "chapter_uid": chapter_uid,
                        "archived": archived, "changed": False, "state_version": expected_version}
            now = now_ts()
            self.db.exec(
                "INSERT INTO writing_object_state "
                "(branch_uid,object_type,object_uid,status,outline_text,metadata,lifecycle_state,updated_at) "
                "VALUES (?,'scene',?,'drafting','','{}',?,?) "
                "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET "
                "lifecycle_state=excluded.lifecycle_state,updated_at=excluded.updated_at",
                (branch_uid, scene_uid, target, now))
            if self._branch_placements_enabled():
                from .placement_backfill import set_branch_placement_visibility
                set_branch_placement_visibility(self.db,branch_uid,scene_uid,target,now)
            version = self.get_state_version(branch_uid)
            if version != expected_version + 1:
                raise VersionConflict("unexpected branch version after scene lifecycle change")
            # A hidden source cannot complete queued or leased scene work. Restore
            # also cancels old work rather than resurrecting a previous lease.
            self._cancel_scene_summary_tasks_for_lifecycle_in_transaction(
                branch_uid, scene_uid, now)
            self._cancel_chapter_summary_tasks_for_scene_change_in_transaction(
                branch_uid, chapter_uid, now)
            rollups = {}
            for kind in ("one_line", "detailed"):
                rollups[kind] = self._schedule_chapter_rollup_in_transaction(
                    branch_uid, chapter_uid, version, kind)
            self.db.commit()
            return {"scene_uid": scene_uid, "chapter_uid": chapter_uid,
                    "archived": archived, "changed": True, "state_version": version,
                    "rollups": rollups}
        except Exception:
            self.db.rollback()
            raise

    def archive_scene(self, branch_uid, scene_uid, expected_version):
        """Branch-local reversible archive; physical rows and accepted drafts survive."""
        return self.set_scene_archived(branch_uid, scene_uid, True, expected_version)

    def restore_scene(self, branch_uid, scene_uid, expected_version):
        """Restore branch-local visibility without reviving cancelled leases."""
        return self.set_scene_archived(branch_uid, scene_uid, False, expected_version)

