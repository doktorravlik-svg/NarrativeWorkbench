"""LifecycleMixin: extracted Adapter subsystem; behavior-preserving modularization."""
from .common import *

class LifecycleMixin:
    def _invalidate_dependents(self, branch_uid, source_message_uid, source_swipe_uid=None, parent_states=('tombstoned',), before_revision=None):
        """Invalidate every transitive Ledger descendant of tombstoned source rows.

        record_deps has no branch column, so both endpoints are joined back to
        ledger and constrained to the owning branch at every recursive step.
        UNION (not UNION ALL) makes cycles terminate and deduplicates diamonds.
        """
        allowed = {"tombstoned", "invalidated"}
        if not parent_states or any(state not in allowed for state in parent_states):
            raise StorageError("unsupported dependency parent state")
        states = tuple(dict.fromkeys(parent_states))
        swipe_filter = " AND parent.source_swipe_uid=?" if source_swipe_uid is not None else ""
        revision_filter = " AND (parent.source_revision IS NULL OR parent.source_revision < ?)" if before_revision is not None else ""
        params = [branch_uid, branch_uid, source_message_uid, *states]
        if source_swipe_uid is not None:
            params.append(source_swipe_uid)
        if before_revision is not None:
            params.append(before_revision)
        params.extend([branch_uid, branch_uid])
        sql = (
            "WITH RECURSIVE descendants(record_uid) AS ("
            " SELECT d.child_record_uid FROM record_deps d "
            " JOIN ledger parent ON parent.record_uid=d.parent_record_uid "
            " JOIN ledger child ON child.record_uid=d.child_record_uid "
            " WHERE parent.branch_uid=? AND child.branch_uid=? "
            " AND parent.source_message_uid=? AND parent.lifecycle_state IN (" + ",".join("?" for _ in states) + ")" + swipe_filter + revision_filter +
            " UNION "
            " SELECT d.child_record_uid FROM record_deps d "
            " JOIN descendants prior ON prior.record_uid=d.parent_record_uid "
            " JOIN ledger child ON child.record_uid=d.child_record_uid "
            " WHERE child.branch_uid=?"
            ") UPDATE ledger SET lifecycle_state='invalidated' "
            "WHERE branch_uid=? AND lifecycle_state IN ('active','inactive') "
            "AND record_uid IN (SELECT record_uid FROM descendants)"
        )
        self.db.exec(sql, tuple(params))
        # sqlite3.Cursor.rowcount is -1 for a WITH ... UPDATE statement;
        # changes() returns the actual direct UPDATE count on this connection.
        return self.db.query("SELECT changes() AS n")[0]["n"]

    def on_swipe(self, message_uid, active_swipe_uid):
        """Switch only projections owned by the message's branch."""
        active_swipe_uid = active_swipe_uid if active_swipe_uid is not None else "__default__"
        msg = self.db.query("SELECT branch_uid FROM messages WHERE message_uid=?",(message_uid,))
        if not msg:
            return
        branch_uid = msg[0]["branch_uid"]
        self.db.begin()
        try:
            current = self.db.query(
                "SELECT current_revision FROM messages WHERE message_uid=? AND branch_uid=?",
                (message_uid, branch_uid))
            if not current:
                self.db.commit()
                return
            deleted = self.db.query(
                "SELECT 1 FROM message_revisions WHERE message_uid=? AND branch_uid=? "
                "AND revision=? AND lifecycle_state='tombstoned' LIMIT 1",
                (message_uid, branch_uid, current[0]["current_revision"]))
            if deleted:
                raise VersionConflict("cannot switch swipe on a deleted message")
            affected = self.db.exec(
                "UPDATE messages SET current_swipe_uid=?,content_hash=COALESCE((SELECT content_hash FROM message_revisions "
                "WHERE message_uid=? AND branch_uid=? AND swipe_uid=? AND revision=messages.current_revision),content_hash) "
                "WHERE message_uid=? AND branch_uid=? AND current_swipe_uid IS NOT ?",
                (active_swipe_uid,message_uid,branch_uid,active_swipe_uid,message_uid,branch_uid,active_swipe_uid)).rowcount
            for table, source_col in (("events","source_message_uid"),("ledger","source_message_uid"),
                                      ("init_cards","source_message_uid"),("summaries","source_message_uid")):
                cur = self.db.exec(
                    "UPDATE %s SET lifecycle_state=CASE WHEN source_swipe_uid=? THEN 'active' ELSE 'inactive' END "
                    "WHERE %s=? AND branch_uid=? AND lifecycle_state IN ('active','inactive') "
                    "AND lifecycle_state != CASE WHEN source_swipe_uid=? THEN 'active' ELSE 'inactive' END" % (table,source_col),
                    (active_swipe_uid,message_uid,branch_uid,active_swipe_uid))
                affected += cur.rowcount
            cur = self.db.exec(
                "UPDATE scene_state SET lifecycle_state=CASE WHEN source_swipe_uid=? THEN 'active' ELSE 'inactive' END "
                "WHERE message_uid=? AND branch_uid=? AND lifecycle_state IN ('active','inactive') "
                "AND lifecycle_state != CASE WHEN source_swipe_uid=? THEN 'active' ELSE 'inactive' END",
                (active_swipe_uid,message_uid,branch_uid,active_swipe_uid))
            affected += cur.rowcount
            cur = self.db.exec(
                "UPDATE message_revisions SET lifecycle_state=CASE WHEN swipe_uid=? THEN 'active' ELSE 'inactive' END "
                "WHERE message_uid=? AND branch_uid=? AND lifecycle_state IN ('active','inactive') "
                "AND lifecycle_state != CASE WHEN swipe_uid=? THEN 'active' ELSE 'inactive' END",
                (active_swipe_uid,message_uid,branch_uid,active_swipe_uid))
            affected += cur.rowcount
            if affected:
                self.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid=?",(branch_uid,))
                self._cancel_memory_tasks_for_source_in_transaction(branch_uid, message_uid)
            self.db.commit()
        except Exception:
            try: self.db.rollback()
            except sqlite3.Error: pass
            raise

    def on_swipe_delete(self, message_uid, deleted_swipe_uid, active_swipe_uid):
        """Tombstone one deleted swipe and activate only the surviving selected swipe."""
        if not deleted_swipe_uid or not active_swipe_uid:
            raise StorageError("deleted and active swipe UIDs are required")
        msg = self.db.query("SELECT branch_uid,current_revision FROM messages WHERE message_uid=?",
                            (message_uid,))
        if not msg:
            return
        branch_uid = msg[0]["branch_uid"]
        self.db.begin()
        try:
            current = self.db.query(
                "SELECT current_revision FROM messages WHERE message_uid=? AND branch_uid=?",
                (message_uid, branch_uid))
            if not current:
                self.db.commit()
                return
            current_revision = current[0]["current_revision"]
            deleted = self.db.query(
                "SELECT 1 FROM message_revisions WHERE message_uid=? AND branch_uid=? "
                "AND revision=? AND lifecycle_state='tombstoned' LIMIT 1",
                (message_uid, branch_uid, current_revision))
            if deleted:
                raise VersionConflict("cannot delete a swipe from an already deleted message")
            if deleted_swipe_uid == active_swipe_uid:
                raise StorageError("active swipe must differ from deleted swipe")
            affected = self.db.exec(
                "UPDATE messages SET current_swipe_uid=?,content_hash=COALESCE((SELECT content_hash FROM message_revisions "
                "WHERE message_uid=? AND branch_uid=? AND swipe_uid=? AND revision=?) ,content_hash) "
                "WHERE message_uid=? AND branch_uid=? AND current_swipe_uid IS NOT ?",
                (active_swipe_uid,message_uid,branch_uid,active_swipe_uid,current_revision,
                 message_uid,branch_uid,active_swipe_uid)).rowcount
            for table, source_col in (("events","source_message_uid"),("ledger","source_message_uid"),
                                      ("init_cards","source_message_uid"),("summaries","source_message_uid")):
                affected += self.db.exec(
                    "UPDATE %s SET lifecycle_state='tombstoned' WHERE %s=? AND branch_uid=? "
                    "AND source_swipe_uid=? AND lifecycle_state IN ('active','inactive')" % (table,source_col),
                    (message_uid,branch_uid,deleted_swipe_uid)).rowcount
                affected += self.db.exec(
                    "UPDATE %s SET lifecycle_state=CASE WHEN source_swipe_uid=? THEN 'active' ELSE 'inactive' END "
                    "WHERE %s=? AND branch_uid=? AND source_swipe_uid<>? "
                    "AND lifecycle_state IN ('active','inactive') "
                    "AND lifecycle_state<>CASE WHEN source_swipe_uid=? THEN 'active' ELSE 'inactive' END" %
                    (table,source_col),
                    (active_swipe_uid,message_uid,branch_uid,deleted_swipe_uid,active_swipe_uid)).rowcount
            affected += self.db.exec(
                "UPDATE scene_state SET lifecycle_state='tombstoned' WHERE message_uid=? AND branch_uid=? "
                "AND source_swipe_uid=? AND lifecycle_state IN ('active','inactive')",
                (message_uid,branch_uid,deleted_swipe_uid)).rowcount
            affected += self.db.exec(
                "UPDATE scene_state SET lifecycle_state=CASE WHEN source_swipe_uid=? THEN 'active' ELSE 'inactive' END "
                "WHERE message_uid=? AND branch_uid=? AND source_swipe_uid<>? "
                "AND lifecycle_state IN ('active','inactive') "
                "AND lifecycle_state<>CASE WHEN source_swipe_uid=? THEN 'active' ELSE 'inactive' END",
                (active_swipe_uid,message_uid,branch_uid,deleted_swipe_uid,active_swipe_uid)).rowcount
            affected += self.db.exec(
                "UPDATE message_revisions SET lifecycle_state='tombstoned' WHERE message_uid=? AND branch_uid=? "
                "AND swipe_uid=? AND lifecycle_state IN ('active','inactive')",
                (message_uid,branch_uid,deleted_swipe_uid)).rowcount
            affected += self.db.exec(
                "UPDATE message_revisions SET lifecycle_state=CASE WHEN swipe_uid=? THEN 'active' ELSE 'inactive' END "
                "WHERE message_uid=? AND branch_uid=? AND swipe_uid<>? "
                "AND lifecycle_state IN ('active','inactive') "
                "AND lifecycle_state<>CASE WHEN swipe_uid=? THEN 'active' ELSE 'inactive' END",
                (active_swipe_uid,message_uid,branch_uid,deleted_swipe_uid,active_swipe_uid)).rowcount
            affected += self._invalidate_dependents(branch_uid, message_uid, deleted_swipe_uid)
            if affected:
                self.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid=?",
                             (branch_uid,))
                self._cancel_memory_tasks_for_source_in_transaction(branch_uid, message_uid)
            self.db.commit()
        except Exception:
            try: self.db.rollback()
            except sqlite3.Error: pass
            raise

    def on_delete(self, message_uid):
        """Tombstone only projections owned by the deleted message's branch."""
        msg = self.db.query("SELECT branch_uid FROM messages WHERE message_uid=?",(message_uid,))
        if not msg:
            return
        branch_uid = msg[0]["branch_uid"]
        self.db.begin()
        try:
            affected = self.db.exec("UPDATE messages SET current_swipe_uid=NULL,content_hash=NULL "
                                    "WHERE message_uid=? AND branch_uid=? AND current_swipe_uid IS NOT NULL",
                                    (message_uid,branch_uid)).rowcount
            for table, source_col in (("events","source_message_uid"),("ledger","source_message_uid"),
                                      ("init_cards","source_message_uid"),("summaries","source_message_uid")):
                cur = self.db.exec(
                    "UPDATE %s SET lifecycle_state='tombstoned' WHERE %s=? AND branch_uid=? "
                    "AND lifecycle_state IN ('active','inactive')" % (table,source_col),(message_uid,branch_uid))
                affected += cur.rowcount
            cur = self.db.exec("UPDATE scene_state SET lifecycle_state='tombstoned' WHERE message_uid=? AND branch_uid=? "
                               "AND lifecycle_state IN ('active','inactive')",(message_uid,branch_uid))
            affected += cur.rowcount
            cur = self.db.exec("UPDATE message_revisions SET lifecycle_state='tombstoned' WHERE message_uid=? AND branch_uid=? "
                               "AND lifecycle_state IN ('active','inactive')",(message_uid,branch_uid))
            affected += cur.rowcount
            affected += self._invalidate_dependents(branch_uid, message_uid)
            if affected:
                self.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid=?",(branch_uid,))
                self._cancel_memory_tasks_for_source_in_transaction(branch_uid, message_uid)
            self.db.commit()
        except Exception:
            try: self.db.rollback()
            except sqlite3.Error: pass
            raise

    def on_edit(self, message_uid, new_revision, swipe_uid=None):
        """Invalidate old projections in the owning branch and optional swipe.

        Omitted swipe_uid retains legacy message-wide behavior. A supplied UID
        scopes direct projections and dependency roots; transitive descendants
        remain invalidated regardless of their own source swipe.
        """
        if swipe_uid is not None and (not isinstance(swipe_uid, str) or not swipe_uid):
            raise StorageError("swipe_uid must be a non-empty string or None")
        if not isinstance(new_revision,int) or new_revision < 1:
            raise StorageError("new_revision must be a positive integer")
        msg = self.db.query("SELECT branch_uid,current_revision FROM messages WHERE message_uid=?",(message_uid,))
        if not msg:
            return
        branch_uid = msg[0]["branch_uid"]
        self.db.begin()
        try:
            # The preflight read above only discovers the owning branch. Revision
            # monotonicity must be checked again after BEGIN IMMEDIATE because a
            # competing edit may commit between that read and this write lock.
            current = self.db.query(
                "SELECT current_revision FROM messages WHERE message_uid=? AND branch_uid=?",
                (message_uid, branch_uid))
            if not current:
                self.db.commit()
                return
            current_revision = current[0]["current_revision"]
            deleted = self.db.query(
                "SELECT 1 FROM message_revisions WHERE message_uid=? AND branch_uid=? "
                "AND revision=? AND lifecycle_state='tombstoned' LIMIT 1",
                (message_uid, branch_uid, current_revision))
            if deleted:
                # Host lifecycle callbacks can arrive out of order: an edit
                # notification may follow deletion. Treat it as a stale no-op;
                # never advance the revision or make the tombstoned source writable.
                self.db.commit()
                return
            if new_revision < current_revision:
                raise VersionConflict("cannot move message revision backwards")
            if new_revision == current_revision:
                self.db.commit()
                return
            swipe_clause = " AND source_swipe_uid=?" if swipe_uid is not None else ""
            projection_args = (message_uid, branch_uid, new_revision) + ((swipe_uid,) if swipe_uid is not None else ())
            self.db.exec("UPDATE ledger SET lifecycle_state='invalidated' WHERE source_message_uid=? AND branch_uid=? "
                         "AND (source_revision IS NULL OR source_revision < ?) "
                         "AND lifecycle_state IN ('active','inactive')" + swipe_clause, projection_args)
            self._invalidate_dependents(branch_uid, message_uid, swipe_uid, parent_states=("invalidated",), before_revision=new_revision)
            for table in ("events","init_cards","summaries"):
                self.db.exec("UPDATE %s SET lifecycle_state='invalidated' WHERE source_message_uid=? AND branch_uid=? "
                             "AND (source_revision IS NULL OR source_revision < ?) "
                             "AND lifecycle_state IN ('active','inactive')" % table + swipe_clause, projection_args)
            self.db.exec("UPDATE scene_state SET lifecycle_state='invalidated' WHERE message_uid=? AND branch_uid=? "
                         "AND (source_revision IS NULL OR source_revision < ?) "
                         "AND lifecycle_state IN ('active','inactive')" + swipe_clause, projection_args)
            revision_clause = " AND swipe_uid=?" if swipe_uid is not None else ""
            self.db.exec("UPDATE message_revisions SET lifecycle_state='invalidated' WHERE message_uid=? AND branch_uid=? "
                         "AND revision < ? AND lifecycle_state IN ('active','inactive')" + revision_clause, projection_args)
            if swipe_uid is None:
                self.db.exec("UPDATE messages SET current_revision=?,current_swipe_uid=NULL,content_hash=NULL "
                             "WHERE message_uid=? AND branch_uid=?",(new_revision,message_uid,branch_uid))
            else:
                # Keep the selected swipe; only clear its cached content when
                # it is the edited swipe. Revision numbering remains message-wide.
                self.db.exec("UPDATE messages SET current_revision=?,content_hash=CASE "
                             "WHEN current_swipe_uid=? THEN NULL ELSE content_hash END "
                             "WHERE message_uid=? AND branch_uid=?",
                             (new_revision,swipe_uid,message_uid,branch_uid))
            self.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid=?",(branch_uid,))
            self._cancel_memory_tasks_for_source_in_transaction(branch_uid, message_uid)
            self.db.commit()
        except Exception:
            try: self.db.rollback()
            except sqlite3.Error: pass
            raise

    # ---------- INIT / SUMMARY persistence ----------
    def save_inits(self, branch_uid, inits, source=None):
        source = source or {}
        for card in inits:
            entity_id = card["fields"].get("id") or card["fields"].get("identity") or "anon"
            h = sha256(card["fields"])
            self.db.exec(
                "INSERT INTO init_cards (card_uid, branch_uid, card_type, entity_id, content_hash, payload, "
                "source_message_uid, source_swipe_uid, source_revision, source_state_version) "
                "VALUES (?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(branch_uid, card_type, entity_id) DO UPDATE SET "
                "content_hash=excluded.content_hash, payload=excluded.payload, lifecycle_state='active', "
                "source_message_uid=excluded.source_message_uid, source_swipe_uid=excluded.source_swipe_uid, "
                "source_revision=excluded.source_revision, source_state_version=excluded.source_state_version",
                ("card-" + uuid.uuid4().hex[:12], branch_uid, card["card_type"], entity_id, h,
                 json.dumps(card["fields"], ensure_ascii=False), source.get("message_uid"),
                 source.get("swipe_uid"), source.get("revision"), source.get("state_version")))

    def save_summaries(self, branch_uid, summaries, source=None):
        source = source or {}
        for s in summaries:
            span_start = s.get("span_start")
            span_end = s.get("span_end")
            content = json.dumps(s, ensure_ascii=False)
            h = sha256(s)
            self.db.exec(
                "INSERT INTO summaries (summary_uid, branch_uid, kind, span_start, span_end, last_event_id, content, "
                "source_message_uid, source_swipe_uid, source_revision, source_state_version, content_hash) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(branch_uid, kind, span_start, span_end) DO UPDATE SET "
                "last_event_id=excluded.last_event_id, content=excluded.content, lifecycle_state='active', "
                "source_message_uid=excluded.source_message_uid, source_swipe_uid=excluded.source_swipe_uid, "
                "source_revision=excluded.source_revision, source_state_version=excluded.source_state_version, "
                "content_hash=excluded.content_hash",
                 ("sum-" + uuid.uuid4().hex[:12], branch_uid, s["kind"], span_start, span_end,
                  s["last_event_id"], content, source.get("message_uid"), source.get("swipe_uid"),
                  source.get("revision"), source.get("state_version"), h))

    def save_scenes(self, branch_uid, scenes, source=None):
        source = source or {}
        for sc in scenes:
            content = json.dumps(sc, ensure_ascii=False)
            h = sha256(sc)
            self.db.exec(
                "INSERT INTO scene_state (scene_uid, branch_uid, message_uid, region, location, "
                "when_day, weather, present, goal, unfinished, intents, hooks, payload, "
                "updated_at, lifecycle_state, source_swipe_uid, source_revision, source_state_version, content_hash) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'active',?,?,?,?) "
                "ON CONFLICT(branch_uid) DO UPDATE SET "
                "message_uid=excluded.message_uid, region=excluded.region, location=excluded.location, "
                "when_day=excluded.when_day, weather=excluded.weather, present=excluded.present, goal=excluded.goal, "
                "unfinished=excluded.unfinished, intents=excluded.intents, hooks=excluded.hooks, "
                "payload=excluded.payload, updated_at=excluded.updated_at, lifecycle_state='active', "
                "source_swipe_uid=excluded.source_swipe_uid, source_revision=excluded.source_revision, "
                "source_state_version=excluded.source_state_version, content_hash=excluded.content_hash",
                ("scn-" + uuid.uuid4().hex[:12], branch_uid, source.get("message_uid"), sc["region"], sc["location"],
                 sc["when"], sc.get("weather",""), sc.get("present",""), sc["goal"],
                 sc.get("unfinished",""), sc.get("intents",""), sc.get("hooks",""),
                 content, now_ts(), source.get("swipe_uid"), source.get("revision"),
                 source.get("state_version"), h))

