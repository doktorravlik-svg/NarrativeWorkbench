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
                               summary_text, generator_version="1", profile_version="1", now=None, transaction_open=False, reconcile_rollup=True):
        if target_type not in ("scene", "chapter"):
            raise StorageError("summary target_type must be scene or chapter")
        if summary_kind not in ("one_line", "detailed"):
            raise StorageError("summary_kind must be one_line or detailed")
        if not isinstance(summary_text, str) or not summary_text.strip() or len(summary_text) > self.SUMMARY_MAX_CHARS:
            raise StorageError("summary_text must contain 1..24000 characters")
        now = now_ts() if now is None else int(now)
        if not transaction_open:
            self.db.begin()
        try:
            if self.get_state_version(branch_uid) != int(expected_version):
                raise VersionConflict("branch state changed before summary persistence")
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
                if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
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
                    if not transaction_open:
                        self._schedule_chapter_rollup_in_transaction(
                            branch_uid, chapter_uid, int(expected_version), summary_kind)
                    # The synopsis is a separate optional LLM job; its immutable
                    # manifest is built from all ready scene projections in this
                    # same transaction, so no partial chapter task can escape.
                    self._maybe_auto_enqueue_chapter_llm_synopsis_in_transaction(
                        branch_uid, chapter_uid, summary_kind)
            if not transaction_open:
                self.db.commit()
            return {"summary_uid":uid,"status":"ready","summary_kind":summary_kind}
        except Exception:
            if not transaction_open:
                self.db.rollback()
            raise

    def get_summary_projection(self, branch_uid, target_type, target_uid, summary_kind):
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
                fresh = self.get_summary_projection(parent[0]["branch_uid"], item[1],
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
            if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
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
