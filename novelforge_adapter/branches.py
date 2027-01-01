"""BranchMixin: extracted Adapter subsystem; behavior-preserving modularization."""
from .common import *

from .branches_cherry_pick import BranchCherryPickMixin


class BranchMixin(BranchCherryPickMixin):
    def ensure_branch(self, branch_uid, story_uid, chat_uid, parent=None):
        """Create a root branch or an immutable, independently materialized fork."""
        self.db.begin()
        try:
            existing = self.db.query("SELECT story_uid,chat_uid,parent_branch_uid FROM branches WHERE branch_uid=?",
                                     (branch_uid,))
            if existing:
                row = existing[0]
                if row["story_uid"] != story_uid or row["chat_uid"] != chat_uid:
                    raise StorageError("branch identity mismatch")
                if row["parent_branch_uid"] != parent:
                    raise StorageError("branch parent mismatch")
                if parent is not None:
                    saved = self.db.query("SELECT parent_branch_uid,parent_state_version,payload,content_hash "
                                          "FROM branch_snapshots WHERE child_branch_uid=?",(branch_uid,))
                    if not saved:
                        raise StorageError("existing child branch has no immutable fork snapshot")
                    if saved[0]["parent_branch_uid"] != parent:
                        raise StorageError("existing fork snapshot parent mismatch")
                    if saved[0]["content_hash"] != sha256(json.loads(saved[0]["payload"])):
                        raise StorageError("existing fork snapshot hash mismatch")
                self.db.commit()
                return
            if parent is None:
                self.db.exec("INSERT INTO branches (branch_uid,story_uid,chat_uid,parent_branch_uid,created_at,state_version) "
                             "VALUES (?,?,?,NULL,?,0)", (branch_uid,story_uid,chat_uid,now_ts()))
                if self._has_scene_placements():
                    from .placement_backfill import initialize_branch_placements
                    initialize_branch_placements(self.db, branch_uid)
                self.db.commit()
                return
            parent_rows = self.db.query("SELECT story_uid,state_version FROM branches WHERE branch_uid=?", (parent,))
            if not parent_rows:
                raise StorageError("unknown parent branch " + str(parent))
            if parent_rows[0]["story_uid"] != story_uid:
                raise StorageError("parent branch belongs to another story")
            parent_version = parent_rows[0]["state_version"]
            snapshot = self._capture_branch_snapshot(parent,parent_version)
            payload = json.dumps(snapshot,ensure_ascii=False,sort_keys=True)
            self.db.exec("INSERT INTO branches (branch_uid,story_uid,chat_uid,parent_branch_uid,created_at,state_version) "
                         "VALUES (?,?,?,?,?,0)", (branch_uid,story_uid,chat_uid,parent,now_ts()))
            self.db.exec("INSERT INTO branch_snapshots (snapshot_uid,child_branch_uid,parent_branch_uid,parent_state_version,"
                         "payload,content_hash,created_at) VALUES (?,?,?,?,?,?,?)",
                         ("bfs-"+uuid.uuid4().hex,branch_uid,parent,parent_version,payload,sha256(snapshot),now_ts()))
            self._materialize_branch_snapshot(branch_uid,snapshot)
            # Fork materialization is the child baseline, not a child-local edit.
            self.db.exec("UPDATE branches SET state_version=0 WHERE branch_uid=?", (branch_uid,))
            saved = self.db.query("SELECT payload,content_hash,parent_state_version FROM branch_snapshots WHERE child_branch_uid=?",
                                  (branch_uid,))
            if (len(saved) != 1 or saved[0]["content_hash"] != sha256(json.loads(saved[0]["payload"]))
                    or saved[0]["parent_state_version"] != parent_version):
                raise StorageError("fork snapshot read-back verification failed")
            self._verify_materialized_snapshot(branch_uid,snapshot)
            # Rebuild derived archives only from child-local projections and drafts.
            # The parent archive and its outbox are deliberately not copied.
            if self._has_scene_placements():
                chapters = self.db.query(
                    "SELECT DISTINCT chapter_uid FROM writing_scene_placements "
                    "WHERE branch_uid=? AND visibility_state='active' ORDER BY chapter_uid",
                    (branch_uid,))
            else:
                chapters = self.db.query(
                    "SELECT DISTINCT s.chapter_uid FROM writing_scenes s "
                    "JOIN writing_object_state st ON st.object_uid=s.scene_uid "
                    "AND st.object_type='scene' "
                    "WHERE st.branch_uid=? AND st.lifecycle_state='active' "
                    "ORDER BY s.chapter_uid",
                    (branch_uid,))
            for chapter in chapters:
                for kind in ("one_line", "detailed"):
                    self._schedule_chapter_rollup_in_transaction(
                        branch_uid, chapter["chapter_uid"], 0, kind)
            self.db.commit()
        except Exception:
            try: self.db.rollback()
            except sqlite3.Error: pass
            raise

    def _capture_branch_snapshot(self, branch_uid, state_version):
        tables = {}
        snapshot_tables = ("entities","events","ledger","init_cards","summaries","scene_state",
                      "writing_object_state","writing_scene_notes","writing_scene_beats",
                      "writing_scene_drafts","writing_chapter_drafts","writing_audit",
                      "writing_freeform_state","writing_freeform_drafts","writing_freeform_audit","writing_character_arcs")
        if self._has_scene_placements():
            snapshot_tables += ("writing_scene_placements",)
        for table in snapshot_tables:
            if table == "entities":
                rows = self.db.query("SELECT * FROM entities WHERE branch_uid=? ORDER BY entity_uid",(branch_uid,))
            elif table == "writing_scene_drafts":
                rows = self.db.query("SELECT * FROM writing_scene_drafts WHERE branch_uid=? ORDER BY scene_uid,version_no",(branch_uid,))
            elif table == "writing_chapter_drafts":
                rows = self.db.query("SELECT * FROM writing_chapter_drafts WHERE branch_uid=? ORDER BY chapter_uid,version_no",(branch_uid,))
            elif table == "writing_audit":
                rows = self.db.query("SELECT * FROM writing_audit WHERE branch_uid=? ORDER BY created_at,audit_uid",(branch_uid,))
            elif table == "writing_object_state":
                # Lifecycle tombstones are part of the branch's visible tree
                # contract and must survive a fork. Filtering to active rows
                # would resurrect archived/merged Scenes in a new child.
                rows = self.db.query("SELECT * FROM writing_object_state WHERE branch_uid=? "
                                     "ORDER BY object_type,object_uid",(branch_uid,))
            elif table == "writing_scene_placements":
                rows = self.db.query("SELECT * FROM writing_scene_placements WHERE branch_uid=? "
                                     "ORDER BY chapter_uid,sort_key COLLATE BINARY,scene_uid",(branch_uid,))
            elif table in ("writing_freeform_state","writing_freeform_drafts","writing_freeform_audit","writing_character_arcs"):
                order = {"writing_freeform_state":"document_uid", "writing_freeform_drafts":"document_uid,version_no", "writing_freeform_audit":"created_at,audit_uid", "writing_character_arcs":"character_uid"}[table]
                rows = self.db.query("SELECT * FROM %s WHERE branch_uid=? ORDER BY %s" % (table,order),(branch_uid,))
            else:
                rows = self.db.query("SELECT * FROM %s WHERE branch_uid=? AND lifecycle_state='active' ORDER BY rowid" % table,
                                     (branch_uid,))
            tables[table] = [dict(row) for row in rows]
        tables["memory_summaries"] = [dict(r) for r in self.db.query(
            "SELECT * FROM memory_summaries WHERE branch_uid=? ORDER BY summary_uid", (branch_uid,))]
        tables["memory_summary_lineage"] = [dict(r) for r in self.db.query(
            "SELECT l.* FROM memory_summary_lineage l JOIN memory_summaries p "
            "ON p.summary_uid=l.parent_summary_uid JOIN memory_summaries c "
            "ON c.summary_uid=l.child_summary_uid WHERE p.branch_uid=? AND c.branch_uid=? "
            "ORDER BY l.parent_summary_uid,l.child_summary_uid", (branch_uid,branch_uid))]
        # A tainted parent cannot seed a clean fork with stale summary text or
        # completed worker payloads. The child does not inherit the parent's taint.
        if self._summary_taint_state(branch_uid)["active"]:
            tables["summaries"] = []
            tables["memory_summaries"] = []
            tables["memory_summary_lineage"] = []
        deps = self.db.query(
            "SELECT d.* FROM record_deps d JOIN ledger p ON p.record_uid=d.parent_record_uid "
            "JOIN ledger c ON c.record_uid=d.child_record_uid WHERE p.branch_uid=? AND c.branch_uid=? "
            "AND p.lifecycle_state='active' AND c.lifecycle_state='active' ORDER BY d.parent_record_uid,d.child_record_uid",
            (branch_uid,branch_uid))
        tables["record_deps"] = [dict(row) for row in deps]
        lineage = self.db.query("SELECT snapshot_uid,parent_branch_uid,parent_state_version "
                                "FROM branch_snapshots WHERE child_branch_uid=?",(branch_uid,))
        return {"format":3,"schema_version":SCHEMA_VERSION,"parent_branch_uid":branch_uid,"parent_state_version":state_version,
                "parent_snapshot":dict(lineage[0]) if lineage else None,"tables":tables}

    def _insert_copied_row(self, table, row, overrides):
        copied = dict(row)
        copied.update(overrides)
        columns = list(copied.keys())
        sql = "INSERT INTO %s (%s) VALUES (%s)" % (table,",".join(columns),",".join("?" for _ in columns))
        self.db.exec(sql,tuple(copied[column] for column in columns))

    def _materialize_branch_snapshot(self, child_uid, snapshot):
        tables = snapshot["tables"]
        entity_map, event_map, record_map = {}, {}, {}
        for row in tables.get("entities",[]):
            new_uid = "ent-" + uuid.uuid4().hex[:16]
            entity_map[row["entity_uid"]] = new_uid
            self._insert_copied_row("entities",row,{"entity_uid":new_uid,"branch_uid":child_uid})
        for row in tables.get("events",[]):
            new_uid = "evt-" + uuid.uuid4().hex[:16]
            event_map[row["event_uid"]] = new_uid
            self._insert_copied_row("events",row,{"event_uid":new_uid,"branch_uid":child_uid})
        for row in tables.get("ledger",[]):
            record_map[row["record_uid"]] = "rec-" + uuid.uuid4().hex[:16]
        parent_uid = snapshot["parent_branch_uid"]
        for row in tables.get("ledger",[]):
            old_entity, old_event = row.get("entity_uid"), row.get("ref_event_uid")
            if old_entity is not None and old_entity not in entity_map:
                raise StorageError("fork snapshot has unresolved Ledger Entity reference")
            if old_event is not None and old_event not in event_map:
                raise StorageError("fork snapshot has unresolved Ledger Event reference")
            old_key = str(row["idempotency_key"])
            new_key = child_uid + old_key[len(parent_uid):] if old_key.startswith(parent_uid+"|") else child_uid+"|fork|"+old_key
            self._insert_copied_row("ledger",row,{
                "record_uid":record_map[row["record_uid"]],"branch_uid":child_uid,
                "entity_uid":entity_map.get(old_entity),"ref_event_uid":event_map.get(old_event),
                "idempotency_key":new_key})
        for row in tables.get("record_deps",[]):
            p, q = record_map.get(row["parent_record_uid"]), record_map.get(row["child_record_uid"])
            if p is None or q is None:
                raise StorageError("fork snapshot has unresolved Ledger dependency")
            self._insert_copied_row("record_deps",row,{"parent_record_uid":p,"child_record_uid":q})
        for table, uid_column, prefix in (("init_cards","card_uid","card"),
                                          ("summaries","summary_uid","sum"),
                                          ("scene_state","scene_uid","scn"),
                                          ("writing_scene_notes","note_uid","wnote"),
                                          ("writing_scene_beats","beat_uid","wbeat")):
            for row in tables.get(table,[]):
                self._insert_copied_row(table,row,{
                    uid_column:prefix+"-"+uuid.uuid4().hex[:16],"branch_uid":child_uid})

        scene_draft_map = {r["draft_uid"]:"sdraft-"+uuid.uuid4().hex[:16]
                           for r in tables.get("writing_scene_drafts",[])}
        chapter_draft_map = {r["draft_uid"]:"cdraft-"+uuid.uuid4().hex[:16]
                             for r in tables.get("writing_chapter_drafts",[])}
        for table, mapping in (("writing_scene_drafts",scene_draft_map),
                               ("writing_chapter_drafts",chapter_draft_map)):
            for row in tables.get(table,[]):
                old_parent = row.get("parent_draft_uid")
                if old_parent is not None and old_parent not in mapping:
                    raise StorageError("fork snapshot has unresolved parent draft reference")
                self._insert_copied_row(table,row,{
                    "draft_uid":mapping[row["draft_uid"]],"branch_uid":child_uid,
                    "parent_draft_uid":mapping.get(old_parent)})

        freeform_draft_map = {r["draft_uid"]:"fdraft-"+uuid.uuid4().hex[:16]
                              for r in tables.get("writing_freeform_drafts",[])}
        for row in tables.get("writing_freeform_drafts",[]):
            old_parent = row.get("parent_draft_uid")
            if old_parent is not None and old_parent not in freeform_draft_map:
                raise StorageError("fork snapshot has unresolved freeform parent draft reference")
            self._insert_copied_row("writing_freeform_drafts",row,{
                "draft_uid":freeform_draft_map[row["draft_uid"]], "branch_uid":child_uid,
                "parent_draft_uid":freeform_draft_map.get(old_parent)})

        for row in tables.get("writing_freeform_state",[]):
            old_accepted = row.get("accepted_draft_uid")
            if old_accepted is not None and old_accepted not in freeform_draft_map:
                raise StorageError("fork snapshot has unresolved freeform accepted pointer")
            self._insert_copied_row("writing_freeform_state",row,{
                "branch_uid":child_uid,"accepted_draft_uid":freeform_draft_map.get(old_accepted)})

        for row in tables.get("writing_character_arcs",[]):
            self._insert_copied_row("writing_character_arcs",row,{"branch_uid":child_uid})

        for row in tables.get("writing_freeform_audit",[]):
            old_draft = row.get("draft_uid")
            if old_draft is not None and old_draft not in freeform_draft_map:
                raise StorageError("fork snapshot has unresolved freeform audit draft reference")
            self._insert_copied_row("writing_freeform_audit",row,{
                "audit_uid":"faudit-"+uuid.uuid4().hex[:16], "branch_uid":child_uid,
                "draft_uid":freeform_draft_map.get(old_draft), "is_baseline":1})

        for row in tables.get("writing_audit",[]):
            mapping = scene_draft_map if row["object_type"] == "scene" else chapter_draft_map
            old_draft = row.get("draft_uid")
            if old_draft is not None and old_draft not in mapping:
                raise StorageError("fork snapshot has unresolved audit draft reference")
            self._insert_copied_row("writing_audit",row,{
                "audit_uid":"waudit-"+uuid.uuid4().hex[:16],
                "branch_uid":child_uid,"draft_uid":mapping.get(old_draft),"is_baseline":1})

        for row in tables.get("writing_object_state",[]):
            mapping = scene_draft_map if row["object_type"] == "scene" else chapter_draft_map
            old_accepted = row.get("accepted_draft_uid")
            if old_accepted is not None and old_accepted not in mapping:
                raise StorageError("fork snapshot has unresolved accepted draft pointer")
            self._insert_copied_row("writing_object_state",row,{
                "branch_uid":child_uid,"accepted_draft_uid":mapping.get(old_accepted)})

        # Scene identities are story-shared; placements are copied per branch.
        # Preserve the exact parent order/visibility snapshot, not legacy indices.
        for row in tables.get("writing_scene_placements",[]):
            self._insert_copied_row("writing_scene_placements",row,{"branch_uid":child_uid})

        summary_map = {r["summary_uid"]: "msum-" + uuid.uuid4().hex[:16]
                       for r in tables.get("memory_summaries", [])}
        for row in tables.get("memory_summaries", []):
            if row["target_type"] not in ("scene", "chapter"):
                raise StorageError("fork snapshot has unsupported Summary target")
            mapping = scene_draft_map if row["target_type"] == "scene" else chapter_draft_map
            source = row["source_draft_uid"]
            if source not in mapping:
                raise StorageError("fork snapshot has unresolved Summary draft")
            self._insert_copied_row("memory_summaries", row, {
                "summary_uid": summary_map[row["summary_uid"]], "branch_uid": child_uid,
                "source_draft_uid": mapping[source]})
        for row in tables.get("memory_summary_lineage", []):
            parent = summary_map.get(row["parent_summary_uid"])
            child = summary_map.get(row["child_summary_uid"])
            if not parent or not child:
                raise StorageError("fork snapshot has unresolved Summary lineage")
            self._insert_copied_row("memory_summary_lineage", row, {
                "parent_summary_uid": parent, "child_summary_uid": child})

    def _verify_materialized_snapshot(self, child_uid, snapshot):
        expected = snapshot["tables"]
        for table in ("entities","events","ledger","init_cards","summaries","scene_state",
                      "writing_object_state","writing_scene_notes","writing_scene_beats","writing_scene_drafts","writing_chapter_drafts","writing_audit",
                      "writing_freeform_state","writing_freeform_drafts","writing_freeform_audit","writing_character_arcs",
                      "memory_summaries") + (("writing_scene_placements",)
                          if self._has_scene_placements()
                          and "writing_scene_placements" in expected else ()):
            count = self.db.query("SELECT COUNT(*) AS n FROM %s WHERE branch_uid=?" % table,(child_uid,))[0]["n"]
            if count != len(expected.get(table,[])):
                raise StorageError("fork materialization row-count mismatch: "+table)
        count = self.db.query(
            "SELECT COUNT(*) AS n FROM record_deps d "
            "JOIN ledger p ON p.record_uid=d.parent_record_uid "
            "JOIN ledger q ON q.record_uid=d.child_record_uid "
            "WHERE p.branch_uid=? AND q.branch_uid=?",(child_uid,child_uid))[0]["n"]
        if count != len(expected.get("record_deps",[])):
            raise StorageError("fork materialization row-count mismatch: record_deps")
        links = self.db.query(
            "SELECT COUNT(*) AS n FROM memory_summary_lineage l JOIN memory_summaries p "
            "ON p.summary_uid=l.parent_summary_uid JOIN memory_summaries c ON c.summary_uid=l.child_summary_uid "
            "WHERE p.branch_uid=? AND c.branch_uid=?", (child_uid,child_uid))[0]["n"]
        if links != len(expected.get("memory_summary_lineage", [])):
            raise StorageError("fork materialization Summary lineage count mismatch")
        if "writing_scene_placements" in expected:
            expected_placements = sorted(
                [(child_uid,row["scene_uid"],row["chapter_uid"],row["sort_key"],
                  row["visibility_state"],row["updated_at"])
                 for row in expected["writing_scene_placements"]],
                key=lambda row:(row[2],row[3],row[1]))
            actual_placements = [tuple(row) for row in self.db.query(
                "SELECT branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at "
                "FROM writing_scene_placements WHERE branch_uid=? "
                "ORDER BY chapter_uid,sort_key COLLATE BINARY,scene_uid",
                (child_uid,))]
            if actual_placements != expected_placements:
                raise StorageError("fork materialization placement snapshot mismatch")
        dangling = self.db.query(
            "SELECT COUNT(*) AS n FROM memory_summaries s "
            "LEFT JOIN writing_scene_drafts d ON s.target_type='scene' AND d.branch_uid=s.branch_uid "
            "AND d.scene_uid=s.target_uid AND d.draft_uid=s.source_draft_uid AND d.content_hash=s.source_content_hash "
            "LEFT JOIN writing_chapter_drafts c ON s.target_type='chapter' AND c.branch_uid=s.branch_uid "
            "AND c.chapter_uid=s.target_uid AND c.draft_uid=s.source_draft_uid AND c.content_hash=s.source_content_hash "
            "WHERE s.branch_uid=? AND ((s.target_type='scene' AND d.draft_uid IS NULL) "
            "OR (s.target_type='chapter' AND c.draft_uid IS NULL) OR s.target_type NOT IN ('scene','chapter'))",
            (child_uid,))[0]["n"]
        if dangling:
            raise StorageError("fork materialization contains invalid Summary draft references")
        dangling = self.db.query("SELECT COUNT(*) AS n FROM ledger l LEFT JOIN events e ON e.event_uid=l.ref_event_uid "
                                 "WHERE l.branch_uid=? AND l.ref_event_uid IS NOT NULL AND (e.event_uid IS NULL OR e.branch_uid<>?)",
                                 (child_uid,child_uid))[0]["n"]
        if dangling:
            raise StorageError("fork materialization contains cross-branch Event references")
        dangling = self.db.query("SELECT COUNT(*) AS n FROM ledger l LEFT JOIN entities e ON e.entity_uid=l.entity_uid "
                                 "WHERE l.branch_uid=? AND l.entity_uid IS NOT NULL AND (e.entity_uid IS NULL OR e.branch_uid<>?)",
                                 (child_uid,child_uid))[0]["n"]
        if dangling:
            raise StorageError("fork materialization contains cross-branch Entity references")
        dangling = self.db.query(
            "SELECT COUNT(*) AS n FROM writing_object_state s "
            "LEFT JOIN writing_scene_drafts d ON s.object_type='scene' AND d.branch_uid=s.branch_uid "
            "AND d.scene_uid=s.object_uid AND d.draft_uid=s.accepted_draft_uid "
            "LEFT JOIN writing_chapter_drafts c ON s.object_type='chapter' AND c.branch_uid=s.branch_uid "
            "AND c.chapter_uid=s.object_uid AND c.draft_uid=s.accepted_draft_uid "
            "WHERE s.branch_uid=? AND s.accepted_draft_uid IS NOT NULL "
            "AND ((s.object_type='scene' AND d.draft_uid IS NULL) OR (s.object_type='chapter' AND c.draft_uid IS NULL))",
            (child_uid,))[0]["n"]
        if dangling:
            raise StorageError("fork materialization contains dangling accepted draft pointers")
        dangling = self.db.query(
            "SELECT COUNT(*) AS n FROM writing_freeform_state s "
            "LEFT JOIN writing_freeform_drafts d ON d.branch_uid=s.branch_uid "
            "AND d.document_uid=s.document_uid AND d.draft_uid=s.accepted_draft_uid "
            "WHERE s.branch_uid=? AND s.accepted_draft_uid IS NOT NULL AND d.draft_uid IS NULL",
            (child_uid,))[0]["n"]
        if dangling:
            raise StorageError("fork materialization contains dangling freeform accepted pointers")


    # ---------- Cherry-pick between branches (Phase 6 slice 14, p. 307) ----------
    #
    # Fail-closed by the fork pattern above: a cherry-pick moves explicit
    # rows in ONE transaction, verifies both branches' state_version
    # (source read-only: unchanged; target: +1 exactly), remaps every
    # branch-local UID, and refuses — never partially writes — whenever a
    # dependency cannot be resolved in the target (the fork materializer
    # raises StorageError on unresolved references; same discipline here).
    # No public create/accept calls are reused because each opens its own
    # transaction; the inserts below are fork-style raw copies plus one
    # explicit version bump per affected branch.


    # ---------- Writing Draft / Acceptance Manager ----------

    def list_branches(self):
        """Return branch metadata for local authoring clients; never expose internal DB objects."""
        return [dict(row) for row in self.db.query(
            "SELECT branch_uid,story_uid,chat_uid,parent_branch_uid,created_at,state_version "
            "FROM branches ORDER BY created_at DESC,branch_uid")]
