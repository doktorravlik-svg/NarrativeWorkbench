"""BranchMixin: extracted Adapter subsystem; behavior-preserving modularization."""
from .common import *

class BranchMixin:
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
                if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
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
            if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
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
        if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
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
                          if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'")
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

    def _cp_check_versions(self, source_uid, target_uid, source_version, target_version):
        if source_uid == target_uid:
            raise StorageError("cherry-pick source and target branches must differ")
        rows = self.db.query(
            "SELECT branch_uid,story_uid,state_version FROM branches WHERE branch_uid IN (?,?)",
            (source_uid, target_uid))
        by_uid = {r["branch_uid"]: r for r in rows}
        if source_uid not in by_uid or target_uid not in by_uid:
            raise StorageError("cherry-pick branch not found")
        if by_uid[source_uid]["story_uid"] != by_uid[target_uid]["story_uid"]:
            raise StorageError("cherry-pick branches belong to different stories")
        if by_uid[source_uid]["state_version"] != source_version:
            raise VersionConflict("source branch state changed")
        if by_uid[target_uid]["state_version"] != target_version:
            raise VersionConflict("target branch state changed")

    def _cp_bump_target(self, target_uid, target_version):
        if self.db.exec(
                "UPDATE branches SET state_version=state_version+1 "
                "WHERE branch_uid=? AND state_version=?",
                (target_uid, target_version)).rowcount != 1:
            raise VersionConflict("target branch changed during cherry-pick")

    def _cp_require_reason(self, reason):
        if not isinstance(reason, str) or not reason.strip():
            raise StorageError("cherry-pick requires an audit reason")

    def _cp_insert(self, table, row, overrides):
        copied = dict(row)
        copied.update(overrides)
        columns = list(copied.keys())
        sql = "INSERT INTO %s (%s) VALUES (%s)" % (
            table, ",".join(columns), ",".join("?" for _ in columns))
        self.db.exec(sql, tuple(copied[column] for column in columns))

    def cherry_pick_ledger_record(self, source_uid, target_uid, record_uid,
                                  source_version, target_version, reason=""):
        """Copy the source-branch connected dependency component atomically.

        Dependency edges are undirected for closure discovery: every record
        reachable from the selected record through either endpoint moves as a
        unit. Cross-branch components, inactive records, and unresolved Entity
        or Event counterparts fail closed. Entity identity is
        (entity_type, normalized_name); Event identity is (seq, content_hash).
        A durable audit mapping makes retries idempotent.
        """
        self._cp_require_reason(reason)
        self.db.begin()
        try:
            self._cp_check_versions(source_uid, target_uid, source_version, target_version)
            selected = self.db.query(
                "SELECT * FROM ledger WHERE branch_uid=? AND record_uid=? "
                "AND lifecycle_state='active'", (source_uid, record_uid))
            if not selected:
                raise StorageError("active ledger record not found in source branch")

            # UNION (not UNION ALL) makes this terminate for cycles and
            # deduplicates diamond-shaped dependency graphs.
            component_rows = self.db.query(
                "WITH RECURSIVE component(record_uid) AS ("
                " SELECT ? UNION "
                " SELECT CASE WHEN d.parent_record_uid=c.record_uid "
                "             THEN d.child_record_uid ELSE d.parent_record_uid END "
                " FROM record_deps d JOIN component c "
                " ON d.parent_record_uid=c.record_uid OR d.child_record_uid=c.record_uid"
                ") SELECT record_uid FROM component ORDER BY record_uid",
                (record_uid,))
            component_uids = [r["record_uid"] for r in component_rows]
            by_uid = {}
            chunk = chunk_size_for_sqlite(self.db, reserve=1)
            for offset in range(0, len(component_uids), chunk):
                batch = component_uids[offset:offset + chunk]
                placeholders = ",".join("?" for _ in batch)
                rows = self.db.query(
                    "SELECT * FROM ledger WHERE record_uid IN (" + placeholders + ") "
                    "ORDER BY record_uid", tuple(batch))
                for row in rows:
                    by_uid[row["record_uid"]] = dict(row)
            if set(by_uid) != set(component_uids):
                raise StorageError("ledger dependency component contains a missing endpoint")
            source_rows = [by_uid[uid] for uid in component_uids]
            for uid, row in by_uid.items():
                if row["branch_uid"] != source_uid:
                    raise StorageError(
                        "ledger dependency component crosses branch boundary at %s" % uid)
                if row["lifecycle_state"] != "active":
                    raise StorageError(
                        "ledger dependency component contains inactive record %s" % uid)

            deps = []
            seen_deps = set()
            for offset in range(0, len(component_uids), chunk):
                batch = component_uids[offset:offset + chunk]
                placeholders = ",".join("?" for _ in batch)
                rows = self.db.query(
                    "SELECT parent_record_uid,child_record_uid FROM record_deps "
                    "WHERE parent_record_uid IN (" + placeholders + ") "
                    "ORDER BY parent_record_uid,child_record_uid",
                    tuple(batch))
                for row in rows:
                    key = (row["parent_record_uid"], row["child_record_uid"])
                    if key in seen_deps:
                        continue
                    seen_deps.add(key)
                    deps.append(dict(row))
            deps.sort(key=lambda d: (d["parent_record_uid"], d["child_record_uid"]))
            if any(d["parent_record_uid"] not in by_uid or
                   d["child_record_uid"] not in by_uid for d in deps):
                raise StorageError("ledger dependency closure is incomplete")

            # Hash the complete persisted source rows, not only content_hash:
            # metadata/reference edits must invalidate a previously saved map.
            component_fingerprint = sha256({
                "records": source_rows,
                "dependencies": deps,
            })

            prior = self.db.query(
                "SELECT * FROM cherry_pick_ledger_audit "
                "WHERE source_branch_uid=? AND target_branch_uid=? AND source_record_uid=?",
                (source_uid, target_uid, record_uid))
            if prior:
                audit = dict(prior[0])
                if audit["source_component_hash"] != component_fingerprint:
                    raise StorageError(
                        "source Ledger component changed since its previous cherry-pick")
                saved_map = json.loads(audit["target_record_map"])
                for old_uid in component_uids:
                    source_row = by_uid[old_uid]
                    target_rows = self.db.query(
                        "SELECT * FROM ledger WHERE branch_uid=? AND record_uid=?",
                        (target_uid, saved_map.get(old_uid)))
                    if not target_rows:
                        raise StorageError("previous cherry-pick target component is incomplete")
                    target_row = dict(target_rows[0])
                    for column, value in source_row.items():
                        if column in ("record_uid", "branch_uid", "idempotency_key",
                                      "entity_uid", "ref_event_uid"):
                            continue
                        if target_row.get(column) != value:
                            raise StorageError("previous cherry-pick target record was modified")
                    if source_row.get("entity_uid") is None and target_row.get("entity_uid") is not None:
                        raise StorageError("previous cherry-pick gained an unexpected Entity reference")
                    if source_row.get("ref_event_uid") is None and target_row.get("ref_event_uid") is not None:
                        raise StorageError("previous cherry-pick gained an unexpected Event reference")
                    if target_row.get("idempotency_key") != target_uid + "|cherrypick|" + old_uid:
                        raise StorageError("previous cherry-pick idempotency key changed")
                    if source_row.get("entity_uid") is not None:
                        source_entity = self.db.query(
                            "SELECT entity_type,normalized_name FROM entities "
                            "WHERE branch_uid=? AND entity_uid=?",
                            (source_uid, source_row["entity_uid"]))
                        target_entity = self.db.query(
                            "SELECT entity_type,normalized_name FROM entities "
                            "WHERE branch_uid=? AND entity_uid=?",
                            (target_uid, target_row.get("entity_uid")))
                        if (not source_entity or not target_entity or
                                dict(source_entity[0]) != dict(target_entity[0])):
                            raise StorageError("previous cherry-pick Entity mapping changed")
                    if source_row.get("ref_event_uid") is not None:
                        source_event = self.db.query(
                            "SELECT seq,content_hash,lifecycle_state FROM events "
                            "WHERE branch_uid=? AND event_uid=?",
                            (source_uid, source_row["ref_event_uid"]))
                        target_event = self.db.query(
                            "SELECT seq,content_hash,lifecycle_state FROM events "
                            "WHERE branch_uid=? AND event_uid=?",
                            (target_uid, target_row.get("ref_event_uid")))
                        if (not source_event or not target_event or
                                dict(source_event[0]) != dict(target_event[0]) or
                                target_event[0]["lifecycle_state"] != "active"):
                            raise StorageError("previous cherry-pick Event mapping changed")
                    if target_row["lifecycle_state"] != "active":
                        raise StorageError("previous cherry-pick target record is inactive")
                for dep in deps:
                    edge = self.db.query(
                        "SELECT 1 FROM record_deps WHERE parent_record_uid=? AND child_record_uid=?",
                        (saved_map[dep["parent_record_uid"]],
                         saved_map[dep["child_record_uid"]]))
                    if not edge:
                        raise StorageError("previous cherry-pick dependency edge is missing")
                result = {
                    "record_uid": saved_map[record_uid],
                    "source_record_uid": record_uid,
                    "source_branch_uid": source_uid,
                    "target_branch_uid": target_uid,
                    "records_moved": len(component_uids),
                    "records_inserted": 0,
                    "records_reused": len(component_uids),
                    "dependencies_moved": len(deps),
                    "dependencies_inserted": 0,
                    "idempotency_key": target_uid + "|cherrypick|" + record_uid,
                    "reused": True,
                    "audit_reason": audit["reason"],
                }
                self.db.commit()
                return result

            # Resolve every source reference to the equivalent object in the
            # target branch. Never reuse source UIDs across a fork boundary.
            entity_map = {}
            event_map = {}
            for row in source_rows:
                entity_uid = row.get("entity_uid")
                if entity_uid is not None and entity_uid not in entity_map:
                    source_entity = self.db.query(
                        "SELECT entity_type,normalized_name FROM entities "
                        "WHERE branch_uid=? AND entity_uid=?",
                        (source_uid, entity_uid))
                    if not source_entity:
                        raise StorageError("source ledger Entity reference is unresolved")
                    matches = self.db.query(
                        "SELECT entity_uid FROM entities WHERE branch_uid=? "
                        "AND entity_type=? AND normalized_name=?",
                        (target_uid, source_entity[0]["entity_type"],
                         source_entity[0]["normalized_name"]))
                    if len(matches) != 1:
                        raise StorageError(
                            "target Entity counterpart is missing or ambiguous: %s" %
                            source_entity[0]["normalized_name"])
                    entity_map[entity_uid] = matches[0]["entity_uid"]

                event_uid = row.get("ref_event_uid")
                if event_uid is not None and event_uid not in event_map:
                    source_event = self.db.query(
                        "SELECT seq,content_hash,lifecycle_state FROM events "
                        "WHERE branch_uid=? AND event_uid=?",
                        (source_uid, event_uid))
                    if not source_event or source_event[0]["lifecycle_state"] != "active":
                        raise StorageError("source ledger Event reference is unresolved or inactive")
                    matches = self.db.query(
                        "SELECT event_uid FROM events WHERE branch_uid=? AND seq=? "
                        "AND content_hash=? AND lifecycle_state='active'",
                        (target_uid, source_event[0]["seq"], source_event[0]["content_hash"]))
                    if len(matches) != 1:
                        raise StorageError(
                            "target Event counterpart is missing or ambiguous at seq %s" %
                            source_event[0]["seq"])
                    event_map[event_uid] = matches[0]["event_uid"]

            record_map = {}
            rows_to_insert = []
            for old_uid in component_uids:
                row = by_uid[old_uid]
                new_key = target_uid + "|cherrypick|" + old_uid
                expected_entity = entity_map.get(row.get("entity_uid")) if row.get("entity_uid") is not None else None
                expected_event = event_map.get(row.get("ref_event_uid")) if row.get("ref_event_uid") is not None else None
                clash = self.db.query(
                    "SELECT * FROM ledger WHERE branch_uid=? AND idempotency_key=?",
                    (target_uid, new_key))
                if clash:
                    existing = dict(clash[0])
                    for column, value in row.items():
                        if column in ("record_uid", "branch_uid", "idempotency_key",
                                      "entity_uid", "ref_event_uid"):
                            continue
                        if existing.get(column) != value:
                            raise StorageError(
                                "target Ledger idempotency key conflicts with different content")
                    if (existing.get("entity_uid") != expected_entity or
                            existing.get("ref_event_uid") != expected_event):
                        raise StorageError(
                            "target Ledger idempotency key conflicts with different references")
                    record_map[old_uid] = existing["record_uid"]
                else:
                    record_map[old_uid] = "rec-" + uuid.uuid4().hex
                    rows_to_insert.append(old_uid)

            for old_uid in rows_to_insert:
                row = by_uid[old_uid]
                new_key = target_uid + "|cherrypick|" + old_uid
                overrides = {
                    "record_uid": record_map[old_uid],
                    "branch_uid": target_uid,
                    "idempotency_key": new_key,
                    "entity_uid": entity_map.get(row.get("entity_uid"))
                        if row.get("entity_uid") is not None else None,
                    "ref_event_uid": event_map.get(row.get("ref_event_uid"))
                        if row.get("ref_event_uid") is not None else None,
                }
                self._cp_insert("ledger", row, overrides)

            dependencies_inserted = 0
            for dep in deps:
                parent_uid = record_map[dep["parent_record_uid"]]
                child_uid = record_map[dep["child_record_uid"]]
                existing_edge = self.db.query(
                    "SELECT 1 FROM record_deps WHERE parent_record_uid=? AND child_record_uid=?",
                    (parent_uid, child_uid))
                if not existing_edge:
                    self.db.exec(
                        "INSERT INTO record_deps(parent_record_uid,child_record_uid) VALUES (?,?)",
                        (parent_uid, child_uid))
                    dependencies_inserted += 1

            self.db.exec(
                "INSERT INTO cherry_pick_ledger_audit "
                "(audit_uid,source_branch_uid,target_branch_uid,source_record_uid,"
                "target_record_uid,source_component_hash,target_record_map,reason,created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                ("cpaudit-" + uuid.uuid4().hex, source_uid, target_uid, record_uid,
                 record_map[record_uid], component_fingerprint,
                 json.dumps(record_map, ensure_ascii=False, sort_keys=True),
                 reason.strip(), now_ts()))
            self._cp_bump_target(target_uid, target_version)
            result = {
                "record_uid": record_map[record_uid],
                "source_record_uid": record_uid,
                "source_branch_uid": source_uid,
                "target_branch_uid": target_uid,
                "records_moved": len(component_uids),
                "records_inserted": len(rows_to_insert),
                "records_reused": len(component_uids) - len(rows_to_insert),
                "dependencies_moved": len(deps),
                "dependencies_inserted": dependencies_inserted,
                "idempotency_key": target_uid + "|cherrypick|" + record_uid,
                "reused": False,
            }
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def cherry_pick_scene(self, source_uid, target_uid, scene_uid,
                          source_version, target_version, reason=""):
        """Move a whole scene chain (drafts, notes, beats, audit, state).

        Fail-closed like fork: if any source draft's parent is outside the
        copied chain, or the source accepted pointer/state cannot be
        resolved, the whole operation refuses with ``StorageError`` and
        nothing is written. Target drafts keep their version numbers
        offset above the target's current max; target notes/beats merge
        after existing order indexes. Source branch is never mutated.
        """
        self._cp_require_reason(reason)
        self.db.begin()
        try:
            self._cp_check_versions(source_uid, target_uid, source_version, target_version)
            if not self._writing_object_belongs(source_uid, "scene", scene_uid):
                raise StorageError("source scene does not belong to source branch story")
            if not self._writing_object_belongs(target_uid, "scene", scene_uid):
                raise StorageError("target scene does not belong to target branch story")
            drafts = [dict(r) for r in self.db.query(
                "SELECT * FROM writing_scene_drafts WHERE branch_uid=? AND scene_uid=? "
                "ORDER BY version_no", (source_uid, scene_uid))]
            if not drafts:
                raise StorageError("source scene has no drafts to cherry-pick")
            for draft in drafts:
                if hashlib.sha256(draft["content"].encode("utf-8")).hexdigest() != draft["content_hash"]:
                    raise StorageError("source draft content hash mismatch: %s" % draft["draft_uid"])
            source_ids = {d["draft_uid"] for d in drafts}
            for draft in drafts:
                parent = draft.get("parent_draft_uid")
                if parent is not None and parent not in source_ids:
                    raise StorageError("source draft parent is outside the scene chain")
            state_rows = self.db.query(
                "SELECT * FROM writing_object_state WHERE branch_uid=? AND object_type='scene' "
                "AND object_uid=?", (source_uid, scene_uid))
            source_state = dict(state_rows[0]) if state_rows else None
            accepted_uid = source_state.get("accepted_draft_uid") if source_state else None
            if accepted_uid is not None and accepted_uid not in source_ids:
                raise StorageError("source accepted pointer is outside the scene chain")
            notes = [dict(r) for r in self.db.query(
                "SELECT * FROM writing_scene_notes WHERE branch_uid=? AND scene_uid=? "
                "ORDER BY order_index,note_uid", (source_uid, scene_uid))]
            beats = [dict(r) for r in self.db.query(
                "SELECT * FROM writing_scene_beats WHERE branch_uid=? AND scene_uid=? "
                "ORDER BY beat_order,beat_uid", (source_uid, scene_uid))]
            target_rows = self.db.query(
                "SELECT accepted_draft_uid FROM writing_object_state WHERE branch_uid=? "
                "AND object_type='scene' AND object_uid=?", (target_uid, scene_uid))
            old_accepted_uid = target_rows[0]["accepted_draft_uid"] if target_rows else None
            if old_accepted_uid is not None:
                old = self.db.query("SELECT status FROM writing_scene_drafts WHERE branch_uid=? AND scene_uid=? AND draft_uid=?", (target_uid, scene_uid, old_accepted_uid))
                if not old or old[0]["status"] != "accepted":
                    raise StorageError("target accepted pointer is dangling")
            base_version = self.db.query(
                "SELECT COALESCE(MAX(version_no),0) AS n FROM writing_scene_drafts "
                "WHERE branch_uid=? AND scene_uid=?", (target_uid, scene_uid))[0]["n"]
            draft_map = {}
            for index, draft in enumerate(drafts, 1):
                new_uid = "sdraft-" + uuid.uuid4().hex
                draft_map[draft["draft_uid"]] = new_uid
                self._cp_insert("writing_scene_drafts", draft, {
                    "draft_uid": new_uid, "branch_uid": target_uid,
                    "version_no": base_version + index,
                    "parent_draft_uid": draft_map.get(draft.get("parent_draft_uid")),
                    "status": "accepted" if draft["draft_uid"] == accepted_uid else "candidate",
                    "accepted_at": draft.get("accepted_at") if draft["draft_uid"] == accepted_uid else None,
                })
            note_base = self.db.query(
                "SELECT COALESCE(MAX(order_index),-1)+1 AS n FROM writing_scene_notes "
                "WHERE branch_uid=? AND scene_uid=?", (target_uid, scene_uid))[0]["n"]
            for offset, note in enumerate(notes):
                self._cp_insert("writing_scene_notes", note, {
                    "note_uid": "wnote-" + uuid.uuid4().hex,
                    "branch_uid": target_uid, "order_index": note_base + offset})
            beat_base = self.db.query(
                "SELECT COALESCE(MAX(beat_order),-1)+1 AS n FROM writing_scene_beats "
                "WHERE branch_uid=? AND scene_uid=?", (target_uid, scene_uid))[0]["n"]
            for offset, beat in enumerate(beats):
                self._cp_insert("writing_scene_beats", beat, {
                    "beat_uid": "wbeat-" + uuid.uuid4().hex,
                    "branch_uid": target_uid, "beat_order": beat_base + offset})
            audit_rows = self.db.query(
                "SELECT * FROM writing_audit WHERE branch_uid=? AND object_type='scene' "
                "AND object_uid=? ORDER BY created_at,audit_uid", (source_uid, scene_uid))
            for row in audit_rows:
                copied = dict(row)
                old_draft = copied.get("draft_uid")
                if old_draft is not None and old_draft not in draft_map:
                    raise StorageError("source audit draft reference is outside the scene chain")
                self._cp_insert("writing_audit", copied, {
                    "audit_uid": "waudit-" + uuid.uuid4().hex,
                    "branch_uid": target_uid, "is_baseline": 1,
                    "draft_uid": draft_map.get(old_draft)})
            if source_state:
                new_state = dict(source_state)
                new_state.update({
                    "branch_uid": target_uid,
                    "accepted_draft_uid": draft_map.get(accepted_uid),
                })
                self.db.exec(
                    "DELETE FROM writing_object_state WHERE branch_uid=? "
                    "AND object_type='scene' AND object_uid=?", (target_uid, scene_uid))
                self._cp_insert("writing_object_state", new_state, {})
            if old_accepted_uid is not None:
                self.db.exec("UPDATE writing_scene_drafts SET status='archived' WHERE branch_uid=? AND scene_uid=? AND draft_uid=?", (target_uid, scene_uid, old_accepted_uid))
            self._writing_audit(target_uid, "scene", scene_uid,
                                draft_map.get(accepted_uid), "accepted",
                                after_hash=source_state.get("content_hash") if source_state else None,
                                reason="cherry-picked scene from %s: %s" % (source_uid, reason.strip()))
            # No explicit bump: object-state/notes/beats inserts already
            # advanced the target version via triggers (fork-style).
            if source_state and source_state.get("lifecycle_state") == "active":
                if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
                    chapter = self.db.query(
                        "SELECT chapter_uid FROM writing_scene_placements WHERE branch_uid=? AND scene_uid=?",
                        (target_uid,scene_uid))
                else:
                    chapter = self.db.query("SELECT chapter_uid FROM writing_scenes WHERE scene_uid=?", (scene_uid,))
                if chapter:
                    version = self.get_state_version(target_uid)
                    for kind in ("one_line", "detailed"):
                        self._schedule_chapter_rollup_in_transaction(target_uid, chapter[0]["chapter_uid"], version, kind)
            # object_state delete+insert and note/beat inserts bump version via triggers.
            expected_target_version = (
                target_version
                + len(notes)
                + len(beats)
                + (1 if source_state else 0)
                + (1 if (source_state and bool(target_rows)) else 0)
            )
            if self.get_state_version(target_uid) != expected_target_version:
                raise VersionConflict("unexpected target branch version delta during scene cherry-pick")
            result = {"scene_uid": scene_uid, "drafts": len(drafts),
                      "notes": len(notes), "beats": len(beats),
                      "source_branch_uid": source_uid, "target_branch_uid": target_uid,
                      "accepted_draft_uid": draft_map.get(accepted_uid)}
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def cherry_pick_accepted_draft(self, source_uid, target_uid, object_type,
                                   object_uid, draft_uid, source_version,
                                   target_version, reason=""):
        """Move one accepted draft's content into the target branch.

        The source draft must be the source object's current
        ``accepted_draft_uid`` pointer (fail-closed otherwise). In the
        target a NEW child Candidate is created (parent = target's current
        accepted draft, or ``None``) and accepted in the same transaction,
        so the target's append-only history/audit stay intact and the
        source branch is never mutated. ``source_type="manual"`` with a
        metadata marker keeps provenance honest (not ``generation``).
        """
        self._cp_require_reason(reason)
        if object_type not in ("scene", "chapter"):
            raise StorageError("object_type must be scene or chapter")
        table, key = self._draft_table(object_type)
        self.db.begin()
        try:
            self._cp_check_versions(source_uid, target_uid, source_version, target_version)
            if not self._writing_object_belongs(source_uid, object_type, object_uid):
                raise StorageError("source writing object does not belong to source branch story")
            if not self._writing_object_belongs(target_uid, object_type, object_uid):
                raise StorageError("target writing object does not belong to target branch story")
            rows = self.db.query(
                "SELECT * FROM %s WHERE branch_uid=? AND %s=? AND draft_uid=?" % (table, key),
                (source_uid, object_uid, draft_uid))
            if not rows:
                raise StorageError("source draft not found in source branch")
            source_draft = dict(rows[0])
            if hashlib.sha256(source_draft["content"].encode("utf-8")).hexdigest() != source_draft["content_hash"]:
                raise StorageError("source draft content hash mismatch")
            state = self.db.query(
                "SELECT accepted_draft_uid FROM writing_object_state WHERE branch_uid=? "
                "AND object_type=? AND object_uid=? AND lifecycle_state='active'",
                (source_uid, object_type, object_uid))
            if not state or state[0]["accepted_draft_uid"] != draft_uid:
                raise StorageError("only the currently accepted draft can be cherry-picked")
            if source_draft["status"] != "accepted":
                raise StorageError("source draft is not accepted")
            target_state = self.db.query(
                "SELECT accepted_draft_uid FROM writing_object_state WHERE branch_uid=? "
                "AND object_type=? AND object_uid=? AND lifecycle_state='active'",
                (target_uid, object_type, object_uid))
            target_parent = target_state[0]["accepted_draft_uid"] if target_state else None
            if target_parent:
                old = self.db.query(
                    "SELECT status FROM %s WHERE branch_uid=? AND draft_uid=?" % table,
                    (target_uid, target_parent))
                if not old or old[0]["status"] != "accepted":
                    raise StorageError("target accepted pointer is dangling")
            next_version = self.db.query(
                "SELECT COALESCE(MAX(version_no),0)+1 AS n FROM %s "
                "WHERE branch_uid=? AND %s=?" % (table, key),
                (target_uid, object_uid))[0]["n"]
            new_uid = ("sdraft-" if object_type == "scene" else "cdraft-") + uuid.uuid4().hex
            now = now_ts()
            metadata = json.dumps({
                "cherry_pick": {"source_branch_uid": source_uid,
                                 "source_draft_uid": draft_uid,
                                 "source_content_hash": source_draft["content_hash"]},
            }, ensure_ascii=False, sort_keys=True)
            self._cp_insert(table, source_draft, {
                "draft_uid": new_uid, "branch_uid": target_uid,
                "version_no": next_version, "status": "accepted",
                "source_type": "manual", "parent_draft_uid": target_parent,
                "reason": reason.strip(), "metadata": metadata,
                "created_at": now, "accepted_at": now,
            })
            # Switch the accepted pointer BEFORE archiving the old draft:
            # a trigger forbids archiving the currently accepted draft.
            if target_state:
                self.db.exec(
                    "UPDATE writing_object_state SET accepted_draft_uid=?,status='accepted',"
                    "content_hash=?,updated_at=? WHERE branch_uid=? AND object_type=? AND object_uid=?",
                    (new_uid, source_draft["content_hash"], now,
                     target_uid, object_type, object_uid))
            else:
                self.db.exec(
                    "INSERT INTO writing_object_state (branch_uid,object_type,object_uid,status,"
                    "outline_text,accepted_draft_uid,metadata,content_hash,lifecycle_state,updated_at) "
                    "VALUES (?,?,?,'accepted','',?,'{}',?,'active',?)",
                    (target_uid, object_type, object_uid, new_uid,
                     source_draft["content_hash"], now))
            if target_parent:
                self.db.exec("UPDATE %s SET status='archived' WHERE branch_uid=? AND draft_uid=?"
                             % table, (target_uid, target_parent))
            self._writing_audit(target_uid, object_type, object_uid, new_uid,
                                "accepted", before_hash=None,
                                after_hash=source_draft["content_hash"],
                                reason="cherry-picked from %s: %s" % (source_uid, reason.strip()))
            # Read the authoritative post-trigger version and reconcile both scene
            # rollups in this same transaction; never use target_version + 1.
            resulting_version = self.get_state_version(target_uid)
            if object_type == "scene":
                if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
                    chapter_rows = self.db.query(
                        "SELECT chapter_uid FROM writing_scene_placements WHERE branch_uid=? AND scene_uid=?",
                        (target_uid,object_uid))
                else:
                    chapter_rows = self.db.query(
                        "SELECT chapter_uid FROM writing_scenes WHERE scene_uid=?", (object_uid,))
                if len(chapter_rows) != 1:
                    raise StorageError("scene chapter is missing or ambiguous")
                for kind in ("one_line", "detailed"):
                    self._schedule_chapter_rollup_in_transaction(
                        target_uid, chapter_rows[0]["chapter_uid"], resulting_version, kind)
            result = {"draft_uid": new_uid, "version_no": next_version,
                      "source_branch_uid": source_uid, "source_draft_uid": draft_uid,
                      "target_branch_uid": target_uid, "object_type": object_type,
                      "object_uid": object_uid, "content_hash": source_draft["content_hash"]}
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    # ---------- Writing Draft / Acceptance Manager ----------

    def list_branches(self):
        """Return branch metadata for local authoring clients; never expose internal DB objects."""
        return [dict(row) for row in self.db.query(
            "SELECT branch_uid,story_uid,chat_uid,parent_branch_uid,created_at,state_version "
            "FROM branches ORDER BY created_at DESC,branch_uid")]
