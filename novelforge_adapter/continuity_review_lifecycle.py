"""Writing lifecycle preview/apply methods (extracted from continuity_review.py)."""
from .common import *


class ContinuityLifecycleMixin:
    def _writing_lifecycle_snapshot(self, branch_uid, target_type, target_uid, action):
        """Build a branch-local, content-free archive/restore preview and digest."""
        if target_type not in ("scene", "chapter", "book"):
            raise StorageError("lifecycle target_type must be scene, chapter or book")
        if action not in ("archive", "restore"):
            raise StorageError("lifecycle action must be archive or restore")
        if not self._writing_object_belongs(branch_uid, target_type, target_uid):
            raise StorageError("lifecycle target does not belong to branch story")
        table, key = {"scene": ("writing_scenes", "scene_uid"),
                      "chapter": ("writing_chapters", "chapter_uid"),
                      "book": ("writing_books", "book_uid")}[target_type]
        objects = self.db.query("SELECT * FROM %s WHERE %s=?" % (table, key), (target_uid,))
        if not objects:
            raise StorageError("lifecycle target not found")
        state_rows = self.db.query(
            "SELECT lifecycle_state,status,accepted_draft_uid,content_hash,outline_text,metadata "
            "FROM writing_object_state WHERE branch_uid=? AND object_type=? AND object_uid=?",
            (branch_uid, target_type, target_uid))
        current = state_rows[0]["lifecycle_state"] if state_rows else "active"
        if action == "archive" and current == "tombstoned":
            raise StorageError("writing object is already archived in this branch")
        if action == "restore" and current != "tombstoned":
            raise StorageError("writing object is not archived in this branch")
        # Children restore only through their own or an ancestor's explicit
        # restore; a direct restore under an archived parent is refused so the
        # hierarchy never shows an active child under a hidden parent.
        if action == "restore" and target_type == "scene":
            parent_rows = self.db.query(
                "SELECT cs.lifecycle_state AS parent_lifecycle_state "
                "FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid "
                "LEFT JOIN writing_object_state cs ON cs.branch_uid=? AND cs.object_type='chapter' "
                "AND cs.object_uid=c.chapter_uid WHERE s.scene_uid=?", (branch_uid, target_uid))
            if parent_rows and parent_rows[0]["parent_lifecycle_state"] == "tombstoned":
                raise StorageError("parent chapter is archived in this branch")
        elif action == "restore" and target_type == "chapter":
            parent_rows = self.db.query(
                "SELECT bs.lifecycle_state AS parent_lifecycle_state "
                "FROM writing_chapters c LEFT JOIN writing_object_state bs ON bs.branch_uid=? "
                "AND bs.object_type='book' AND bs.object_uid=c.book_uid WHERE c.chapter_uid=?",
                (branch_uid, target_uid))
            if parent_rows and parent_rows[0]["parent_lifecycle_state"] == "tombstoned":
                raise StorageError("parent book is archived in this branch")
        has_placements = bool(self._has_scene_placements())
        if has_placements:
            if target_type == "scene":
                scene_rows = self.db.query(
                    "SELECT s.scene_uid,s.title,pl.chapter_uid AS chapter_uid,st.accepted_draft_uid,"
                    "st.lifecycle_state AS scene_lifecycle_state,st.metadata AS scene_metadata,"
                    "(SELECT COUNT(*) FROM writing_scene_drafts d WHERE d.branch_uid=? AND d.scene_uid=s.scene_uid) AS draft_count,"
                    "(SELECT COUNT(*) FROM writing_scene_notes n WHERE n.branch_uid=? AND n.scene_uid=s.scene_uid AND n.lifecycle_state='active') AS note_count,"
                    "(SELECT COUNT(*) FROM writing_scene_beats b WHERE b.branch_uid=? AND b.scene_uid=s.scene_uid AND b.lifecycle_state='active') AS beat_count "
                    "FROM writing_scene_placements pl JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                    "LEFT JOIN writing_object_state st ON st.branch_uid=pl.branch_uid "
                    "AND st.object_type='scene' AND st.object_uid=s.scene_uid "
                    "WHERE pl.branch_uid=? AND pl.scene_uid=?",
                    (branch_uid,branch_uid,branch_uid,branch_uid,target_uid))
            elif target_type == "chapter":
                scene_rows = self.db.query(
                    "SELECT s.scene_uid,s.title,pl.chapter_uid AS chapter_uid,st.accepted_draft_uid,"
                    "st.lifecycle_state AS scene_lifecycle_state,st.metadata AS scene_metadata,"
                    "(SELECT COUNT(*) FROM writing_scene_drafts d WHERE d.branch_uid=? AND d.scene_uid=s.scene_uid) AS draft_count,"
                    "(SELECT COUNT(*) FROM writing_scene_notes n WHERE n.branch_uid=? AND n.scene_uid=s.scene_uid AND n.lifecycle_state='active') AS note_count,"
                    "(SELECT COUNT(*) FROM writing_scene_beats b WHERE b.branch_uid=? AND b.scene_uid=s.scene_uid AND b.lifecycle_state='active') AS beat_count "
                    "FROM writing_scene_placements pl JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                    "LEFT JOIN writing_object_state st ON st.branch_uid=pl.branch_uid "
                    "AND st.object_type='scene' AND st.object_uid=s.scene_uid "
                    "WHERE pl.branch_uid=? AND pl.chapter_uid=? ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid",
                    (branch_uid,branch_uid,branch_uid,branch_uid,target_uid))
            else:
                scene_rows = self.db.query(
                    "SELECT s.scene_uid,s.title,pl.chapter_uid AS chapter_uid,st.accepted_draft_uid,"
                    "st.lifecycle_state AS scene_lifecycle_state,st.metadata AS scene_metadata,"
                    "(SELECT COUNT(*) FROM writing_scene_drafts d WHERE d.branch_uid=? AND d.scene_uid=s.scene_uid) AS draft_count,"
                    "(SELECT COUNT(*) FROM writing_scene_notes n WHERE n.branch_uid=? AND n.scene_uid=s.scene_uid AND n.lifecycle_state='active') AS note_count,"
                    "(SELECT COUNT(*) FROM writing_scene_beats b WHERE b.branch_uid=? AND b.scene_uid=s.scene_uid AND b.lifecycle_state='active') AS beat_count "
                    "FROM writing_scene_placements pl JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                    "JOIN writing_chapters c ON c.chapter_uid=pl.chapter_uid "
                    "LEFT JOIN writing_object_state st ON st.branch_uid=pl.branch_uid "
                    "AND st.object_type='scene' AND st.object_uid=s.scene_uid "
                    "WHERE pl.branch_uid=? AND c.book_uid=? ORDER BY pl.chapter_uid,pl.sort_key COLLATE BINARY,pl.scene_uid",
                    (branch_uid,branch_uid,branch_uid,branch_uid,target_uid))
        elif target_type == "scene":
            scene_rows = self.db.query(
                "SELECT s.scene_uid,s.title,s.chapter_uid,st.accepted_draft_uid,"
                "st.lifecycle_state AS scene_lifecycle_state,st.metadata AS scene_metadata,"
                "(SELECT COUNT(*) FROM writing_scene_drafts d WHERE d.branch_uid=? AND d.scene_uid=s.scene_uid) AS draft_count,"
                "(SELECT COUNT(*) FROM writing_scene_notes n WHERE n.branch_uid=? AND n.scene_uid=s.scene_uid AND n.lifecycle_state='active') AS note_count,"
                "(SELECT COUNT(*) FROM writing_scene_beats b WHERE b.branch_uid=? AND b.scene_uid=s.scene_uid AND b.lifecycle_state='active') AS beat_count "
                "FROM writing_scenes s LEFT JOIN writing_object_state st ON st.branch_uid=? "
                "AND st.object_type='scene' AND st.object_uid=s.scene_uid WHERE s.scene_uid=?",
                (branch_uid, branch_uid, branch_uid, branch_uid, target_uid))
        elif target_type == "chapter":
            scene_rows = self.db.query(
                "SELECT s.scene_uid,s.title,s.chapter_uid,st.accepted_draft_uid,"
                "st.lifecycle_state AS scene_lifecycle_state,st.metadata AS scene_metadata,"
                "(SELECT COUNT(*) FROM writing_scene_drafts d WHERE d.branch_uid=? AND d.scene_uid=s.scene_uid) AS draft_count,"
                "(SELECT COUNT(*) FROM writing_scene_notes n WHERE n.branch_uid=? AND n.scene_uid=s.scene_uid AND n.lifecycle_state='active') AS note_count,"
                "(SELECT COUNT(*) FROM writing_scene_beats b WHERE b.branch_uid=? AND b.scene_uid=s.scene_uid AND b.lifecycle_state='active') AS beat_count "
                "FROM writing_scenes s LEFT JOIN writing_object_state st ON st.branch_uid=? "
                "AND st.object_type='scene' AND st.object_uid=s.scene_uid "
                "WHERE s.chapter_uid=? ORDER BY s.order_index,s.scene_uid",
                (branch_uid, branch_uid, branch_uid, branch_uid, target_uid))
        else:
            scene_rows = self.db.query(
                "SELECT s.scene_uid,s.title,s.chapter_uid,st.accepted_draft_uid,"
                "st.lifecycle_state AS scene_lifecycle_state,st.metadata AS scene_metadata,"
                "(SELECT COUNT(*) FROM writing_scene_drafts d WHERE d.branch_uid=? AND d.scene_uid=s.scene_uid) AS draft_count,"
                "(SELECT COUNT(*) FROM writing_scene_notes n WHERE n.branch_uid=? AND n.scene_uid=s.scene_uid AND n.lifecycle_state='active') AS note_count,"
                "(SELECT COUNT(*) FROM writing_scene_beats b WHERE b.branch_uid=? AND b.scene_uid=s.scene_uid AND b.lifecycle_state='active') AS beat_count "
                "FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid "
                "LEFT JOIN writing_object_state st ON st.branch_uid=? "
                "AND st.object_type='scene' AND st.object_uid=s.scene_uid "
                "WHERE c.book_uid=? ORDER BY s.chapter_uid,s.order_index,s.scene_uid",
                (branch_uid, branch_uid, branch_uid, branch_uid, target_uid))
        scenes = [dict(row) for row in scene_rows]
        if has_placements and target_type == "scene" and len(scenes) != 1:
            raise StorageError("scene placement is missing or ambiguous in this branch")

        def _lifecycle_marker(metadata_text):
            try:
                parsed = json.loads(metadata_text or "{}")
            except (TypeError, ValueError):
                return {}
            if not isinstance(parsed, dict):
                return {}
            marker = parsed.get("lifecycle", {})
            return marker if isinstance(marker, dict) else {}

        chapter_refs = []
        transition_chapters = set()
        child_chapter_transition_count = 0
        if target_type == "book":
            chapter_rows = self.db.query(
                "SELECT c.chapter_uid,c.title,c.chapter_number,st.lifecycle_state AS chapter_lifecycle_state,"
                "st.metadata AS chapter_metadata "
                "FROM writing_chapters c LEFT JOIN writing_object_state st "
                "ON st.branch_uid=? AND st.object_type='chapter' AND st.object_uid=c.chapter_uid "
                "WHERE c.book_uid=? ORDER BY c.order_index,c.chapter_number,c.chapter_uid",
                (branch_uid, target_uid))
            chapter_refs = [dict(row) for row in chapter_rows]
            for chapter in chapter_refs:
                if action == "archive":
                    if chapter.get("chapter_lifecycle_state") != "tombstoned":
                        transition_chapters.add(chapter["chapter_uid"])
                else:
                    marker = _lifecycle_marker(chapter.get("chapter_metadata"))
                    if (chapter.get("chapter_lifecycle_state") == "tombstoned"
                            and marker.get("archived_by_book_uid") == target_uid):
                        transition_chapters.add(chapter["chapter_uid"])
            child_chapter_transition_count = len(transition_chapters)
        child_scene_transition_count = 0
        if target_type == "chapter":
            for scene in scenes:
                if action == "archive":
                    if scene.get("scene_lifecycle_state") != "tombstoned":
                        child_scene_transition_count += 1
                else:
                    lifecycle = _lifecycle_marker(scene.get("scene_metadata"))
                    if lifecycle.get("archived_by_chapter_uid") == target_uid:
                        child_scene_transition_count += 1
        elif target_type == "book":
            for scene in scenes:
                if action == "archive":
                    if (scene.get("chapter_uid") in transition_chapters
                            and scene.get("scene_lifecycle_state") != "tombstoned"):
                        child_scene_transition_count += 1
                else:
                    chapter_uid = scene.get("chapter_uid")
                    lifecycle = _lifecycle_marker(scene.get("scene_metadata"))
                    if (chapter_uid in transition_chapters
                            and scene.get("scene_lifecycle_state") == "tombstoned"
                            and lifecycle.get("archived_by_chapter_uid") == chapter_uid):
                        child_scene_transition_count += 1
        reports = self.list_agent_reports(branch_uid, limit=200)
        scene_ids = {row["scene_uid"] for row in scenes}
        chapter_ids = {row["chapter_uid"] for row in chapter_refs}
        report_refs = []
        for report in reports:
            source_uid = report.get("target_uid")
            source_type = report.get("target_type")
            if ((source_type == target_type and source_uid == target_uid)
                    or (source_type == "scene" and source_uid in scene_ids)
                    or (source_type == "chapter" and source_uid in chapter_ids)):
                report_refs.append({
                    "report_uid": report.get("report_uid"),
                    "target_type": source_type, "target_uid": source_uid,
                    "stale": bool(report.get("stale")),
                })
        state_version = self.get_state_version(branch_uid)
        payload = {
            "branch_uid": branch_uid, "target_type": target_type, "target_uid": target_uid,
            "action": action, "state_version": state_version, "current_lifecycle_state": current,
            "scenes": scenes, "reports": report_refs,
            "child_scene_transition_count": child_scene_transition_count,
        }
        if target_type == "book":
            payload["chapters"] = [
                {key_name: row.get(key_name) for key_name in
                 ("chapter_uid", "title", "chapter_number", "chapter_lifecycle_state")}
                for row in chapter_refs
            ]
            payload["child_chapter_transition_count"] = child_chapter_transition_count
        digest = hashlib.sha256(json.dumps(
            payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")).hexdigest()
        snapshot = {
            "branch_uid": branch_uid, "target_type": target_type, "target_uid": target_uid,
            "action": action, "expected_version": state_version, "preview_digest": digest,
            "current_lifecycle_state": current, "affected_scene_count": len(scenes),
            "accepted_scene_count": sum(1 for row in scenes if row.get("accepted_draft_uid")),
            "candidate_history_count": sum(int(row.get("draft_count") or 0) for row in scenes),
            "child_scene_transition_count": child_scene_transition_count,
            "active_note_count": sum(int(row.get("note_count") or 0) for row in scenes),
            "active_beat_count": sum(int(row.get("beat_count") or 0) for row in scenes),
            "agent_report_count": len(report_refs), "agent_reports": report_refs,
            "scene_refs": [{"scene_uid": row["scene_uid"], "title": row["title"],
                            "chapter_uid": row["chapter_uid"]} for row in scenes],
            "preserves_candidates_and_accepted_text": True,
            "branch_local_only": True, "hard_delete_allowed": False,
            "hard_delete_reason": "Writing structure is shared by branches; use archive/restore to preserve history.",
        }
        if target_type == "book":
            snapshot["affected_chapter_count"] = len(chapter_refs)
            snapshot["child_chapter_transition_count"] = child_chapter_transition_count
            snapshot["chapter_refs"] = [
                {"chapter_uid": row["chapter_uid"], "title": row["title"]}
                for row in chapter_refs
            ]
        return snapshot

    def preview_writing_lifecycle(self, branch_uid, target_type, target_uid, action="archive"):
        """Read-only archive/restore impact preview. No prose or Canon is changed."""
        with self.db.lock:
            return self._writing_lifecycle_snapshot(branch_uid, target_type, target_uid, action)

    def set_writing_lifecycle(self, branch_uid, target_type, target_uid, action,
                              expected_version, preview_digest, reason):
        """Apply a branch-local tombstone/restore after a fresh, versioned preview."""
        if isinstance(expected_version, bool) or not isinstance(expected_version, int) or expected_version < 0:
            raise StorageError("expected_version must be a non-negative integer")
        if not isinstance(preview_digest, str) or len(preview_digest) != 64:
            raise StorageError("preview_digest must be a SHA-256 digest")
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 2000:
            raise StorageError("a reason of 1-2000 characters is required")
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch changed after lifecycle preview; refresh the preview")
            fresh = self._writing_lifecycle_snapshot(branch_uid, target_type, target_uid, action)
            if fresh["expected_version"] != expected_version or fresh["preview_digest"] != preview_digest:
                raise VersionConflict("lifecycle impact preview is stale; refresh before confirming")
            target_state = "tombstoned" if action == "archive" else "active"
            has_placements = bool(self._has_scene_placements())
            changed_chapters = 0
            changed_children = 0

            def cascade_scenes(scene_list, marker_field, owner_uid):
                """Archive/restore branch-local scene states for one cascade owner."""
                changed = 0
                for scene in scene_list:
                    scene_uid = scene["scene_uid"]
                    child_rows = self.db.query(
                        "SELECT lifecycle_state,metadata,status FROM writing_object_state "
                        "WHERE branch_uid=? AND object_type='scene' AND object_uid=?",
                        (branch_uid, scene_uid))
                    child_metadata = {}
                    child_state = child_rows[0]["lifecycle_state"] if child_rows else "active"
                    if child_rows:
                        try:
                            child_metadata = json.loads(child_rows[0]["metadata"] or "{}")
                        except (TypeError, ValueError):
                            child_metadata = {}
                    if not isinstance(child_metadata, dict):
                        child_metadata = {}
                    child_lifecycle = child_metadata.get("lifecycle", {})
                    if not isinstance(child_lifecycle, dict):
                        child_lifecycle = {}
                    if action == "archive":
                        if child_state == "tombstoned":
                            continue
                        child_lifecycle.update({
                            marker_field: owner_uid,
                            "previous_lifecycle_state": child_state,
                        })
                        child_metadata["lifecycle"] = child_lifecycle
                        encoded = json.dumps(child_metadata, ensure_ascii=False, sort_keys=True)
                        if child_rows:
                            changed += self.db.exec(
                                "UPDATE writing_object_state SET lifecycle_state='tombstoned',metadata=?,updated_at=? "
                                "WHERE branch_uid=? AND object_type='scene' AND object_uid=? AND lifecycle_state=?",
                                (encoded, now_ts(), branch_uid, scene_uid, child_state)).rowcount
                        else:
                            self.db.exec(
                                "INSERT INTO writing_object_state "
                                "(branch_uid,object_type,object_uid,status,outline_text,metadata,lifecycle_state,updated_at) "
                                "VALUES (?,'scene',?,'planned','',?,'tombstoned',?)",
                                (branch_uid, scene_uid, encoded, now_ts()))
                            changed += 1
                        if has_placements:
                            from .placement_backfill import set_branch_placement_visibility
                            set_branch_placement_visibility(
                                self.db,branch_uid,scene_uid,"tombstoned",now_ts())
                    else:
                        if child_state != "tombstoned" or child_lifecycle.get(marker_field) != owner_uid:
                            continue
                        previous = child_lifecycle.get("previous_lifecycle_state", "active")
                        if previous not in ("active", "inactive"):
                            previous = "active"
                        child_lifecycle.pop(marker_field, None)
                        child_lifecycle.pop("previous_lifecycle_state", None)
                        child_lifecycle["restored_by_" + marker_field.replace("archived_by_", "")] = owner_uid
                        child_metadata["lifecycle"] = child_lifecycle
                        changed += self.db.exec(
                            "UPDATE writing_object_state SET lifecycle_state=?,metadata=?,updated_at=? "
                            "WHERE branch_uid=? AND object_type='scene' AND object_uid=? AND lifecycle_state='tombstoned'",
                            (previous, json.dumps(child_metadata, ensure_ascii=False, sort_keys=True),
                             now_ts(), branch_uid, scene_uid)).rowcount
                        if has_placements:
                            from .placement_backfill import set_branch_placement_visibility
                            child_status = child_rows[0]["status"] if child_rows else "planned"
                            visibility = "archived" if child_status=="archived" else previous
                            set_branch_placement_visibility(
                                self.db,branch_uid,scene_uid,visibility,now_ts())
                return changed

            # Chapter archive cascades to branch-local scene states. Independently
            # archived scenes are not restored when their parent is restored.
            # Book archive cascades to chapters (archived_by_book_uid marker)
            # and then through the same chapter scene cascade; restore returns
            # exactly the rows this operation tombstoned.
            if target_type == "chapter":
                changed_children = cascade_scenes(
                    fresh["scene_refs"], "archived_by_chapter_uid", target_uid)
            elif target_type == "book":
                chapters_transitioned = []
                for chapter in fresh.get("chapter_refs", []):
                    chapter_uid = chapter["chapter_uid"]
                    ch_rows = self.db.query(
                        "SELECT lifecycle_state,metadata FROM writing_object_state "
                        "WHERE branch_uid=? AND object_type='chapter' AND object_uid=?",
                        (branch_uid, chapter_uid))
                    ch_state = ch_rows[0]["lifecycle_state"] if ch_rows else "active"
                    ch_metadata = {}
                    if ch_rows:
                        try:
                            ch_metadata = json.loads(ch_rows[0]["metadata"] or "{}")
                        except (TypeError, ValueError):
                            ch_metadata = {}
                    if not isinstance(ch_metadata, dict):
                        ch_metadata = {}
                    ch_lifecycle = ch_metadata.get("lifecycle", {})
                    if not isinstance(ch_lifecycle, dict):
                        ch_lifecycle = {}
                    if action == "archive":
                        if ch_state == "tombstoned":
                            continue
                        ch_lifecycle.update({
                            "archived_by_book_uid": target_uid,
                            "previous_lifecycle_state": ch_state,
                        })
                        ch_metadata["lifecycle"] = ch_lifecycle
                        encoded = json.dumps(ch_metadata, ensure_ascii=False, sort_keys=True)
                        if ch_rows:
                            changed_chapters += self.db.exec(
                                "UPDATE writing_object_state SET lifecycle_state='tombstoned',metadata=?,updated_at=? "
                                "WHERE branch_uid=? AND object_type='chapter' AND object_uid=? AND lifecycle_state=?",
                                (encoded, now_ts(), branch_uid, chapter_uid, ch_state)).rowcount
                        else:
                            self.db.exec(
                                "INSERT INTO writing_object_state "
                                "(branch_uid,object_type,object_uid,status,outline_text,metadata,lifecycle_state,updated_at) "
                                "VALUES (?,'chapter',?,'planned','',?,'tombstoned',?)",
                                (branch_uid, chapter_uid, encoded, now_ts()))
                            changed_chapters += 1
                        chapters_transitioned.append(chapter_uid)
                    else:
                        if ch_state != "tombstoned" or ch_lifecycle.get("archived_by_book_uid") != target_uid:
                            continue
                        previous = ch_lifecycle.get("previous_lifecycle_state", "active")
                        if previous not in ("active", "inactive"):
                            previous = "active"
                        ch_lifecycle.pop("archived_by_book_uid", None)
                        ch_lifecycle.pop("previous_lifecycle_state", None)
                        ch_lifecycle["restored_by_book_uid"] = target_uid
                        ch_metadata["lifecycle"] = ch_lifecycle
                        changed_chapters += self.db.exec(
                            "UPDATE writing_object_state SET lifecycle_state=?,metadata=?,updated_at=? "
                            "WHERE branch_uid=? AND object_type='chapter' AND object_uid=? AND lifecycle_state='tombstoned'",
                            (previous, json.dumps(ch_metadata, ensure_ascii=False, sort_keys=True),
                             now_ts(), branch_uid, chapter_uid)).rowcount
                        chapters_transitioned.append(chapter_uid)
                for chapter_uid in chapters_transitioned:
                    chapter_scenes = [s for s in fresh["scene_refs"]
                                      if s.get("chapter_uid") == chapter_uid]
                    changed_children += cascade_scenes(
                        chapter_scenes, "archived_by_chapter_uid", chapter_uid)
            existing = self.db.query(
                "SELECT metadata FROM writing_object_state WHERE branch_uid=? AND object_type=? AND object_uid=?",
                (branch_uid, target_type, target_uid))
            metadata = {}
            if existing:
                try:
                    metadata = json.loads(existing[0]["metadata"] or "{}")
                except (TypeError, ValueError):
                    metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            metadata["lifecycle"] = {
                "action": action, "reason": reason.strip(), "updated_at": now_ts(),
                "preview_digest": preview_digest,
            }
            if existing:
                changed = self.db.exec(
                    "UPDATE writing_object_state SET lifecycle_state=?,metadata=?,updated_at=? "
                    "WHERE branch_uid=? AND object_type=? AND object_uid=? AND lifecycle_state=?",
                    (target_state, json.dumps(metadata, ensure_ascii=False, sort_keys=True), now_ts(),
                     branch_uid, target_type, target_uid, fresh["current_lifecycle_state"])).rowcount
                if changed != 1:
                    raise VersionConflict("writing object lifecycle changed during confirmation")
            else:
                self.db.exec(
                    "INSERT INTO writing_object_state "
                    "(branch_uid,object_type,object_uid,status,outline_text,metadata,lifecycle_state,updated_at) "
                    "VALUES (?,?,?,'planned','',?,?,?)",
                    (branch_uid, target_type, target_uid,
                     json.dumps(metadata, ensure_ascii=False, sort_keys=True), target_state, now_ts()))
            if has_placements and target_type == "scene":
                from .placement_backfill import set_branch_placement_visibility
                state_rows = self.db.query(
                    "SELECT status FROM writing_object_state WHERE branch_uid=? "
                    "AND object_type='scene' AND object_uid=?", (branch_uid,target_uid))
                visibility = ("tombstoned" if action=="archive" else
                              "archived" if state_rows and state_rows[0]["status"]=="archived" else "active")
                set_branch_placement_visibility(
                    self.db,branch_uid,target_uid,visibility,now_ts())
            expected_delta = 1 + changed_chapters + changed_children
            if self.get_state_version(branch_uid) != expected_version + expected_delta:
                raise VersionConflict("branch version did not advance by the expected lifecycle delta")
            result = {
                "branch_uid": branch_uid, "target_type": target_type, "target_uid": target_uid,
                "action": action, "lifecycle_state": target_state,
                "state_version": self.get_state_version(branch_uid),
                "preserved_scene_count": fresh["affected_scene_count"],
                "child_scene_transitions": changed_children,
                "child_chapter_transitions": changed_chapters,
                "preserved_candidate_history_count": fresh["candidate_history_count"],
                "preserved_agent_report_count": fresh["agent_report_count"],
                "branch_local_only": True, "physical_delete_performed": False,
            }
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

