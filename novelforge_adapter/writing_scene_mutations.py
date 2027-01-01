"""Scene split/merge/move mutation methods (extracted from writing.py)."""
from .common import *


class WritingSceneMutationsMixin:
    # ---------- Phase 7 slice 5: Split / Merge Scene ----------
    # Split: the head stays on the original scene, the tail becomes a NEW
    # scene right after it. Both halves are persisted as brand-new accepted
    # Candidates (parent = the previously accepted draft via _cp style raw
    # inserts), so accepted text, Candidate history and the audit trail stay
    # append-only — nothing is edited in place. Renumbering happens while
    # scene_number/order_index are still nullable-checked (CHECK >= 1 /
    # >= 0), so the shift first pushes rows to negative offsets, inserts the
    # new scene, then settles every row into its final dense position.
    # Merge: concatenates the accepted texts of this scene and the previous
    # (branch-visible) sibling into ONE new accepted Candidate here and hides
    # the previous scene for THIS branch only
    # (writing_object_state.lifecycle_state='tombstoned'). The physical
    # scene row and all its drafts/audit survive, so other branches of the
    # story keep seeing it and the merge stays reversible in principle.

    def split_scene_at(self, branch_uid, scene_uid, split_offset, expected_version,
                       reason="", actor="user", title=None):
        """Split the accepted scene text at a character offset (Phase 7 slice 5).

        The head ``content[:offset]`` stays on this scene and the tail becomes
        a new scene immediately after it; both halves are committed in ONE
        transaction as new accepted Candidates (parent = the previously
        accepted draft). Offsets are accepted-text character offsets — the UI
        resolves the caret against the buffer and refuses to submit a dirty
        editor, so the split always operates on the accepted text itself.
        """
        if isinstance(split_offset, bool) or not isinstance(split_offset, int):
            raise StorageError("split_offset must be an integer")
        if not isinstance(reason, str) or not reason.strip():
            raise StorageError("scene split requires an audit reason")
        if title is not None:
            if not isinstance(title, str) or not title.strip():
                raise StorageError("title must be non-empty text when supplied")
            title = title.strip()
        if not self._writing_object_belongs(branch_uid, "scene", scene_uid):
            raise StorageError("scene does not belong to branch story")
        rows = self.db.query("SELECT * FROM writing_scenes WHERE scene_uid=?", (scene_uid,))
        if not rows:
            raise StorageError("scene not found")
        scene = dict(rows[0])
        accepted = self._sm_accepted(branch_uid, scene_uid)
        if accepted is None:
            raise StorageError("scene split requires an accepted draft")
        content = accepted["content"]
        if split_offset < 1 or split_offset >= len(content):
            raise StorageError("split position must leave text on both sides of the split")
        head = content[:split_offset].rstrip()
        tail = content[split_offset:].lstrip()
        if not head.strip() or not tail.strip():
            raise StorageError("split position must leave non-empty text on both sides")
        placement = self._branch_scene_placement(branch_uid,scene_uid) if self._branch_placements_enabled() else None
        chapter_uid = placement["chapter_uid"] if placement else scene["chapter_uid"]
        visible = self._sm_branch_scenes(branch_uid, chapter_uid)
        if not any(s["scene_uid"] == scene_uid for s in visible):
            raise StorageError("scene is hidden in this branch (merged away)")
        now = now_ts()
        new_scene_uid = "wscene-" + uuid.uuid4().hex
        new_title = title or (scene["title"].rstrip() + " (part 2)")
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            if self._branch_placements_enabled():
                # Legacy indices are now stable identity metadata only.
                slots = self.db.query(
                    "SELECT COALESCE(MAX(order_index),-1)+1 AS order_index,"
                    "COALESCE(MAX(scene_number),0)+1 AS scene_number "
                    "FROM writing_scenes WHERE chapter_uid=?", (scene["chapter_uid"],))[0]
                physical_order = slots["order_index"]
                physical_number = slots["scene_number"]
            else:
                physical_order = int(scene["order_index"]) + 1
                physical_number = int(scene["scene_number"]) + 1
                for sibling in visible:
                    if sibling["scene_uid"] == scene_uid or int(sibling["order_index"]) <= int(scene["order_index"]):
                        continue
                    self.db.exec(
                        "UPDATE writing_scenes SET order_index=?+1000000,scene_number=?+1000000,updated_at=? "
                        "WHERE scene_uid=?",
                        (int(sibling["order_index"]),int(sibling["scene_number"]),now,sibling["scene_uid"]))
            self.db.exec(
                "INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (new_scene_uid,scene["chapter_uid"],physical_number,physical_order,new_title,scene["status"],
                 scene.get("pov_uid"),scene.get("location_uid"),scene.get("story_time_anchor"),"{}",now,now))
            if not self._branch_placements_enabled():
                for sibling in visible:
                    if sibling["scene_uid"] == scene_uid or int(sibling["order_index"]) <= int(scene["order_index"]):
                        continue
                    self.db.exec(
                        "UPDATE writing_scenes SET order_index=?,scene_number=?,updated_at=? WHERE scene_uid=?",
                        (int(sibling["order_index"])+1,int(sibling["scene_number"])+1,now,sibling["scene_uid"]))
            head_draft_uid = self._sm_insert_accepted(
                branch_uid, scene_uid, head, accepted["draft_uid"], reason.strip(), now)
            self._sm_point_state(branch_uid, scene_uid, head_draft_uid, head, now)
            self.db.exec(
                "UPDATE writing_scene_drafts SET status='archived' WHERE draft_uid=?",
                (accepted["draft_uid"],))
            tail_draft_uid = self._sm_insert_accepted(
                branch_uid, new_scene_uid, tail, None, reason.strip(), now)
            self._sm_point_state(branch_uid, new_scene_uid, tail_draft_uid, tail, now)
            if self._branch_placements_enabled():
                from .placement_backfill import insert_scene_placements_all_branches
                insert_scene_placements_all_branches(
                    self.db,new_scene_uid,scene["chapter_uid"],updated_at=now,after_scene_uid=scene_uid)
            self._writing_audit(branch_uid, "scene", scene_uid, head_draft_uid,
                                "scene_split", before_hash=accepted["content_hash"],
                                after_hash=hashlib.sha256(head.encode("utf-8")).hexdigest(),
                                reason=reason.strip(), actor=("branch-local:"+str(actor)) if self._branch_placements_enabled() else actor)
            self._writing_audit(branch_uid, "scene", new_scene_uid, tail_draft_uid,
                                "scene_split", before_hash=None,
                                after_hash=hashlib.sha256(tail.encode("utf-8")).hexdigest(),
                                reason=reason.strip(), actor=("branch-local:"+str(actor)) if self._branch_placements_enabled() else actor)
            if self.get_state_version(branch_uid) != expected_version + 2:
                raise VersionConflict("branch state changed during scene split")
            # Split changes both accepted scene sources and scene membership.
            # Cancel leased as well as queued chapter aggregates in this transaction.
            self._cancel_chapter_summary_tasks_for_scene_change_in_transaction(
                branch_uid, chapter_uid, now)
            for kind in ("one_line", "detailed"):
                self._schedule_chapter_rollup_in_transaction(branch_uid, chapter_uid, self.get_state_version(branch_uid), kind)
            new_scene = self._get_writing_row("scene", new_scene_uid)
            if self._branch_placements_enabled():
                new_placement = self._branch_scene_placement(branch_uid,new_scene_uid)
                new_scene["chapter_uid"] = new_placement["chapter_uid"]
                new_scene["sort_key"] = new_placement["sort_key"]
            self.db.commit()
            return {"scene": new_scene, "source_scene_uid": scene_uid,
                    "new_scene_uid": new_scene_uid, "chapter_uid": chapter_uid,
                    "head_draft_uid": head_draft_uid, "tail_draft_uid": tail_draft_uid,
                    "state_version": expected_version + 2}
        except Exception:
            self.db.rollback()
            raise

    def merge_scene_with_previous(self, branch_uid, scene_uid, expected_version,
                                  reason="", actor="user"):
        """Merge this scene's accepted text after the previous visible sibling.

        The concatenated text (previous + blank line + this scene, in reading
        order) becomes ONE new accepted Candidate on this scene; the previous
        scene is hidden for THIS branch only (tombstoned state row) — its
        physical row, drafts and audit survive and other branches keep
        seeing it. Audit ``scene_merge`` is written for both scenes.
        """
        if not isinstance(reason, str) or not reason.strip():
            raise StorageError("scene merge requires an audit reason")
        if not self._writing_object_belongs(branch_uid, "scene", scene_uid):
            raise StorageError("scene does not belong to branch story")
        rows = self.db.query("SELECT * FROM writing_scenes WHERE scene_uid=?", (scene_uid,))
        if not rows:
            raise StorageError("scene not found")
        scene = dict(rows[0])
        placement = self._branch_scene_placement(branch_uid,scene_uid) if self._branch_placements_enabled() else None
        chapter_uid = placement["chapter_uid"] if placement else scene["chapter_uid"]
        visible = self._sm_branch_scenes(branch_uid, chapter_uid)
        index = next((i for i, s in enumerate(visible) if s["scene_uid"] == scene_uid), None)
        if index is None:
            raise StorageError("scene is hidden in this branch (merged away)")
        if index == 0:
            raise StorageError("scene has no previous scene to merge with")
        previous = visible[index - 1]
        current_accepted = self._sm_accepted(branch_uid, scene_uid)
        previous_accepted = self._sm_accepted(branch_uid, previous["scene_uid"])
        if current_accepted is None or previous_accepted is None:
            raise StorageError("scene merge requires accepted drafts for both scenes")
        merged = (previous_accepted["content"].rstrip() + "\n\n"
                  + current_accepted["content"].lstrip())
        if not merged.strip():
            raise StorageError("merged text must not be empty")
        now = now_ts()
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            new_draft_uid = self._sm_insert_accepted(
                branch_uid, scene_uid, merged, current_accepted["draft_uid"],
                reason.strip(), now)
            self._sm_point_state(branch_uid, scene_uid, new_draft_uid, merged, now)
            self.db.exec(
                "UPDATE writing_scene_drafts SET status='archived' WHERE draft_uid=?",
                (current_accepted["draft_uid"],))
            self.db.exec(
                "INSERT INTO writing_object_state (branch_uid,object_type,object_uid,status,"
                "outline_text,accepted_draft_uid,metadata,content_hash,lifecycle_state,updated_at) "
                "VALUES (?,?,?,'archived','',NULL,'{}','','tombstoned',?) "
                "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET "
                "status='archived',accepted_draft_uid=NULL,lifecycle_state='tombstoned',"
                "updated_at=excluded.updated_at",
                (branch_uid, "scene", previous["scene_uid"], now))
            if self._branch_placements_enabled():
                from .placement_backfill import set_branch_placement_visibility
                set_branch_placement_visibility(
                    self.db,branch_uid,previous["scene_uid"],"tombstoned",now)
            # Archive the hidden scene's accepted draft in THIS branch so its
            # text stops matching search here (drafts are branch-scoped; the
            # pointer was cleared above, which the archive trigger requires).
            self.db.exec(
                "UPDATE writing_scene_drafts SET status='archived' WHERE draft_uid=?",
                (previous_accepted["draft_uid"],))
            self._writing_audit(branch_uid, "scene", scene_uid, new_draft_uid,
                                "scene_merge", before_hash=current_accepted["content_hash"],
                                after_hash=hashlib.sha256(merged.encode("utf-8")).hexdigest(),
                                reason=reason.strip(), actor=("branch-local:"+str(actor)) if self._branch_placements_enabled() else actor)
            self._writing_audit(branch_uid, "scene", previous["scene_uid"], None,
                                "scene_merge", before_hash=previous_accepted["content_hash"],
                                after_hash=None, reason=reason.strip(), actor=("branch-local:"+str(actor)) if self._branch_placements_enabled() else actor)
            if self.get_state_version(branch_uid) != expected_version + 2:
                raise VersionConflict("branch state changed during scene merge")
            # Merge changes scene membership and the surviving accepted Draft.
            self._cancel_chapter_summary_tasks_for_scene_change_in_transaction(
                branch_uid, chapter_uid, now)
            for kind in ("one_line", "detailed"):
                self._schedule_chapter_rollup_in_transaction(branch_uid, chapter_uid, self.get_state_version(branch_uid), kind)
            self.db.commit()
            return {"scene_uid": scene_uid, "previous_scene_uid": previous["scene_uid"],
                    "merged_draft_uid": new_draft_uid, "chapter_uid": chapter_uid,
                    "state_version": expected_version + 2}
        except Exception:
            self.db.rollback()
            raise

    def _move_branch_local_scene(self, branch_uid, scene_uid, target_chapter_uid,
                                 new_index, expected_version, reason, actor):
        """Move/reorder a scene in this branch without mutating shared scene rows."""
        from .placement_backfill import (read_branch_placements,reorder_branch_placements,
            move_branch_placement,rebalance_branch_placements)
        if isinstance(new_index,bool) or not isinstance(new_index,int) or new_index<0:
            raise StorageError("new_index must be a non-negative integer")
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            placement = self._branch_scene_placement(branch_uid,scene_uid)
            source_chapter_uid = placement["chapter_uid"]
            states = ("active","inactive","archived","tombstoned")
            source_rows = [dict(r) for r in read_branch_placements(
                self.db,branch_uid,source_chapter_uid,visibility=states)]
            target_rows = source_rows if target_chapter_uid==source_chapter_uid else [
                dict(r) for r in read_branch_placements(
                    self.db,branch_uid,target_chapter_uid,visibility=states)]
            source_ids = [r["scene_uid"] for r in source_rows]
            target_ids = [r["scene_uid"] for r in target_rows]
            if scene_uid not in source_ids or placement["visibility_state"]=="tombstoned":
                raise StorageError("scene is hidden in this branch")
            source_visible = [r for r in source_rows if r["visibility_state"]!="tombstoned"]
            old_index = next(i for i,r in enumerate(source_visible) if r["scene_uid"]==scene_uid)
            target_visible = [r for r in target_rows
                              if r["visibility_state"]!="tombstoned" and
                              (target_chapter_uid!=source_chapter_uid or r["scene_uid"]!=scene_uid)]
            target_index = max(0,min(new_index,len(target_visible)))
            now = now_ts()
            if target_chapter_uid==source_chapter_uid:
                remaining = [r for r in source_rows if r["scene_uid"]!=scene_uid]
                remaining_visible = [r for r in remaining if r["visibility_state"]!="tombstoned"]
                if target_index<len(remaining_visible):
                    before_uid = remaining_visible[target_index]["scene_uid"]
                    insert_at = next(i for i,r in enumerate(remaining) if r["scene_uid"]==before_uid)
                else:
                    insert_at = len(remaining)
                desired = ([r["scene_uid"] for r in remaining[:insert_at]] + [scene_uid] +
                           [r["scene_uid"] for r in remaining[insert_at:]])
                if desired==source_ids:
                    self.db.commit()
                    return {"object_type":"scene","object_uid":scene_uid,
                        "old_parent_uid":source_chapter_uid,"new_parent_uid":target_chapter_uid,
                        "old_index":old_index,"new_index":old_index,"moved":False,
                        "state_version":expected_version}
                reorder_branch_placements(self.db,branch_uid,source_chapter_uid,desired,
                    expected_order=source_ids,updated_at=now)
            else:
                if target_index<len(target_visible):
                    before_uid = target_visible[target_index]["scene_uid"]
                    insert_at = next(i for i,r in enumerate(target_rows) if r["scene_uid"]==before_uid)
                else:
                    insert_at = len(target_rows)
                move_branch_placement(self.db,branch_uid,scene_uid,source_chapter_uid,
                    target_chapter_uid,expected_source=source_ids,expected_target=target_ids,
                    target_index=insert_at,updated_at=now)
            rebalance_branch_placements(self.db,branch_uid,source_chapter_uid,updated_at=now)
            if target_chapter_uid!=source_chapter_uid:
                rebalance_branch_placements(self.db,branch_uid,target_chapter_uid,updated_at=now)
            self._writing_audit(branch_uid,"scene",scene_uid,None,"scene_moved",
                before_hash=json.dumps({"parent_uid":source_chapter_uid,"index":old_index},sort_keys=True),
                after_hash=json.dumps({"parent_uid":target_chapter_uid,"index":target_index},sort_keys=True),
                reason=reason.strip(),actor=("branch-local:"+str(actor)) if self._branch_placements_enabled() else actor)
            if self.db.exec(
                "UPDATE branches SET state_version=state_version+1 WHERE branch_uid=? AND state_version=?",
                (branch_uid,expected_version)).rowcount != 1:
                raise VersionConflict("branch state changed during move")
            for chapter in dict.fromkeys((source_chapter_uid,target_chapter_uid)):
                self._cancel_chapter_summary_tasks_for_scene_change_in_transaction(
                    branch_uid,chapter,now)
            version = expected_version+1
            for chapter in dict.fromkeys((source_chapter_uid,target_chapter_uid)):
                for kind in ("one_line","detailed"):
                    self._schedule_chapter_rollup_in_transaction(branch_uid,chapter,version,kind)
            final = self._branch_scene_placement(branch_uid,scene_uid)
            if final["chapter_uid"]!=target_chapter_uid:
                raise StorageError("branch-local move verification failed")
            self.db.commit()
            return {"object_type":"scene","object_uid":scene_uid,
                "old_parent_uid":source_chapter_uid,"new_parent_uid":target_chapter_uid,
                "old_index":old_index,"new_index":target_index,"moved":True,
                "state_version":version}
        except Exception:
            self.db.rollback()
            raise

    def move_writing_object(self, branch_uid, object_type, object_uid,
                            new_parent_type, new_parent_uid, new_index,
                            expected_version, reason="", actor="user"):
        """Relocate a chapter/scene inside the shared hierarchy (Phase 8 slice 8.1).

        One transaction, optimistic locking (``expected_version``) and an audit
        ``reason`` — the same discipline as split/merge. The hierarchy tables
        are story-shared (never branch-local), so the move is validated against
        the branch's story on the server: a chapter moves only between books of
        that story (``Book -> Chapter``) and a scene only into a chapter of
        that story (``Chapter -> Scene``). ``new_index`` is the position in the
        destination sibling list as the author sees it (0-based, clamped to the
        sibling count); the server renumbers EVERY physical row of the
        affected parent(s) — tombstoned (merged-away) scenes included, since
        the UNIQUE(parent, order_index/number) indexes cover all rows — to a
        dense physical sequence, mapping the visible index onto the physical
        slot just before the visible sibling at that index (or the physical
        end). Hidden rows keep their relative physical order and are never
        made visible or hidden by a move; other branches keep seeing the
        moved object at its new story-shared position.

        ``state_version`` is bumped EXACTLY ONCE via the conditional
        ``UPDATE branches ... WHERE state_version=?`` — writing_chapters/
        writing_scenes carry no ``trg_wos_state_*`` trigger. The audit row
        (``chapter_moved``/``scene_moved``, schema 0.1.17) carries the old and
        new parent/index in ``before_hash``/``after_hash`` so the structural
        change stays reconstructable without a second audit table.
        """
        if object_type not in ("chapter", "scene"):
            raise StorageError("object_type must be chapter or scene")
        if new_parent_type not in ("book", "chapter"):
            raise StorageError("new_parent_type must be book or chapter")
        if object_type == "chapter" and new_parent_type != "book":
            raise StorageError("chapter parent must be a book")
        if object_type == "scene" and new_parent_type != "chapter":
            raise StorageError("scene parent must be a chapter")
        if type(expected_version) is not int or expected_version < 0:
            raise StorageError("expected_version must be a nonnegative integer")
        if isinstance(new_index, bool) or not isinstance(new_index, int) or new_index < 0:
            raise StorageError("new_index must be a non-negative integer")
        if not isinstance(reason, str) or not reason.strip():
            raise StorageError("move requires an audit reason")
        if not self._writing_object_belongs(branch_uid, object_type, object_uid):
            raise StorageError("writing object does not belong to branch story")
        if object_type == "scene" and self._branch_placements_enabled():
            return self._move_branch_local_scene(
                branch_uid,object_uid,new_parent_uid,new_index,expected_version,reason,actor)
        rows = self.db.query("SELECT * FROM writing_%ss WHERE %s_uid=?" % (
            "chapter" if object_type == "chapter" else "scene",
            object_type), (object_uid,))
        if not rows:
            raise StorageError("writing object not found")
        obj = dict(rows[0])
        parent_col = "book_uid" if object_type == "chapter" else "chapter_uid"
        old_parent_uid = obj[parent_col]
        old_index = int(obj["order_index"])
        # Destination parent must belong to the same story as the branch.
        if object_type == "chapter":
            dest = self.db.query(
                "SELECT b.book_uid FROM writing_books b "
                "JOIN writing_projects p ON p.project_uid=b.project_uid "
                "JOIN branches br ON br.branch_uid=? WHERE b.book_uid=? AND p.story_uid=br.story_uid",
                (branch_uid, new_parent_uid))
        else:
            dest = self.db.query(
                "SELECT c.chapter_uid FROM writing_chapters c "
                "JOIN writing_books b ON b.book_uid=c.book_uid "
                "JOIN writing_projects p ON p.project_uid=b.project_uid "
                "JOIN branches br ON br.branch_uid=? WHERE c.chapter_uid=? AND p.story_uid=br.story_uid",
                (branch_uid, new_parent_uid))
        if not dest:
            raise StorageError("destination parent does not belong to branch story")

        def physical(parent_uid):
            # Every physical row under the parent, tombstoned ones included:
            # order_index/scene_number are story-shared slots and the UNIQUE
            # indexes cover ALL rows, so dense renumbering must include the
            # hidden rows (they keep their relative physical slot; they are
            # never made visible or hidden by a move).
            return [dict(r) for r in self.db.query(
                "SELECT * FROM writing_%ss WHERE %s=? ORDER BY order_index,%s_uid" % (
                    "chapter" if object_type == "chapter" else "scene",
                    parent_col, object_type), (parent_uid,))]

        def is_visible(row):
            if object_type != "scene":
                return True
            return not self.db.query(
                "SELECT 1 FROM writing_object_state ts WHERE ts.branch_uid=? "
                "AND ts.object_type='scene' AND ts.object_uid=? "
                "AND ts.lifecycle_state='tombstoned'",
                (branch_uid, row["scene_uid"]))

        def visible_uids(rows):
            return [r["%s_uid" % object_type] for r in rows if is_visible(r)]

        # The moved object itself must be VISIBLE in this branch: a
        # tombstoned (merged-away) scene is not part of the author's sibling
        # list, so it can neither be reordered nor moved (split/merge guard).
        old_visible = [r for r in physical(old_parent_uid) if is_visible(r)]
        if object_type == "scene" and not any(
                r["scene_uid"] == object_uid for r in old_visible):
            raise StorageError("scene is hidden in this branch (merged away)")
        # The author-visible old position is the index inside the visible
        # sibling list; the raw order_index may disagree when a tombstoned
        # scene still occupies a slot.
        old_index = next(i for i, r in enumerate(old_visible)
                         if r["%s_uid" % object_type] == object_uid)
        tables = ("writing_chapters", "chapter_uid") if object_type == "chapter" \
            else ("writing_scenes", "scene_uid")
        meta_col = object_type + "_number"
        # Collision-safe dense PHYSICAL renumbering: stage every physical
        # row of the affected parent(s) at ABSOLUTE offsets (1000000+slot —
        # relative +2000000 from different bases could collide across
        # parents), then settle to dense 0-based order_index / 1-based
        # number. The moved object joins the destination staging under its
        # NEW parent, so same-parent and cross-parent share one path.
        def stage(rows, parent_uid=None):
            for slot, row in enumerate(rows):
                if parent_uid is None:
                    self.db.exec(
                        "UPDATE %s SET order_index=?,%s=?,updated_at=? "
                        "WHERE %s=?" % (tables[0], meta_col, tables[1]),
                        (1000000 + slot, 1000000 + slot + 1, now,
                         row[tables[1]]))
                else:
                    self.db.exec(
                        "UPDATE %s SET %s=?,order_index=?,%s=?,updated_at=? "
                        "WHERE %s=?" % (tables[0], parent_col, meta_col,
                                        tables[1]),
                        (parent_uid, 1000000 + slot, 1000000 + slot + 1, now,
                         row[tables[1]]))

        def settle(uids):
            for pos, uid in enumerate(uids):
                self.db.exec(
                    "UPDATE %s SET order_index=?,%s=?,updated_at=? WHERE %s=?" % (
                        tables[0], meta_col, tables[1]),
                    (pos, pos + 1, now, uid))

        def placed_physical(rows, target):
            # Physical permutation for a visible-index insert: remove the
            # moved row, then re-insert it just before the visible sibling
            # currently at `target` (physical end when target is past the
            # last visible sibling). Hidden rows keep their relative order.
            rest = [r for r in rows if r[tables[1]] != object_uid]
            vis = [r[tables[1]] for r in rest if is_visible(r)]
            if target < len(vis):
                before_uid = vis[target]
                idx = next(i for i, r in enumerate(rest)
                           if r[tables[1]] == before_uid)
            else:
                idx = len(rest)
            rest.insert(idx, {"%s_uid" % object_type: object_uid})
            return [r[tables[1]] for r in rest]

        now = now_ts()
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            # Hierarchy is story-shared: another branch can relocate the object
            # without changing this branch's version. Never stage using stale reads.
            current_rows = self.db.query(
                "SELECT %s FROM %s WHERE %s=?" % (parent_col, tables[0], tables[1]),
                (object_uid,))
            if not current_rows or current_rows[0][parent_col] != old_parent_uid:
                raise VersionConflict("shared hierarchy changed before move; retry")
            locked_visible = [r for r in physical(old_parent_uid) if is_visible(r)]
            locked_index = next((i for i, r in enumerate(locked_visible)
                                 if r[tables[1]] == object_uid), None)
            if locked_index != old_index:
                raise VersionConflict("shared sibling order changed before move; retry")
            before = json.dumps({"parent_uid": old_parent_uid, "index": old_index},
                                sort_keys=True)
            if old_parent_uid == new_parent_uid:
                rows = physical(old_parent_uid)
                order = [r[tables[1]] for r in rows]
                placed_vis = [u for u in visible_uids(rows) if u != object_uid]
                target = max(0, min(new_index, len(placed_vis)))
                placed = placed_physical(rows, target)
                if placed == order or target == old_index:
                    # No-op: the requested visible position already holds
                    # (even when a hidden row sits between this object and
                    # the next visible sibling). Close the transaction —
                    # no bump, no audit, no renumbering.
                    self.db.commit()
                    return {"object_type": object_type, "object_uid": object_uid,
                            "old_parent_uid": old_parent_uid, "new_parent_uid": new_parent_uid,
                            "old_index": old_index, "new_index": old_index,
                            "moved": False, "state_version": expected_version}
                after = json.dumps({"parent_uid": new_parent_uid, "index": target},
                                   sort_keys=True)
                stage(rows)
                settle(placed)
            else:
                # Cross-parent move: detach from the old physical list
                # (renumber the remainder densely), then insert into the
                # destination at the visible index `new_index`. The moved
                # object is staged LAST under its NEW parent (slot =
                # destination physical count) so no staged value collides
                # with a destination row staged earlier.
                old_rows = physical(old_parent_uid)
                remaining = [r for r in old_rows
                             if r[tables[1]] != object_uid]
                dest_rows = physical(new_parent_uid)
                dest_visible = visible_uids(dest_rows)
                target = max(0, min(new_index, len(dest_visible)))
                dest_order = placed_physical(
                    dest_rows + [{"%s_uid" % object_type: object_uid}], target)
                after = json.dumps({"parent_uid": new_parent_uid, "index": target},
                                   sort_keys=True)
                stage(dest_rows)
                # Move the object under its NEW parent at the first free
                # staged slot (past every destination row staged above).
                self.db.exec(
                    "UPDATE %s SET %s=?,order_index=?,%s=?,updated_at=? "
                    "WHERE %s=?" % (tables[0], parent_col, meta_col,
                                    tables[1]),
                    (new_parent_uid, 1000000 + len(dest_rows),
                     1000000 + len(dest_rows) + 1, now, object_uid))
                settle(dest_order)
                stage(remaining)
                settle([r[tables[1]] for r in remaining])
            audit_action = "chapter_moved" if object_type == "chapter" else "scene_moved"
            self._writing_audit(branch_uid, object_type, object_uid, None,
                                audit_action, before_hash=before, after_hash=after,
                                reason=reason.strip(), actor=actor)
            if self.db.exec(
                    "UPDATE branches SET state_version=state_version+1 "
                    "WHERE branch_uid=? AND state_version=?",
                    (branch_uid, expected_version)).rowcount != 1:
                raise VersionConflict("branch state changed during move")
            if object_type == "scene":
                # Scene membership affects both chapter rollups. Keep this in
                # the same transaction as the structural move so a worker can
                # never complete against a half-updated hierarchy.
                self._cancel_chapter_summary_tasks_for_scene_change_in_transaction(
                    branch_uid, old_parent_uid, now)
                if new_parent_uid != old_parent_uid:
                    self._cancel_chapter_summary_tasks_for_scene_change_in_transaction(
                        branch_uid, new_parent_uid, now)
            if object_type == "scene":
                for chapter in dict.fromkeys((old_parent_uid, new_parent_uid)):
                    for kind in ("one_line", "detailed"):
                        self._schedule_chapter_rollup_in_transaction(branch_uid, chapter, self.get_state_version(branch_uid), kind)
            # Moving a chapter between books does not change its scene set or
            # accepted Draft sources; chapter Summary work remains valid.
            self.db.commit()
            return {"object_type": object_type, "object_uid": object_uid,
                    "old_parent_uid": old_parent_uid, "new_parent_uid": new_parent_uid,
                    "old_index": old_index, "new_index": target, "moved": True,
                    "state_version": expected_version + 1}
        except Exception:
            self.db.rollback()
            raise
