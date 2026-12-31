"""Cherry-pick operations (extracted from branches.py)."""
from .common import *


class BranchCherryPickMixin:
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
                if self._has_scene_placements():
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
                if self._has_scene_placements():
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

