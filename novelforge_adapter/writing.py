"""Story manuscript hierarchy API over the existing 0.1.7 tables."""
from .common import *


class WritingMixin:
    _WRITING_TABLES = {
        "series": ("writing_series", "series_uid"),
        "book": ("writing_books", "book_uid"),
        "arc": ("writing_arcs", "arc_uid"),
        "chapter": ("writing_chapters", "chapter_uid"),
        "scene": ("writing_scenes", "scene_uid"),
    }

    def _branch_placements_enabled(self):
        return bool(self.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"))

    def _has_scene_placements(self):
        """Alias for placement-table availability (0.2.11 bootstrap guarantees it)."""
        return self._branch_placements_enabled()

    def _branch_scene_placement(self, branch_uid, scene_uid):
        if not self._branch_placements_enabled():
            return None
        rows = self.db.query(
            "SELECT branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at "
            "FROM writing_scene_placements WHERE branch_uid=? AND scene_uid=?",
            (branch_uid,scene_uid))
        if len(rows) != 1:
            raise StorageError("scene placement missing or ambiguous in branch")
        return dict(rows[0])

    def get_writing_hierarchy(self, branch_uid):
        """Return the shared manuscript tree for the story owned by a branch."""
        branches = self.db.query("SELECT story_uid FROM branches WHERE branch_uid=?", (branch_uid,))
        if not branches:
            raise StorageError("unknown branch")
        story_uid = branches[0]["story_uid"]
        projects = self.db.query("SELECT * FROM writing_projects WHERE story_uid=?", (story_uid,))
        if not projects:
            return {"story_uid": story_uid, "project": None, "series": [], "books": [],
                    "arcs": [], "chapters": [], "scenes": [], "archived": []}
        project = dict(projects[0])
        result = {"story_uid": story_uid, "project": project}
        for key, (table, _) in self._WRITING_TABLES.items():
            if key == "series":
                rows = self.db.query("SELECT * FROM writing_series WHERE project_uid=? ORDER BY order_index,series_uid",
                                     (project["project_uid"],))
            elif key == "book":
                rows = self.db.query(
                    "SELECT b.* FROM writing_books b WHERE b.project_uid=? "
                    "AND NOT EXISTS (SELECT 1 FROM writing_object_state bs "
                    "WHERE bs.branch_uid=? AND bs.object_type='book' "
                    "AND bs.object_uid=b.book_uid AND bs.lifecycle_state='tombstoned') "
                    "ORDER BY b.order_index,b.book_uid",
                    (project["project_uid"], branch_uid))
            elif key == "arc":
                rows = self.db.query("SELECT a.* FROM writing_arcs a JOIN writing_books b ON b.book_uid=a.book_uid "
                                     "WHERE b.project_uid=? AND NOT EXISTS (SELECT 1 FROM writing_object_state bs "
                                     "WHERE bs.branch_uid=? AND bs.object_type='book' "
                                     "AND bs.object_uid=b.book_uid AND bs.lifecycle_state='tombstoned') "
                                     "ORDER BY b.order_index,a.order_index,a.arc_uid",
                                     (project["project_uid"], branch_uid))
            elif key == "chapter":
                rows = self.db.query("SELECT c.* FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid "
                                     "WHERE b.project_uid=? AND NOT EXISTS (SELECT 1 FROM writing_object_state tc "
                                     "WHERE tc.branch_uid=? AND tc.object_type='chapter' "
                                     "AND tc.object_uid=c.chapter_uid AND tc.lifecycle_state='tombstoned') "
                                     "AND NOT EXISTS (SELECT 1 FROM writing_object_state bs "
                                     "WHERE bs.branch_uid=? AND bs.object_type='book' "
                                     "AND bs.object_uid=b.book_uid AND bs.lifecycle_state='tombstoned') "
                                     "ORDER BY b.order_index,c.order_index,c.chapter_uid",
                                     (project["project_uid"], branch_uid, branch_uid))
            else:
                if self._branch_placements_enabled():
                    rows = self.db.query(
                        "SELECT s.*,pl.chapter_uid AS placement_chapter_uid,"
                        "pl.sort_key AS placement_sort_key "
                        "FROM writing_scene_placements pl JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                        "JOIN writing_chapters c ON c.chapter_uid=pl.chapter_uid "
                        "JOIN writing_books b ON b.book_uid=c.book_uid "
                        "WHERE pl.branch_uid=? AND b.project_uid=? AND pl.visibility_state<>'tombstoned' "
                        "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc "
                        "WHERE tc.branch_uid=? AND tc.object_type='chapter' "
                        "AND tc.object_uid=pl.chapter_uid AND tc.lifecycle_state='tombstoned') "
                        "AND NOT EXISTS (SELECT 1 FROM writing_object_state bs "
                        "WHERE bs.branch_uid=? AND bs.object_type='book' "
                        "AND bs.object_uid=b.book_uid AND bs.lifecycle_state='tombstoned') "
                        "ORDER BY b.order_index,c.order_index,pl.sort_key COLLATE BINARY,s.scene_uid",
                        (branch_uid,project["project_uid"],branch_uid,branch_uid))
                else:
                    rows = self.db.query("SELECT s.* FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid "
                                         "JOIN writing_books b ON b.book_uid=c.book_uid WHERE b.project_uid=? "
                                         "AND NOT EXISTS (SELECT 1 FROM writing_object_state ts "
                                         "WHERE ts.branch_uid=? AND ts.object_type='scene' "
                                         "AND ts.object_uid=s.scene_uid AND ts.lifecycle_state='tombstoned') "
                                         "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc "
                                         "WHERE tc.branch_uid=? AND tc.object_type='chapter' "
                                         "AND tc.object_uid=c.chapter_uid AND tc.lifecycle_state='tombstoned') "
                                         "AND NOT EXISTS (SELECT 1 FROM writing_object_state bs "
                                         "WHERE bs.branch_uid=? AND bs.object_type='book' "
                                         "AND bs.object_uid=b.book_uid AND bs.lifecycle_state='tombstoned') "
                                         "ORDER BY b.order_index,c.order_index,s.order_index,s.scene_uid",
                                         (project["project_uid"], branch_uid, branch_uid, branch_uid))
            plural_key = {"series": "series", "book": "books", "arc": "arcs", "chapter": "chapters", "scene": "scenes"}[key]
            if key == "scene" and self._branch_placements_enabled():
                converted, positions = [], {}
                for row in rows:
                    item = dict(row)
                    chapter = item.pop("placement_chapter_uid")
                    item["sort_key"] = item.pop("placement_sort_key")
                    item["chapter_uid"] = chapter
                    item["order_index"] = positions.get(chapter,0)
                    item["scene_number"] = item["order_index"] + 1
                    positions[chapter] = item["order_index"] + 1
                    converted.append(item)
                result[plural_key] = converted
            else:
                result[plural_key] = [dict(row) for row in rows]
        # Archived structural nodes are exposed separately for explicit restore;
        # normal hierarchy/statistics only include active branch-visible nodes.
        result["archived"] = []
        result["archived"].extend([{"object_type": "book", **dict(row)} for row in self.db.query(
            "SELECT b.book_uid,b.title,b.order_index FROM writing_books b WHERE b.project_uid=? "
            "AND EXISTS (SELECT 1 FROM writing_object_state bs WHERE bs.branch_uid=? "
            "AND bs.object_type='book' AND bs.object_uid=b.book_uid "
            "AND bs.lifecycle_state='tombstoned') ORDER BY b.order_index,b.book_uid",
            (project["project_uid"], branch_uid))])
        result["archived"].extend([{"object_type": "chapter", **dict(row)} for row in self.db.query(
            "SELECT c.chapter_uid,c.title,c.chapter_number,c.book_uid,c.order_index "
            "FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid "
            "WHERE b.project_uid=? AND EXISTS (SELECT 1 FROM writing_object_state st "
            "WHERE st.branch_uid=? AND st.object_type='chapter' AND st.object_uid=c.chapter_uid "
            "AND st.lifecycle_state='tombstoned') "
            "AND NOT EXISTS (SELECT 1 FROM writing_object_state bs WHERE bs.branch_uid=? "
            "AND bs.object_type='book' AND bs.object_uid=b.book_uid AND bs.lifecycle_state='tombstoned') "
            "ORDER BY b.order_index,c.order_index,c.chapter_uid",
            (project["project_uid"], branch_uid, branch_uid))])
        if self._branch_placements_enabled():
            archived_scenes = self.db.query(
                "SELECT s.scene_uid,s.title,s.scene_number,pl.chapter_uid AS chapter_uid,"
                "c.title AS chapter_title,pl.sort_key "
                "FROM writing_scene_placements pl JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                "JOIN writing_chapters c ON c.chapter_uid=pl.chapter_uid "
                "JOIN writing_books b ON b.book_uid=c.book_uid WHERE pl.branch_uid=? "
                "AND b.project_uid=? AND pl.visibility_state='tombstoned' "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state ct WHERE ct.branch_uid=? "
                "AND ct.object_type='chapter' AND ct.object_uid=pl.chapter_uid AND ct.lifecycle_state='tombstoned') "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state bs WHERE bs.branch_uid=? "
                "AND bs.object_type='book' AND bs.object_uid=b.book_uid AND bs.lifecycle_state='tombstoned') "
                "ORDER BY b.order_index,c.order_index,pl.sort_key COLLATE BINARY,s.scene_uid",
                (branch_uid,project["project_uid"],branch_uid,branch_uid))
        else:
            archived_scenes = self.db.query(
                "SELECT s.scene_uid,s.title,s.scene_number,s.chapter_uid,c.title AS chapter_title "
                "FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid "
                "JOIN writing_books b ON b.book_uid=c.book_uid WHERE b.project_uid=? "
                "AND EXISTS (SELECT 1 FROM writing_object_state st WHERE st.branch_uid=? "
                "AND st.object_type='scene' AND st.object_uid=s.scene_uid AND st.lifecycle_state='tombstoned') "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state ct WHERE ct.branch_uid=? "
                "AND ct.object_type='chapter' AND ct.object_uid=c.chapter_uid AND ct.lifecycle_state='tombstoned') "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state bs WHERE bs.branch_uid=? "
                "AND bs.object_type='book' AND bs.object_uid=b.book_uid AND bs.lifecycle_state='tombstoned') "
                "ORDER BY b.order_index,c.order_index,s.order_index,s.scene_uid",
                (project["project_uid"], branch_uid, branch_uid, branch_uid))
        result["archived"].extend([{"object_type": "scene", **dict(row)} for row in archived_scenes])
        return result

    def create_writing_object(self, branch_uid, object_type, title, parent_uid=None, object_uid=None):
        """Create one structural node. Structure is story-shared, not branch-local."""
        if not isinstance(title, str) or not title.strip():
            raise StorageError("title must be non-empty text")
        title = title.strip()
        branches = self.db.query("SELECT story_uid FROM branches WHERE branch_uid=?", (branch_uid,))
        if not branches:
            raise StorageError("unknown branch")
        story_uid = branches[0]["story_uid"]
        now = now_ts()
        uid = object_uid or ({"project":"wproj-", "series":"wser-", "book":"wbook-",
                              "arc":"warc-", "chapter":"wch-", "scene":"wscene-"}.get(object_type, ""))
        if not uid:
            raise StorageError("unsupported writing object_type")
        uid += uuid.uuid4().hex if object_uid is None else ""
        self.db.begin()
        try:
            if object_type == "project":
                existing = self.db.query("SELECT * FROM writing_projects WHERE story_uid=?", (story_uid,))
                if existing:
                    raise StorageError("this story already has a writing project")
                self.db.exec("INSERT INTO writing_projects VALUES(?,?,?,?,?,?,?)",
                             (uid, story_uid, title, "", "{}", now, now))
            elif object_type == "series":
                project = self._project_for_story(story_uid)
                if parent_uid and parent_uid != project["project_uid"]:
                    raise StorageError("series parent must be the story project")
                order = self._next_order("writing_series", "project_uid", project["project_uid"])
                self.db.exec("INSERT INTO writing_series VALUES(?,?,?,?,?,?,?)",
                             (uid, project["project_uid"], title, order, "{}", now, now))
            elif object_type == "book":
                project = self._project_for_story(story_uid)
                series_uid = None
                if parent_uid:
                    series = self.db.query("SELECT series_uid,project_uid FROM writing_series WHERE series_uid=?",
                                            (parent_uid,))
                    if series:
                        if series[0]["project_uid"] != project["project_uid"]:
                            raise StorageError("series belongs to another story")
                        series_uid = parent_uid
                    elif parent_uid != project["project_uid"]:
                        raise StorageError("book parent must be this project or one of its series")
                if series_uid:
                    order = self._next_order("writing_books", "series_uid", series_uid)
                else:
                    order = self.db.query("SELECT COALESCE(MAX(order_index),-1)+1 AS n FROM writing_books "
                                          "WHERE project_uid=? AND series_uid IS NULL",
                                          (project["project_uid"],))[0]["n"]
                self.db.exec("INSERT INTO writing_books VALUES(?,?,?,?,?,?,?,?,?)",
                             (uid, project["project_uid"], series_uid, title, order, "planned", "{}", now, now))
            elif object_type == "arc":
                book = self._book_for_story(parent_uid, story_uid)
                order = self._next_order("writing_arcs", "book_uid", parent_uid)
                self.db.exec("INSERT INTO writing_arcs VALUES(?,?,?,?,?,?,?,?)",
                             (uid, parent_uid, title, order, "planned", "{}", now, now))
            elif object_type == "chapter":
                parent_kind = "book"
                arc_uid = None
                arc = self.db.query("SELECT a.arc_uid,a.book_uid FROM writing_arcs a JOIN writing_books b ON b.book_uid=a.book_uid "
                                    "JOIN writing_projects p ON p.project_uid=b.project_uid WHERE a.arc_uid=? AND p.story_uid=?",
                                    (parent_uid, story_uid)) if parent_uid else []
                if arc:
                    arc_uid, book_uid = arc[0]["arc_uid"], arc[0]["book_uid"]
                else:
                    book_uid = parent_uid
                self._book_for_story(book_uid, story_uid)
                order = self._next_order("writing_chapters", "book_uid", book_uid)
                number = self.db.query("SELECT COALESCE(MAX(chapter_number),0)+1 AS n FROM writing_chapters WHERE book_uid=?",
                                       (book_uid,))[0]["n"]
                self.db.exec("INSERT INTO writing_chapters VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                             (uid, book_uid, arc_uid, number, order, title, "planned", None, None, None, "{}", now, now))
            elif object_type == "scene":
                chapter = self.db.query("SELECT c.chapter_uid FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid "
                                        "JOIN writing_projects p ON p.project_uid=b.project_uid WHERE c.chapter_uid=? AND p.story_uid=?",
                                        (parent_uid, story_uid))
                if not chapter:
                    raise StorageError("chapter parent does not belong to this story")
                order = self._next_order("writing_scenes", "chapter_uid", parent_uid)
                number = self.db.query("SELECT COALESCE(MAX(scene_number),0)+1 AS n FROM writing_scenes WHERE chapter_uid=?",
                                       (parent_uid,))[0]["n"]
                self.db.exec("INSERT INTO writing_scenes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                             (uid, parent_uid, number, order, title, "planned", None, None, None, "{}", now, now))
                if self._branch_placements_enabled():
                    from .placement_backfill import insert_scene_placements_all_branches
                    insert_scene_placements_all_branches(
                        self.db,uid,parent_uid,updated_at=now)
            else:
                raise StorageError("unsupported writing object_type")
            row = self._get_writing_row(object_type, uid)
            self.db.commit()
            return row
        except Exception:
            self.db.rollback()
            raise

    def _project_for_story(self, story_uid):
        rows = self.db.query("SELECT * FROM writing_projects WHERE story_uid=?", (story_uid,))
        if not rows:
            raise StorageError("create the Project before adding child objects")
        return dict(rows[0])

    def _book_for_story(self, book_uid, story_uid):
        rows = self.db.query("SELECT b.* FROM writing_books b JOIN writing_projects p ON p.project_uid=b.project_uid "
                             "WHERE b.book_uid=? AND p.story_uid=?", (book_uid, story_uid))
        if not rows:
            raise StorageError("book parent does not belong to this story")
        return dict(rows[0])

    def _next_order(self, table, column, value):
        return self.db.query("SELECT COALESCE(MAX(order_index),-1)+1 AS n FROM %s WHERE %s=?" %
                             (table, column), (value,))[0]["n"]

    def _get_writing_row(self, object_type, uid):
        if object_type == "project":
            table, col = "writing_projects", "project_uid"
        else:
            table, col = self._WRITING_TABLES[object_type]
        rows = self.db.query("SELECT * FROM %s WHERE %s=?" % (table, col), (uid,))
        if not rows:
            raise StorageError("created writing object could not be read back")
        return dict(rows[0])

    def get_scene_timeline(self, branch_uid, chapter_uid):
        """Return an ordered, branch-aware chapter timeline with authoring progress."""
        belongs = self.db.query(
            "SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid "
            "JOIN writing_projects p ON p.project_uid=b.project_uid "
            "JOIN branches br ON br.story_uid=p.story_uid WHERE br.branch_uid=? AND c.chapter_uid=? "
            "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc WHERE tc.branch_uid=? "
            "AND tc.object_type='chapter' AND tc.object_uid=c.chapter_uid AND tc.lifecycle_state='tombstoned')",
            (branch_uid, chapter_uid, branch_uid))
        if not belongs:
            raise StorageError("chapter does not belong to branch story")
        if self._branch_placements_enabled():
            rows = self.db.query(
                "SELECT s.*,pl.chapter_uid AS branch_chapter_uid,pl.sort_key AS branch_sort_key,"
                "COALESCE(st.status,s.status) AS branch_status,st.outline_text,st.metadata,st.accepted_draft_uid,"
                "(SELECT json_extract(sm.metadata,'$.scene_summary.text') "
                "FROM writing_object_state sm WHERE sm.branch_uid=? AND sm.object_type='scene' "
                "AND sm.object_uid=s.scene_uid AND sm.lifecycle_state='active') AS synopsis,"
                "(SELECT CASE WHEN sm2.metadata IS NOT NULL "
                "AND json_type(sm2.metadata,'$.scene_summary') IS NOT NULL "
                "AND (json_extract(sm2.metadata,'$.scene_summary.draft_uid') IS NULL "
                "OR st.accepted_draft_uid IS NULL "
                "OR json_extract(sm2.metadata,'$.scene_summary.draft_uid') IS NOT st.accepted_draft_uid) THEN 1 ELSE 0 END "
                "FROM writing_object_state sm2 WHERE sm2.branch_uid=? AND sm2.object_type='scene' "
                "AND sm2.object_uid=s.scene_uid AND sm2.lifecycle_state='active') AS summary_stale,"
                "(SELECT bt.content FROM writing_scene_beats bt WHERE bt.branch_uid=? AND bt.scene_uid=s.scene_uid "
                "AND bt.lifecycle_state='active' AND lower(bt.beat_type)='hook' "
                "ORDER BY bt.beat_order DESC,bt.beat_uid DESC LIMIT 1) AS hook,"
                "(SELECT COUNT(*) FROM writing_scene_notes n WHERE n.branch_uid=? AND n.scene_uid=s.scene_uid "
                "AND n.lifecycle_state='active') AS note_count,"
                "(SELECT COUNT(*) FROM writing_scene_beats bt WHERE bt.branch_uid=? AND bt.scene_uid=s.scene_uid "
                "AND bt.lifecycle_state='active') AS beat_count,"
                "(SELECT COUNT(*) FROM writing_scene_drafts d WHERE d.branch_uid=? AND d.scene_uid=s.scene_uid) AS draft_count "
                "FROM writing_scene_placements pl JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                "LEFT JOIN writing_object_state st ON st.branch_uid=? AND st.object_type='scene' "
                "AND st.object_uid=s.scene_uid AND st.lifecycle_state='active' "
                "WHERE pl.branch_uid=? AND pl.chapter_uid=? AND pl.visibility_state<>'tombstoned' "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc WHERE tc.branch_uid=? "
                "AND tc.object_type='chapter' AND tc.object_uid=pl.chapter_uid AND tc.lifecycle_state='tombstoned') "
                "ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid",
                (branch_uid,branch_uid,branch_uid,branch_uid,branch_uid,branch_uid,branch_uid,
                 branch_uid,chapter_uid,branch_uid))
        else:
            rows = self.db.query(
                "SELECT s.*,COALESCE(st.status,s.status) AS branch_status,st.outline_text,st.metadata,"
                "st.accepted_draft_uid,"
                # Phase 8.2 Corkboard: the accepted-text summary (synopsis) rides
                # along so a card needs no second round trip; `summary_stale`
                # mirrors build_writing_context freshness (summary draft_uid no
                # longer the pointer's accepted draft). Both stay honest when
                # there is no summary at all (synopsis NULL, stale 0).
                "(SELECT json_extract(sm.metadata,'$.scene_summary.text') "
                "FROM writing_object_state sm WHERE sm.branch_uid=? AND sm.object_type='scene' "
                "AND sm.object_uid=s.scene_uid AND sm.lifecycle_state='active') AS synopsis,"
                "(SELECT CASE WHEN sm2.metadata IS NOT NULL "
                "AND json_type(sm2.metadata,'$.scene_summary') IS NOT NULL "
                "AND (json_extract(sm2.metadata,'$.scene_summary.draft_uid') IS NULL "
                "OR st.accepted_draft_uid IS NULL "
                "OR json_extract(sm2.metadata,'$.scene_summary.draft_uid') "
                "IS NOT st.accepted_draft_uid) THEN 1 ELSE 0 END "
                "FROM writing_object_state sm2 WHERE sm2.branch_uid=? AND sm2.object_type='scene' "
                "AND sm2.object_uid=s.scene_uid AND sm2.lifecycle_state='active') AS summary_stale,"
                # Scene hook for the card: the LAST active authoring beat whose
                # type is 'hook' (case-insensitive), in beat order.
                "(SELECT bt.content FROM writing_scene_beats bt WHERE bt.branch_uid=? "
                "AND bt.scene_uid=s.scene_uid AND bt.lifecycle_state='active' "
                "AND lower(bt.beat_type)='hook' ORDER BY bt.beat_order DESC,bt.beat_uid DESC LIMIT 1) AS hook,"
                "(SELECT COUNT(*) FROM writing_scene_notes n WHERE n.branch_uid=? AND n.scene_uid=s.scene_uid "
                "AND n.lifecycle_state='active') AS note_count,"
                "(SELECT COUNT(*) FROM writing_scene_beats bt WHERE bt.branch_uid=? AND bt.scene_uid=s.scene_uid "
                "AND bt.lifecycle_state='active') AS beat_count,"
                "(SELECT COUNT(*) FROM writing_scene_drafts d WHERE d.branch_uid=? AND d.scene_uid=s.scene_uid) AS draft_count "
                "FROM writing_scenes s LEFT JOIN writing_object_state st ON st.branch_uid=? "
                "AND st.object_type='scene' AND st.object_uid=s.scene_uid AND st.lifecycle_state='active' "
                # Phase 7 slice 5: merged-away scenes leave this branch's timeline.
                "WHERE s.chapter_uid=? AND NOT EXISTS (SELECT 1 FROM writing_object_state ts "
                "WHERE ts.branch_uid=? AND ts.object_type='scene' AND ts.object_uid=s.scene_uid "
                "AND ts.lifecycle_state='tombstoned') "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc WHERE tc.branch_uid=? "
                "AND tc.object_type='chapter' AND tc.object_uid=s.chapter_uid AND tc.lifecycle_state='tombstoned') "
                "ORDER BY s.order_index,s.scene_uid",
                # 7 branch-uid placeholders (2 new Corkboard subqueries + hook +
                # note/beat/draft counts + join), then chapter and both tombstone guards
                # — 10 placeholders in total.
                (branch_uid, branch_uid, branch_uid, branch_uid, branch_uid, branch_uid, branch_uid, chapter_uid, branch_uid, branch_uid))
        scenes = []
        for position, row in enumerate(rows):
            item = dict(row)
            if "branch_chapter_uid" in item:
                item["chapter_uid"] = item.pop("branch_chapter_uid")
                item["sort_key"] = item.pop("branch_sort_key")
                item["order_index"] = position
                item["scene_number"] = position + 1
            try:
                metadata = json.loads(item.get("metadata") or "{}")
            except (TypeError, ValueError):
                metadata = {}
            block = metadata.get("continuity_review", {}) if isinstance(metadata, dict) else {}
            item["continuity_review"] = block if isinstance(block, dict) else {}
            item["summary_stale"] = bool(item.get("summary_stale"))
            item.pop("metadata", None)
            item.pop("outline_text", None)
            scenes.append(item)
        return {"chapter_uid": chapter_uid, "branch_uid": branch_uid,
                "scene_count": len(scenes), "scenes": scenes}

    def get_writing_target(self, branch_uid, object_type, object_uid):
        """Return a branch-authorized writing target, its accepted pointer, outline, notes and beats."""
        if object_type not in ("chapter", "scene"):
            raise StorageError("object_type must be chapter or scene")
        if not self._writing_object_belongs(branch_uid, object_type, object_uid):
            raise StorageError("writing object does not belong to branch story")
        table, key = (("writing_chapters", "chapter_uid") if object_type == "chapter"
                      else ("writing_scenes", "scene_uid"))
        rows = self.db.query("SELECT * FROM %s WHERE %s=?" % (table, key), (object_uid,))
        if not rows:
            raise StorageError("writing target not found")
        archived = self.db.query("SELECT 1 FROM writing_object_state WHERE branch_uid=? AND object_type=? "
                                 "AND object_uid=? AND lifecycle_state='tombstoned'",
                                 (branch_uid, object_type, object_uid))
        if archived:
            raise StorageError("writing target is archived in this branch")
        state = self.db.query("SELECT * FROM writing_object_state WHERE branch_uid=? AND object_type=? "
                              "AND object_uid=? AND lifecycle_state='active'",
                              (branch_uid, object_type, object_uid))
        result = {"object": dict(rows[0]), "state": dict(state[0]) if state else None,
                  "notes": [], "beats": []}
        if object_type == "scene" and self._branch_placements_enabled():
            from .placement_backfill import read_branch_placements
            placement = self._branch_scene_placement(branch_uid,object_uid)
            if placement["visibility_state"] == "tombstoned":
                raise StorageError("writing target is archived in this branch")
            ordered = read_branch_placements(
                self.db,branch_uid,placement["chapter_uid"],
                visibility=("active","inactive","archived"))
            position = next((i for i,row in enumerate(ordered)
                             if row["scene_uid"]==object_uid),None)
            if position is None:
                raise StorageError("scene placement is missing from its branch chapter")
            result["object"]["chapter_uid"] = placement["chapter_uid"]
            result["object"]["sort_key"] = placement["sort_key"]
            result["object"]["order_index"] = position
            result["object"]["scene_number"] = position + 1
        if object_type == "scene":
            result["notes"] = [dict(x) for x in self.db.query(
                "SELECT * FROM writing_scene_notes WHERE branch_uid=? AND scene_uid=? "
                "AND lifecycle_state='active' ORDER BY order_index,note_uid", (branch_uid, object_uid))]
            result["beats"] = [dict(x) for x in self.db.query(
                "SELECT * FROM writing_scene_beats WHERE branch_uid=? AND scene_uid=? "
                "AND lifecycle_state='active' ORDER BY beat_order,beat_uid", (branch_uid, object_uid))]
        return result

    def save_writing_outline(self, branch_uid, object_type, object_uid, outline_text, expected_version):
        if object_type not in ("chapter", "scene") or not isinstance(outline_text, str):
            raise StorageError("valid chapter/scene and outline text are required")
        if not self._writing_object_belongs(branch_uid, object_type, object_uid):
            raise StorageError("writing object does not belong to branch story")
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            self.db.exec("INSERT INTO writing_object_state "
                         "(branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
                         "VALUES (?,?,?,'drafting',?,'{}',?) ON CONFLICT(branch_uid,object_type,object_uid) "
                         "DO UPDATE SET outline_text=excluded.outline_text,updated_at=excluded.updated_at",
                         (branch_uid, object_type, object_uid, outline_text, now_ts()))
            # writing_object_state triggers bump version when tracked columns change.
            # If the UPSERT is a same-second no-op, the trigger does not fire; this
            # conditional bump matches only the pre-trigger version, so the total
            # delta is always exactly +1.
            self.db.exec("UPDATE branches SET state_version=state_version+1 "
                         "WHERE branch_uid=? AND state_version=?",
                         (branch_uid, expected_version))
            if self.get_state_version(branch_uid) != expected_version + 1:
                raise VersionConflict("branch state changed while saving outline")
            result = self.get_writing_target(branch_uid, object_type, object_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def save_writing_target_count(self, branch_uid, object_type, object_uid, targets, expected_version):
        """Persist optional word/character targets in existing object-state metadata.

        Values live in ``writing_object_state.metadata`` (no schema migration),
        so branch forks copy them with the rest of the row. ``None`` clears a
        target; keys outside the allowlist are rejected.
        """
        allowed = {"target_word_count", "target_char_count"}
        if object_type not in ("chapter", "scene") or not isinstance(targets, dict) \
                or not targets or set(targets) - allowed:
            raise StorageError("valid chapter/scene and target counts are required")
        for key, value in targets.items():
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 1000000:
                raise StorageError(key + " must be a positive integer or null")
        if not self._writing_object_belongs(branch_uid, object_type, object_uid):
            raise StorageError("writing object does not belong to branch story")
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            rows = self.db.query(
                "SELECT metadata FROM writing_object_state WHERE branch_uid=? AND object_type=? "
                "AND object_uid=? AND lifecycle_state='active'",
                (branch_uid, object_type, object_uid))
            metadata = {}
            if rows:
                try:
                    metadata = json.loads(rows[0]["metadata"] or "{}")
                except (TypeError, ValueError):
                    metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            for key, value in targets.items():
                if value is None:
                    metadata.pop(key, None)
                else:
                    metadata[key] = value
            self.db.exec(
                "INSERT INTO writing_object_state "
                "(branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
                "VALUES (?,?,?,'drafting','',?,?) "
                "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET "
                "metadata=excluded.metadata,updated_at=excluded.updated_at",
                (branch_uid, object_type, object_uid, json.dumps(metadata, ensure_ascii=False), now_ts()))
            # writing_object_state triggers bump version when tracked columns change.
            # If the UPSERT is a same-second no-op, the trigger does not fire; this
            # conditional bump matches only the pre-trigger version, so the total
            # delta is always exactly +1.
            self.db.exec("UPDATE branches SET state_version=state_version+1 "
                         "WHERE branch_uid=? AND state_version=?",
                         (branch_uid, expected_version))
            if self.get_state_version(branch_uid) != expected_version + 1:
                raise VersionConflict("branch state changed while saving target count")
            result = self.get_writing_target(branch_uid, object_type, object_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def _project_metadata_dict(self, metadata):
        if isinstance(metadata, dict):
            return dict(metadata)
        try:
            parsed = json.loads(metadata or "{}")
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

    @staticmethod
    def _quarantine_world_info_policy(world_info):
        """Strip imported claims of host authority before generic metadata storage."""
        if not isinstance(world_info, dict):
            return world_info
        book = dict(world_info)
        entries = book.get("entries")
        if not isinstance(entries, list):
            return book
        clean = []
        for raw in entries:
            if not isinstance(raw, dict):
                clean.append(raw)
                continue
            entry = dict(raw)
            extensions = entry.get("extensions")
            extensions = dict(extensions) if isinstance(extensions, dict) else {}
            if "source_policy" in entry:
                extensions["_untrusted_source_policy"] = entry.pop("source_policy")
            if "host_revision" in entry:
                extensions["_untrusted_host_revision"] = entry.pop("host_revision")
            entry["extensions"] = extensions
            clean.append(entry)
        book["entries"] = clean
        return book

    def resolve_world_info_pov_mapping(self, branch_uid, character_avatar):
        """Return an explicit branch-local avatar binding; never infer from display names."""
        if not isinstance(character_avatar, str) or not character_avatar.strip():
            return None
        rows = self.db.query(
            "SELECT p.metadata FROM branches b JOIN writing_projects p ON p.story_uid=b.story_uid "
            "WHERE b.branch_uid=?", (branch_uid,))
        if len(rows) != 1:
            return None
        metadata = self._project_metadata_dict(rows[0]["metadata"])
        registry = metadata.get("world_info_pov_mappings", {})
        if not isinstance(registry, dict):
            return None
        branch = registry.get(branch_uid, {})
        if not isinstance(branch, dict):
            return None
        item = branch.get(character_avatar)
        if (not isinstance(item, dict) or type(item.get("revision")) is not int
                or item["revision"] < 1 or not isinstance(item.get("pov_uid"), str)
                or not item["pov_uid"].strip()):
            return None
        return {"branch_uid": branch_uid, "character_avatar": character_avatar,
                "pov_uid": item["pov_uid"], "revision": item["revision"]}

    def set_world_info_pov_mapping(self, branch_uid, character_avatar, pov_uid, *,
                                   expected_version, expected_revision, reason, actor):
        """CAS update/revoke; the shared policy-registry lock is mandatory in every process."""
        import os
        registry_path = os.environ.get("NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH")
        if not registry_path:
            raise StorageError("NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH is required for World Info POV mutations")
        from .world_info_policy_lock import world_info_policy_writer_lock
        with world_info_policy_writer_lock(registry_path):
            return self._set_world_info_pov_mapping_unfenced(
                branch_uid, character_avatar, pov_uid,
                expected_version=expected_version, expected_revision=expected_revision,
                reason=reason, actor=actor)

    def _set_world_info_pov_mapping_unfenced(self, branch_uid, character_avatar, pov_uid, *,
                                             expected_version, expected_revision, reason, actor):
        """Internal CAS body. Call only through the public fenced method.

        Project metadata is story-shared, but registry keys are branch-local.
        This is a storage primitive, not proof of a valid Canon character or host identity.
        """
        from .common import VersionConflict
        if (not isinstance(branch_uid, str) or not branch_uid.strip()
                or not isinstance(character_avatar, str) or not character_avatar.strip()
                or len(character_avatar) > 512 or character_avatar != character_avatar.strip()
                or (pov_uid is not None and (not isinstance(pov_uid, str)
                    or not pov_uid.strip() or len(pov_uid) > 200 or pov_uid != pov_uid.strip()))
                or type(expected_version) is not int or expected_version < 0
                or type(expected_revision) is not int or expected_revision < 0
                or not isinstance(reason, str) or not reason.strip() or len(reason) > 1000
                or not isinstance(actor, str) or not actor.strip() or len(actor) > 200):
            raise ValueError("invalid World Info POV mapping input")
        if self.db.conn.in_transaction:
            raise StorageError("World Info POV mapping requires transaction ownership")
        self.db.begin()
        try:
            rows = self.db.query(
                "SELECT b.story_uid,p.project_uid,p.metadata FROM branches b "
                "JOIN writing_projects p ON p.story_uid=b.story_uid WHERE b.branch_uid=?",
                (branch_uid,))
            if len(rows) != 1:
                raise StorageError("unknown branch or ambiguous writing project")
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            metadata = self._project_metadata_dict(rows[0]["metadata"])
            registry = metadata.setdefault("world_info_pov_mappings", {})
            if not isinstance(registry, dict):
                raise StorageError("invalid World Info POV registry")
            branch = registry.setdefault(branch_uid, {})
            if not isinstance(branch, dict):
                raise StorageError("invalid branch POV registry")
            current = branch.get(character_avatar)
            if current is not None and (not isinstance(current, dict)
                    or type(current.get("revision")) is not int or current["revision"] < 1):
                raise StorageError("invalid World Info POV mapping revision")
            revision = current["revision"] if current is not None else 0
            if revision != expected_revision:
                raise VersionConflict("World Info POV mapping changed")
            if current is not None and current.get("pov_uid") == pov_uid:
                self.db.rollback()
                return {"revision": revision, "state_version": expected_version, "changed": False}
            if current is None and pov_uid is None:
                self.db.rollback()
                return {"revision": 0, "state_version": expected_version, "changed": False}
            revision += 1
            timestamp = now_ts()
            branch[character_avatar] = {"pov_uid": pov_uid, "revision": revision}
            audit = metadata.setdefault("world_info_pov_mapping_audit", [])
            if not isinstance(audit, list):
                raise StorageError("invalid World Info POV mapping audit")
            audit.append({"branch_uid": branch_uid, "character_avatar": character_avatar,
                          "previous_pov_uid": current.get("pov_uid") if current else None,
                          "pov_uid": pov_uid, "revision": revision, "actor": actor,
                          "reason": reason.strip(), "changed_at": timestamp})
            self.db.exec("UPDATE writing_projects SET metadata=?,updated_at=? WHERE project_uid=?",
                         (json.dumps(metadata, ensure_ascii=False), timestamp, rows[0]["project_uid"]))
            changed = self.db.exec(
                "UPDATE branches SET state_version=state_version+1 WHERE branch_uid=? AND state_version=?",
                (branch_uid, expected_version)).rowcount
            if changed != 1:
                raise VersionConflict("branch state changed")
            self.db.commit()
            return {"revision": revision, "state_version": expected_version + 1, "changed": True}
        except BaseException:
            self.db.rollback()
            raise

    def set_world_info_entry_policy(self, branch_uid, entry_uid, *,
                                    visibility=None, epistemic_role=None,
                                    known_by=None, expected_version,
                                    expected_revision, expected_source_hash,
                                    reason, actor="standalone_ui"):
        """Classify/unclassify one lorebook entry under branch + source CAS.

        Only this host-owned operation can mint a production policy envelope.
        Every classification change advances the entry host_revision. Clearing
        classification also advances it, fencing any previously issued envelope.
        """
        from .world_info import world_info_source_digest
        from .common import VersionConflict

        if (type(expected_version) is not int or expected_version < 0
                or type(expected_revision) is not int or expected_revision < 0):
            raise ValueError("invalid expected version or policy revision")
        if (not isinstance(reason, str) or not reason.strip() or len(reason) > 1000
                or not isinstance(actor, str) or not actor.strip()):
            raise ValueError("classification reason and actor are required")
        if (not isinstance(expected_source_hash, str) or len(expected_source_hash) != 64
                or any(c not in "0123456789abcdef" for c in expected_source_hash)):
            raise ValueError("expected source hash required")
        if visibility is None and epistemic_role is None:
            known_by = []
        else:
            if (visibility not in ("character", "author_only")
                    or epistemic_role not in ("unspecified", "world_fact",
                                              "character_belief", "rumor",
                                              "author_knowledge")):
                raise ValueError("invalid visibility or epistemic role")
            if ((visibility == "author_only") != (epistemic_role == "author_knowledge")):
                raise ValueError("author_only visibility requires author_knowledge and vice versa")
            if (not isinstance(known_by, list)
                    or any(not isinstance(x, str) or not x.strip() for x in known_by)
                    or len(set(known_by)) != len(known_by)):
                raise ValueError("known_by must be a unique string list")
            if epistemic_role in ("character_belief", "rumor") and not known_by:
                raise ValueError("character belief and rumor require known_by")
        if self.db.conn.in_transaction:
            raise StorageError("World Info policy write requires transaction ownership")
        branches = self.db.query("SELECT story_uid FROM branches WHERE branch_uid=?", (branch_uid,))
        if not branches:
            raise StorageError("unknown branch")
        story_uid = branches[0]["story_uid"]
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            projects = self.db.query(
                "SELECT project_uid,metadata FROM writing_projects WHERE story_uid=?",
                (story_uid,))
            if not projects:
                raise StorageError("this story has no writing project yet")
            metadata = self._project_metadata_dict(projects[0]["metadata"])
            book = metadata.get("world_info")
            if not isinstance(book, dict) or not isinstance(book.get("entries"), list):
                raise StorageError("no World Info lorebook is stored")
            entries = [dict(x) if isinstance(x, dict) else x for x in book["entries"]]
            matches = [i for i, entry in enumerate(entries)
                       if isinstance(entry, dict) and type(entry.get("uid")) is type(entry_uid)
                       and entry.get("uid") == entry_uid]
            if len(matches) != 1:
                raise StorageError("World Info entry is missing or ambiguous")
            index = matches[0]
            entry = entries[index]
            digest = world_info_source_digest(entry)
            if digest != expected_source_hash:
                raise VersionConflict("World Info entry content changed")
            current_policy = entry.get("source_policy")
            current_revision = (current_policy.get("policy_revision", 0)
                                if isinstance(current_policy, dict) else 0)
            if type(current_revision) is not int or current_revision < 0:
                current_revision = 0
            if current_revision != expected_revision:
                raise VersionConflict("World Info policy revision changed")
            current_host_revision = entry.get("host_revision", 0)
            if type(current_host_revision) is not int or current_host_revision < 0:
                current_host_revision = 0
            next_revision = max(current_host_revision, current_revision) + 1
            entry["host_revision"] = next_revision
            if visibility is None and epistemic_role is None:
                entry.pop("source_policy", None)
            else:
                entry["source_policy"] = {
                    "source_uid": entry_uid,
                    "source_hash": digest,
                    "policy_revision": next_revision,
                    "host_revision": str(next_revision),
                    "visibility": visibility,
                    "epistemic_role": epistemic_role,
                    "known_by": list(known_by),
                    "classified_by": actor,
                    "classification_reason": reason.strip(),
                }
            entries[index] = entry
            updated_book = dict(book, entries=entries)
            metadata["world_info"] = updated_book
            self.db.exec("UPDATE writing_projects SET metadata=?,updated_at=? WHERE project_uid=?",
                         (json.dumps(metadata, ensure_ascii=False), now_ts(),
                          projects[0]["project_uid"]))
            # Project metadata is story-shared. Fence every branch that can
            # resolve this lorebook, not only the branch used for the CAS request.
            changed = self.db.exec(
                "UPDATE branches SET state_version=state_version+1 WHERE story_uid=?",
                (story_uid,)).rowcount
            if changed < 1:
                raise VersionConflict("story branches changed while saving World Info policy")
            self.db.commit()
            return {"world_info": updated_book, "host_revision": next_revision,
                    "policy_revision": next_revision,
                    "state_version": self.get_state_version(branch_uid)}
        except BaseException:
            self.db.rollback()
            raise

    def update_project_metadata(self, branch_uid, fields, expected_version):
        """Merge whitelisted keys into writing_projects.metadata (story-shared).

        Branch version still gates the write (optimistic locking) even though
        the project row itself is shared across the story's branches.
        """
        allowed = {"output_lang", "author_voice_sample", "canon_extract_after_accept",
                   "canon_extract_ask_on_accept", "pinned_facts", "world_info",
                   "preset_uid", "preset_by_role", "narrative_style", "narrative_style_by_branch",
                   "module_style", "module_preferences", "continuity_filter_by_branch",
                   "agent_report_retention_days", "agent_report_retention_max",
                   "reveal_rules_by_branch"}
        if not isinstance(fields, dict) or not fields or set(fields) - allowed:
            raise StorageError("invalid project metadata update")
        for key, value in fields.items():
            if key in ("canon_extract_after_accept", "canon_extract_ask_on_accept"):
                if not isinstance(value, bool):
                    raise StorageError(key + " must be a boolean")
            elif key == "pinned_facts":
                if value is not None and not isinstance(value, list):
                    raise StorageError(key + " must be a list of fact keys or null")
                if isinstance(value, list):
                    for item in value:
                        if not isinstance(item, str) or not item.strip():
                            raise StorageError(key + " entries must be non-empty strings")
            elif key == "preset_uid":
                if value is not None and (not isinstance(value, str) or len(value) > 80):
                    raise StorageError(key + " must be text of at most 80 characters or null")
            elif key == "preset_by_role":
                if value is not None and (
                        not isinstance(value, dict)
                        or len(value) > 32
                        or any(not isinstance(k, str) or not k.strip()
                               or not isinstance(v, str) or len(v) > 80
                               for k, v in value.items())):
                    raise StorageError(key + " must map role ids to preset uids or null")
            elif key == "world_info":
                if value is not None and not isinstance(value, dict):
                    raise StorageError(key + " must be an object or null")
                if isinstance(value, dict):
                    entries = value.get("entries")
                    if not isinstance(entries, list):
                        raise StorageError(key + " entries must be a list")
                    for entry in entries:
                        if not isinstance(entry, dict) or "content" not in entry:
                            raise StorageError(key + " entries must be objects with content")
            elif key == "narrative_style":
                if value is not None and not isinstance(value, dict):
                    raise StorageError(key + " must be an object or null")
                if isinstance(value, dict):
                    allowed_ns = {"enabled", "style_id", "genre_id", "tone_id", "intensity", "dimensions", "custom_instruction"}
                    if set(value) - allowed_ns:
                        raise StorageError(key + " contains unsupported keys")
                    if "enabled" in value and not isinstance(value["enabled"], bool):
                        raise StorageError(key + ".enabled must be a boolean")
                    for s in ("style_id", "genre_id", "tone_id"):
                        sv = value.get(s)
                        if sv is not None and (not isinstance(sv, str) or len(sv) > 120):
                            raise StorageError(key + "." + s + " must be text or null")
                    ci = value.get("custom_instruction")
                    if ci is not None and (not isinstance(ci, str) or len(ci) > 1200):
                        raise StorageError(key + ".custom_instruction must be text of at most 1200 characters or null")
                    inten = value.get("intensity")
                    if inten is not None and (isinstance(inten, bool) or not isinstance(inten, int) or not 0 <= inten <= 100):
                        raise StorageError(key + ".intensity must be an integer from 0 to 100")
                    dims = value.get("dimensions")
                    if dims is not None:
                        if not isinstance(dims, dict) or len(dims) > 20:
                            raise StorageError(key + ".dimensions must be an object")
                        for dk, dv in dims.items():
                            if not isinstance(dk, str) or len(dk) > 80:
                                raise StorageError(key + ".dimensions keys must be short strings")
                            if isinstance(dv, bool) or not isinstance(dv, int) or not 0 <= dv <= 100:
                                raise StorageError(key + ".dimensions values must be integers from 0 to 100")
            elif key == "narrative_style_by_branch":
                if value is not None and not isinstance(value, dict):
                    raise StorageError(key + " must be an object or null")
                if isinstance(value, dict):
                    if len(value) > 200:
                        raise StorageError(key + " has too many entries")
                    for bk, bv in value.items():
                        if not isinstance(bk, str) or not bk.strip() or len(bk) > 120:
                            raise StorageError(key + " keys must be branch ids")
                        if bv is not None and not isinstance(bv, dict):
                            raise StorageError(key + " values must be objects or null")
                        if isinstance(bv, dict):
                            allowed_ns = {"enabled", "style_id", "genre_id", "tone_id", "intensity", "dimensions", "custom_instruction"}
                            if set(bv) - allowed_ns:
                                raise StorageError(key + " entry contains unsupported keys")
                            if "enabled" in bv and not isinstance(bv["enabled"], bool):
                                raise StorageError(key + " entry.enabled must be a boolean")
                            inten = bv.get("intensity")
                            if inten is not None and (isinstance(inten, bool) or not isinstance(inten, int) or not 0 <= inten <= 100):
                                raise StorageError(key + " entry.intensity must be an integer from 0 to 100")
                            ci = bv.get("custom_instruction")
                            if ci is not None and (not isinstance(ci, str) or len(ci) > 1200):
                                raise StorageError(key + " entry.custom_instruction must be text of at most 1200 characters or null")
            elif key in ("agent_report_retention_days", "agent_report_retention_max"):
                if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                    raise StorageError(key + " must be an integer or null")
                if isinstance(value, int):
                    upper = 3650 if key.endswith("_days") else 10000
                    if value < 0 or value > upper:
                        raise StorageError(key + " is out of range")
            elif key == "continuity_filter_by_branch":
                if value is not None and not isinstance(value, dict):
                    raise StorageError(key + " must be an object or null")
                if isinstance(value, dict):
                    if len(value) > 200:
                        raise StorageError(key + " has too many entries")
                    for bk, bv in value.items():
                        if not isinstance(bk, str) or not bk.strip() or len(bk) > 120:
                            raise StorageError(key + " keys must be branch ids")
                        if bv is not None and not isinstance(bv, dict):
                            raise StorageError(key + " values must be objects or null")
                        if isinstance(bv, dict):
                            allowed_cf = {"blocked_uids", "blocked_actors", "enabled_sections", "pinned_uids"}
                            if set(bv) - allowed_cf:
                                raise StorageError(key + " entry contains unsupported keys")
                            for list_key in ("blocked_uids", "blocked_actors", "pinned_uids"):
                                lv = bv.get(list_key)
                                if lv is not None:
                                    if not isinstance(lv, list) or any(not isinstance(x, str) or len(x) > 200 for x in lv):
                                        raise StorageError(key + " entry." + list_key + " must be a list of strings")
                            es = bv.get("enabled_sections")
                            if es is not None:
                                if not isinstance(es, list) or any(x not in ("facts", "events", "locations") for x in es):
                                    raise StorageError(key + " entry.enabled_sections has invalid values")
            elif key == "module_style":
                _known_styles = {"novel", "descriptive", "co_writer", "rp", "analysis", "revision"}
                if value is not None and (not isinstance(value, str) or value not in _known_styles):
                    raise StorageError(key + " must be a known module style or null")
            elif key == "module_preferences":
                _known_modules = {"context_inspector", "continuity", "timeline", "mentions", "plot_threads",
                                  "character_arcs", "voice", "pacing", "travel", "lexicon", "graph_analysis"}
                if value is not None and not isinstance(value, dict):
                    raise StorageError(key + " must be an object or null")
                if isinstance(value, dict):
                    if len(value) > 40:
                        raise StorageError(key + " has too many entries")
                    for mk, mv in value.items():
                        if not isinstance(mk, str) or mk not in _known_modules:
                            raise StorageError(key + " keys must be known module ids")
                        if type(mv) is not bool:
                            raise StorageError(key + " values must be booleans")
            elif key == "reveal_rules_by_branch":
                if value is not None and not isinstance(value, dict):
                    raise StorageError(key + " must be an object or null")
                if isinstance(value, dict):
                    if len(value) > 200:
                        raise StorageError(key + " has too many branches")
                    from .reveal_conditions import validate_reveal_rule, RevealConditionValidationError
                    for bk, bv in value.items():
                        if not isinstance(bk, str) or not bk.strip() or len(bk) > 120:
                            raise StorageError(key + " keys must be branch ids")
                        if bv is None:
                            continue
                        if not isinstance(bv, dict):
                            raise StorageError(key + " values must be objects or null")
                        if len(bv) > 1000:
                            raise StorageError(key + " has too many rules for one branch")
                        for rid, rule in bv.items():
                            if not isinstance(rid, str) or not rid.strip() or len(rid) > 200:
                                raise StorageError(key + " record ids must be non-empty strings")
                            if rule is None:
                                continue
                            try:
                                validate_reveal_rule(rule)
                            except RevealConditionValidationError as exc:
                                raise StorageError(f"{key} rule for {rid} is invalid: {exc}") from exc
            elif value is not None and not isinstance(value, str):
                raise StorageError(key + " must be text or null")
        branches = self.db.query("SELECT story_uid FROM branches WHERE branch_uid=?", (branch_uid,))
        if not branches:
            raise StorageError("unknown branch")
        story_uid = branches[0]["story_uid"]
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            projects = self.db.query(
                "SELECT project_uid,metadata FROM writing_projects WHERE story_uid=?", (story_uid,))
            if not projects:
                raise StorageError("this story has no writing project yet")
            metadata = self._project_metadata_dict(projects[0]["metadata"])
            for key, value in fields.items():
                if key == "world_info" and value is not None:
                    value = self._quarantine_world_info_policy(value)
                if value is None:
                    metadata.pop(key, None)
                elif isinstance(value, str) and not value.strip():
                    metadata.pop(key, None)
                else:
                    metadata[key] = value
            self.db.exec("UPDATE writing_projects SET metadata=?,updated_at=? WHERE project_uid=?",
                         (json.dumps(metadata, ensure_ascii=False), now_ts(),
                          projects[0]["project_uid"]))
            # writing_projects.metadata is shared by every branch in the story.
            # A successful project metadata mutation must invalidate every branch scope.
            changed = self.db.exec(
                "UPDATE branches SET state_version=state_version+1 WHERE story_uid=?",
                (story_uid,)).rowcount
            if changed < 1:
                raise VersionConflict("story branches changed while saving project metadata")
            result = self.get_writing_hierarchy(branch_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def resolve_canon_extract_after_accept(self, branch_uid):
        """Author opt-in for post-Accept Canon Extract (default: off).

        Mirrors resolve_output_lang(): project metadata via
        get_writing_hierarchy(); any failure reads as disabled.
        """
        try:
            hierarchy = self.get_writing_hierarchy(branch_uid) or {}
        except Exception:
            return False
        project = hierarchy.get("project") or {}
        if not isinstance(project, dict):
            return False
        metadata = self._project_metadata_dict(project.get("metadata"))
        return metadata.get("canon_extract_after_accept") is True

    def resolve_pinned_facts(self, branch_uid):
        """Author-pinned ledger fact keys (``type:id:field``), deduped, order kept.

        Storage is the story-shared project ``metadata`` (no schema migration);
        the write still passes branch ``expected_version``. An empty/invalid
        value resolves to ``[]`` — pinning only ever *adds* never-drop
        protection, it never removes the built-in ``NEVER_DROP`` set.
        """
        try:
            hierarchy = self.get_writing_hierarchy(branch_uid) or {}
        except Exception:
            return []
        project = hierarchy.get("project") or {}
        if not isinstance(project, dict):
            return []
        metadata = self._project_metadata_dict(project.get("metadata"))
        raw = metadata.get("pinned_facts")
        if not isinstance(raw, list):
            return []
        seen, out = set(), []
        for item in raw:
            if isinstance(item, str) and item.strip() and item not in seen:
                seen.add(item)
                out.append(item)
        return out

    @staticmethod
    def _metadata_dict(raw):
        if isinstance(raw, dict):
            return dict(raw)
        try:
            parsed = json.loads(raw or "{}")
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def world_info_turn_snapshot(self, branch_uid):
        """Derive a canonical accepted-turn descriptor from branch messages.

        The identity uses the accepted message/swipe/revision triple plus the
        ordinal in branch order. It is stable across regeneration of the same
        accepted turn and changes on swipe/edit/branch forks.
        """
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            return None
        rows = self.db.query(
            "SELECT message_uid, current_swipe_uid, current_revision FROM messages "
            "WHERE branch_uid=? ORDER BY rowid", (branch_uid,))
        if not rows:
            return None
        ordinal = len(rows) - 1
        last = rows[-1]
        identity = "%s:%s:%s:%s:%d" % (
            branch_uid, last["message_uid"], last["current_swipe_uid"] or "",
            last["current_revision"], ordinal)
        return {"identity": identity, "ordinal": ordinal, "history": {}}

    def resolve_world_info(self, branch_uid):
        """Normalized SillyTavern lorebook from project metadata, or ``None``.

        Storage is the story-shared project ``metadata.world_info`` (no schema
        migration); the value is the normalized form produced by
        ``novelforge_runtime.worldinfo.normalize_world_info``. World Info is an
        external exchange layer *below* Canon: it never overrides ledger/Canon
        facts, it only adds context when its keys match the scan text.
        """
        try:
            hierarchy = self.get_writing_hierarchy(branch_uid) or {}
        except Exception:
            return None
        project = hierarchy.get("project") or {}
        if not isinstance(project, dict):
            return None
        metadata = self._project_metadata_dict(project.get("metadata"))
        world_info = metadata.get("world_info")
        if not isinstance(world_info, dict):
            return None
        entries = world_info.get("entries")
        if not isinstance(entries, list):
            return None
        return world_info

    def resolve_author_note(self, branch_uid, object_type, object_uid):
        """Author's Note (ST-style standing instruction) for one writing object.

        Stored in ``writing_object_state.metadata.author_note`` as
        ``{text, depth, role}`` (no schema migration). Returns ``None`` when
        unset/empty; invalid shapes resolve to ``None`` rather than raising,
        because context building must never fail on a malformed note.
        """
        if object_type not in ("chapter", "scene") or not object_uid:
            return None
        try:
            rows = self.db.query(
                "SELECT metadata FROM writing_object_state WHERE branch_uid=? "
                "AND object_type=? AND object_uid=? AND lifecycle_state='active'",
                (branch_uid, object_type, object_uid))
        except Exception:
            return None
        if not rows:
            return None
        metadata = self._metadata_dict(rows[0]["metadata"])
        note = metadata.get("author_note")
        if not isinstance(note, dict):
            return None
        text = note.get("text")
        if not isinstance(text, str) or not text.strip():
            return None
        depth = note.get("depth")
        if isinstance(depth, bool) or not isinstance(depth, int) or not 0 <= depth <= 4:
            depth = 4
        role = note.get("role")
        if role not in ("system", "user"):
            role = "system"
        return {"text": text.strip(), "depth": depth, "role": role}

    def save_author_note(self, branch_uid, object_type, object_uid, note, expected_version):
        """Persist the Author's Note in existing object-state metadata.

        Mirrors ``save_writing_target_count``: metadata lives in
        ``writing_object_state.metadata`` so branch forks copy it, the branch
        ``state_version`` advances exactly once, and ``None`` clears the note.
        """
        if object_type not in ("chapter", "scene"):
            raise StorageError("valid chapter/scene is required")
        if note is not None:
            if not isinstance(note, dict):
                raise StorageError("author note must be an object or null")
            text = note.get("text")
            if not isinstance(text, str) or not text.strip():
                raise StorageError("author note text must not be empty")
            if len(text) > 4000:
                raise StorageError("author note text exceeds 4000 characters")
            depth = note.get("depth", 4)
            if isinstance(depth, bool) or not isinstance(depth, int) or not 0 <= depth <= 4:
                raise StorageError("author note depth must be an integer from 0 to 4")
            role = note.get("role", "system")
            if role not in ("system", "user"):
                raise StorageError("author note role must be system or user")
            note = {"text": text.strip(), "depth": depth, "role": role}
        if not self._writing_object_belongs(branch_uid, object_type, object_uid):
            raise StorageError("writing object does not belong to branch story")
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            rows = self.db.query(
                "SELECT metadata FROM writing_object_state WHERE branch_uid=? AND object_type=? "
                "AND object_uid=? AND lifecycle_state='active'",
                (branch_uid, object_type, object_uid))
            metadata = self._metadata_dict(rows[0]["metadata"]) if rows else {}
            if note is None:
                metadata.pop("author_note", None)
            else:
                metadata["author_note"] = note
            self.db.exec(
                "INSERT INTO writing_object_state "
                "(branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
                "VALUES (?,?,?,'drafting','',?,?) "
                "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET "
                "metadata=excluded.metadata,updated_at=excluded.updated_at",
                (branch_uid, object_type, object_uid, json.dumps(metadata, ensure_ascii=False), now_ts()))
            # The writing_object_state upsert bumps branches.state_version via
            # trigger, so verify the +1 delta instead of UPDATE…WHERE version=
            # (mirrors save_writing_target_count).
            if self.get_state_version(branch_uid) != expected_version + 1:
                raise VersionConflict("branch state changed while saving author note")
            result = self.get_writing_target(branch_uid, object_type, object_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    _SUMMARY_ROLES = ("planner", "line_editor")
    _SUMMARY_MAX_LEN = 12000

    @classmethod
    def _summary_key(cls, object_type):
        return "scene_summary" if object_type == "scene" else "chapter_summary"

    def _summary_accepted_draft(self, branch_uid, object_type, object_uid):
        """(draft_uid, content, content_hash) of the accepted draft, or None.

        Named distinctly from ``AnalyticsMixin._accepted_draft`` (which
        returns accepted content only) to avoid shadowing it in the Adapter MRO.
        """
        table, key = self._draft_table(object_type)
        rows = self.db.query(
            "SELECT accepted_draft_uid FROM writing_object_state WHERE branch_uid=? "
            "AND object_type=? AND object_uid=? AND lifecycle_state='active'",
            (branch_uid, object_type, object_uid))
        if not rows or not rows[0]["accepted_draft_uid"]:
            return None
        accepted_uid = rows[0]["accepted_draft_uid"]
        draft_rows = self.db.query(
            "SELECT draft_uid,content,content_hash,status FROM %s WHERE branch_uid=? "
            "AND %s=? AND draft_uid=?" % (table, key),
            (branch_uid, object_uid, accepted_uid))
        if not draft_rows or draft_rows[0]["status"] != "accepted":
            return None
        draft = dict(draft_rows[0])
        if hashlib.sha256(draft["content"].encode("utf-8")).hexdigest() != draft["content_hash"]:
            return None
        return draft["draft_uid"], draft["content"], draft["content_hash"]

    def resolve_summary(self, branch_uid, object_type, object_uid):
        """Hierarchical accepted-text summary for a chapter/scene, or ``None``.

        Stored in ``writing_object_state.metadata.scene_summary`` /
        ``chapter_summary`` as ``{text, draft_uid, content_hash, role,
        created_at}`` (no schema migration). Invalid shapes resolve to
        ``None`` rather than raising — context building must never fail on a
        malformed summary. Freshness against the accepted draft is the
        caller's job (see ``build_writing_context``: a stale summary falls
        back to the ordinary scene-window/budget truncation).
        """
        if object_type not in ("chapter", "scene") or not object_uid:
            return None
        try:
            rows = self.db.query(
                "SELECT metadata FROM writing_object_state WHERE branch_uid=? "
                "AND object_type=? AND object_uid=? AND lifecycle_state='active'",
                (branch_uid, object_type, object_uid))
        except Exception:
            return None
        if not rows:
            return None
        metadata = self._metadata_dict(rows[0]["metadata"])
        summary = metadata.get(self._summary_key(object_type))
        if not isinstance(summary, dict):
            return None
        text = summary.get("text")
        if not isinstance(text, str) or not text.strip():
            return None
        draft_uid = summary.get("draft_uid")
        content_hash = summary.get("content_hash")
        if not isinstance(draft_uid, str) or not draft_uid.strip():
            return None
        if not isinstance(content_hash, str) or not content_hash.strip():
            return None
        role = summary.get("role")
        if role not in self._SUMMARY_ROLES:
            role = "planner"
        summary_reason = summary.get("summary_reason")
        if not isinstance(summary_reason, str):
            summary_reason = ""
        created_at = summary.get("created_at")
        if isinstance(created_at, bool) or not isinstance(created_at, int):
            created_at = 0
        return {"text": text.strip(), "draft_uid": draft_uid.strip(),
                "content_hash": content_hash.strip(), "role": role,
                "created_at": created_at, "summary_reason": summary_reason.strip()}

    def save_summary(self, branch_uid, object_type, object_uid, summary,
                     expected_version, reason=""):
        """Persist (or clear, with ``None``) the hierarchical summary.

        Mirrors ``save_author_note``: metadata lives in
        ``writing_object_state.metadata`` so forks copy it and the branch
        ``state_version`` advances exactly once. The accepted draft is
        resolved server-side — the client-supplied ``content_hash`` is never
        trusted, and a summary whose ``draft_uid`` is not the object's
        current accepted draft is rejected, so a summary can never point at
        unaccepted or superseded text. ``reason`` is required and stored in
        the summary metadata itself (``summary_reason``): ``writing_audit``
        is append-only with a CHECK-closed action set for draft lifecycle
        events, and this slice deliberately avoids a schema migration.
        """
        if object_type not in ("chapter", "scene"):
            raise StorageError("valid chapter/scene is required")
        if not isinstance(reason, str) or not reason.strip():
            raise StorageError("summary save requires an audit reason")
        if not self._writing_object_belongs(branch_uid, object_type, object_uid):
            raise StorageError("writing object does not belong to branch story")
        key = self._summary_key(object_type)
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            rows = self.db.query(
                "SELECT metadata FROM writing_object_state WHERE branch_uid=? AND object_type=? "
                "AND object_uid=? AND lifecycle_state='active'",
                (branch_uid, object_type, object_uid))
            metadata = self._metadata_dict(rows[0]["metadata"]) if rows else {}
            accepted = self._summary_accepted_draft(branch_uid, object_type, object_uid)
            if summary is None:
                if accepted is None:
                    raise StorageError("no accepted draft to clear a summary for")
                metadata.pop(key, None)
            else:
                if not isinstance(summary, dict):
                    raise StorageError("summary must be an object or null")
                if set(summary) - {"text", "draft_uid", "role"}:
                    raise StorageError("summary contains unsupported keys")
                text = summary.get("text")
                if not isinstance(text, str) or not text.strip():
                    raise StorageError("summary text must not be empty")
                if len(text) > self._SUMMARY_MAX_LEN:
                    raise StorageError("summary text exceeds %d characters" % self._SUMMARY_MAX_LEN)
                role = summary.get("role", "planner")
                if role not in self._SUMMARY_ROLES:
                    raise StorageError("summary role must be planner or line_editor")
                if accepted is None:
                    raise StorageError("summary requires an accepted draft for this object")
                draft_uid, _content, content_hash = accepted
                if summary.get("draft_uid") != draft_uid:
                    raise StorageError("summary draft_uid is not the accepted draft")
                metadata[key] = {"text": text.strip(), "draft_uid": draft_uid,
                                 "content_hash": content_hash, "role": role,
                                 "created_at": now_ts(),
                                 "summary_reason": reason.strip()}
            self.db.exec(
                "INSERT INTO writing_object_state "
                "(branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
                "VALUES (?,?,?,'drafting','',?,?) "
                "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET "
                "metadata=excluded.metadata,updated_at=excluded.updated_at",
                (branch_uid, object_type, object_uid, json.dumps(metadata, ensure_ascii=False), now_ts()))
            # The writing_object_state upsert bumps branches.state_version via
            # trigger, so verify the +1 delta (mirrors save_author_note).
            if self.get_state_version(branch_uid) != expected_version + 1:
                raise VersionConflict("branch state changed while saving summary")
            result = self.get_writing_target(branch_uid, object_type, object_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def get_character_arc(self, branch_uid, character_uid):
        """Read one branch-local Character Arc by stable continuity/POV UID."""
        if not isinstance(character_uid, str) or not character_uid.strip() or len(character_uid.strip()) > 200:
            raise StorageError("character_uid must be non-empty text up to 200 characters")
        branches = self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,))
        if not branches:
            raise StorageError("unknown branch")
        rows = self.db.query(
            "SELECT * FROM writing_character_arcs WHERE branch_uid=? AND character_uid=? "
            "AND lifecycle_state='active'", (branch_uid, character_uid.strip()))
        if rows:
            return dict(rows[0])
        return {"branch_uid": branch_uid, "character_uid": character_uid.strip(),
                "ghost": "", "lie": "", "truth": "", "want": "", "need": "",
                "scope": "mutable", "provenance": "author", "version": 0,
                "lifecycle_state": "active", "created_at": None, "updated_at": None}

    def save_character_arc(self, branch_uid, character_uid, arc, expected_version):
        """Save authoring-only Ghost/Lie/Truth/Want/Need data in the current branch."""
        if not isinstance(character_uid, str) or not character_uid.strip() or len(character_uid.strip()) > 200:
            raise StorageError("character_uid must be non-empty text up to 200 characters")
        if not isinstance(arc, dict) or set(arc) - {"ghost", "lie", "truth", "want", "need"}:
            raise StorageError("character arc must contain only ghost, lie, truth, want and need")
        clean, total = {}, 0
        for key in ("ghost", "lie", "truth", "want", "need"):
            value = arc.get(key, "")
            if value is None:
                value = ""
            if not isinstance(value, str):
                raise StorageError("character arc " + key + " must be text")
            value = value.strip()
            if len(value) > 3000:
                raise StorageError("character arc " + key + " exceeds 3000 characters")
            total += len(value)
            clean[key] = value
        if total > 10000:
            raise StorageError("character arc exceeds 10000 characters")
        if isinstance(expected_version, bool) or not isinstance(expected_version, int) or expected_version < 0:
            raise StorageError("expected_version must be a non-negative integer")
        character_uid = character_uid.strip()
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            current = self.get_character_arc(branch_uid, character_uid)
            now = now_ts()
            if current["version"] == 0:
                self.db.exec(
                    "INSERT INTO writing_character_arcs "
                    "(branch_uid,character_uid,ghost,lie,truth,want,need,scope,provenance,version,lifecycle_state,created_at,updated_at) "
                    "VALUES (?,?,?,?,?,?,?,'mutable','author',1,'active',?,?)",
                    (branch_uid, character_uid, clean["ghost"], clean["lie"], clean["truth"],
                     clean["want"], clean["need"], now, now))
            else:
                self.db.exec(
                    "UPDATE writing_character_arcs SET ghost=?,lie=?,truth=?,want=?,need=?,"
                    "version=version+1,updated_at=? WHERE branch_uid=? AND character_uid=? "
                    "AND version=? AND lifecycle_state='active'",
                    (clean["ghost"], clean["lie"], clean["truth"], clean["want"], clean["need"],
                     now, branch_uid, character_uid, current["version"]))
            if self.db.exec("UPDATE branches SET state_version=state_version+1 "
                            "WHERE branch_uid=? AND state_version=?", (branch_uid, expected_version)).rowcount != 1:
                raise VersionConflict("branch state changed while saving Character Arc")
            result = self.get_character_arc(branch_uid, character_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def save_scene_structure(self, branch_uid, scene_uid, structure, expected_version):
        """Save Scene/Sequel + Value Shift planning data in branch-scoped state metadata.

        This is authoring scaffolding only: it never changes accepted prose,
        Canon, ledger facts, or the scene's lifecycle state.
        """
        if not self._writing_object_belongs(branch_uid, "scene", scene_uid):
            raise StorageError("scene does not belong to branch story")
        allowed = {
            "scene": {"goal", "conflict", "disaster"},
            "sequel": {"reaction", "dilemma", "decision"},
            "value_shift": {"from_value", "to_value", "direction", "rationale"},
        }
        if structure is not None:
            allowed_root = set(allowed) | {"pattern"}
            if not isinstance(structure, dict) or set(structure) - allowed_root:
                raise StorageError("scene structure must contain only pattern, scene, sequel and value_shift")
            normalized = {}
            pattern = structure.get("pattern")
            if pattern is not None:
                if not isinstance(pattern, str) or pattern not in ("scene", "sequel"):
                    raise StorageError("scene structure pattern must be scene or sequel")
                normalized["pattern"] = pattern
            total = 0
            for section, fields in allowed.items():
                raw = structure.get(section, {})
                if not isinstance(raw, dict) or set(raw) - fields:
                    raise StorageError(section + " contains unsupported fields")
                clean = {}
                for key, value in raw.items():
                    if value is None:
                        value = ""
                    if not isinstance(value, str):
                        raise StorageError(section + "." + key + " must be text")
                    value = value.strip()
                    if len(value) > 2000:
                        raise StorageError(section + "." + key + " exceeds 2000 characters")
                    if section == "value_shift" and key == "direction" and value not in (
                            "", "positive", "negative", "ambivalent", "neutral"):
                        raise StorageError("value_shift.direction must be positive, negative, ambivalent or neutral")
                    total += len(value)
                    if value:
                        clean[key] = value
                if clean:
                    normalized[section] = clean
            if total > 8000:
                raise StorageError("scene structure exceeds 8000 characters")
            structure = normalized or None
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            rows = self.db.query(
                "SELECT metadata FROM writing_object_state WHERE branch_uid=? "
                "AND object_type='scene' AND object_uid=? AND lifecycle_state='active'",
                (branch_uid, scene_uid))
            metadata = self._metadata_dict(rows[0]["metadata"]) if rows else {}
            if structure is None:
                metadata.pop("scene_structure", None)
            else:
                metadata["scene_structure"] = structure
            self.db.exec(
                "INSERT INTO writing_object_state "
                "(branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
                "VALUES (?, 'scene', ?, 'drafting', '', ?, ?) "
                "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET "
                "metadata=excluded.metadata,updated_at=excluded.updated_at",
                (branch_uid, scene_uid, json.dumps(metadata, ensure_ascii=False), now_ts()))
            # writing_object_state triggers bump version when tracked columns change.
            # If the UPSERT is a same-second no-op, the trigger does not fire; this
            # conditional bump matches only the pre-trigger version, so the total
            # delta is always exactly +1.
            self.db.exec("UPDATE branches SET state_version=state_version+1 "
                         "WHERE branch_uid=? AND state_version=?",
                         (branch_uid, expected_version))
            if self.get_state_version(branch_uid) != expected_version + 1:
                raise VersionConflict("branch state changed while saving scene structure")
            result = self.get_writing_target(branch_uid, "scene", scene_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def update_writing_metadata(self, branch_uid, object_type, object_uid, fields, expected_version):
        allowed = ({"title", "pov_uid", "story_time_start", "story_time_end"}
                   if object_type == "chapter" else
                   {"title", "pov_uid", "location_uid", "story_time_anchor"})
        if object_type not in ("chapter", "scene") or not isinstance(fields, dict):
            raise StorageError("invalid writing metadata update")
        changes = {k: v for k, v in fields.items() if k in allowed}
        if not changes or any(v is not None and not isinstance(v, str) for v in changes.values()):
            raise StorageError("no valid metadata fields supplied")
        if "title" in changes and (not changes["title"] or not changes["title"].strip()):
            raise StorageError("title must not be empty")
        if not self._writing_object_belongs(branch_uid, object_type, object_uid):
            raise StorageError("writing object does not belong to branch story")
        table, key = (("writing_chapters", "chapter_uid") if object_type == "chapter"
                      else ("writing_scenes", "scene_uid"))
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            assignments = ",".join(k + "=?" for k in changes)
            values = [v.strip() if isinstance(v, str) else None for v in changes.values()]
            values.extend([now_ts(), object_uid])
            self.db.exec("UPDATE %s SET %s,updated_at=? WHERE %s=?" % (table, assignments, key), tuple(values))
            if self.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid=? AND state_version=?",
                            (branch_uid, expected_version)).rowcount != 1:
                raise VersionConflict("branch state changed while saving metadata")
            result = self.get_writing_target(branch_uid, object_type, object_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def update_writing_narrative_style(self, branch_uid, object_type, object_uid, narrative_style, expected_version):
        """Merge/clear narrative_style in scene/chapter metadata (CAS by branch version)."""
        if object_type not in ("chapter", "scene"):
            raise StorageError("narrative_style scope must be chapter or scene")
        if not self._writing_object_belongs(branch_uid, object_type, object_uid):
            raise StorageError("writing object does not belong to branch story")
        if narrative_style is not None and not isinstance(narrative_style, dict):
            raise StorageError("narrative_style must be an object or null")
        if isinstance(narrative_style, dict):
            allowed_ns = {"enabled", "style_id", "genre_id", "tone_id", "intensity", "dimensions", "custom_instruction"}
            if set(narrative_style) - allowed_ns:
                raise StorageError("narrative_style contains unsupported keys")
            if "enabled" in narrative_style and not isinstance(narrative_style["enabled"], bool):
                raise StorageError("narrative_style.enabled must be a boolean")
            for s in ("style_id", "genre_id", "tone_id"):
                sv = narrative_style.get(s)
                if sv is not None and (not isinstance(sv, str) or len(sv) > 120):
                    raise StorageError("narrative_style." + s + " must be text or null")
            ci = narrative_style.get("custom_instruction")
            if ci is not None and (not isinstance(ci, str) or len(ci) > 1200):
                raise StorageError("narrative_style.custom_instruction must be text of at most 1200 characters or null")
            inten = narrative_style.get("intensity")
            if inten is not None and (isinstance(inten, bool) or not isinstance(inten, int) or not 0 <= inten <= 100):
                raise StorageError("narrative_style.intensity must be an integer from 0 to 100")
            dims = narrative_style.get("dimensions")
            if dims is not None:
                if not isinstance(dims, dict) or len(dims) > 20:
                    raise StorageError("narrative_style.dimensions must be an object")
                for dk, dv in dims.items():
                    if not isinstance(dk, str) or len(dk) > 80:
                        raise StorageError("narrative_style.dimensions keys must be short strings")
                    if isinstance(dv, bool) or not isinstance(dv, int) or not 0 <= dv <= 100:
                        raise StorageError("narrative_style.dimensions values must be integers from 0 to 100")
        table, key = (("writing_chapters", "chapter_uid") if object_type == "chapter"
                      else ("writing_scenes", "scene_uid"))
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            rows = self.db.query("SELECT metadata FROM %s WHERE %s=?" % (table, key), (object_uid,))
            if not rows:
                raise StorageError("writing object not found")
            try:
                metadata = json.loads(rows[0]["metadata"] or "{}")
            except Exception:
                metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            if narrative_style is None:
                metadata.pop("narrative_style", None)
            else:
                metadata["narrative_style"] = narrative_style
            self.db.exec("UPDATE %s SET metadata=?,updated_at=? WHERE %s=?" % (table, key),
                         (json.dumps(metadata, ensure_ascii=False), now_ts(), object_uid))
            if self.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid=? AND state_version=?",
                            (branch_uid, expected_version)).rowcount != 1:
                raise VersionConflict("branch state changed while saving narrative style")
            result = self.get_writing_target(branch_uid, object_type, object_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def update_writing_continuity_filter(self, branch_uid, object_type, object_uid, continuity_filter, expected_version):
        """Merge/clear continuity_filter in scene/chapter metadata (CAS by branch version)."""
        if object_type not in ("chapter", "scene"):
            raise StorageError("continuity_filter scope must be chapter or scene")
        if not self._writing_object_belongs(branch_uid, object_type, object_uid):
            raise StorageError("writing object does not belong to branch story")
        if continuity_filter is not None and not isinstance(continuity_filter, dict):
            raise StorageError("continuity_filter must be an object or null")
        if isinstance(continuity_filter, dict):
            allowed_cf = {"blocked_uids", "blocked_actors", "enabled_sections", "pinned_uids"}
            if set(continuity_filter) - allowed_cf:
                raise StorageError("continuity_filter contains unsupported keys")
            for list_key in ("blocked_uids", "blocked_actors", "pinned_uids"):
                lv = continuity_filter.get(list_key)
                if lv is not None and (not isinstance(lv, list) or any(not isinstance(x, str) or len(x) > 200 for x in lv)):
                    raise StorageError("continuity_filter." + list_key + " must be a list of strings")
            es = continuity_filter.get("enabled_sections")
            if es is not None and (not isinstance(es, list) or any(x not in ("facts", "events", "locations") for x in es)):
                raise StorageError("continuity_filter.enabled_sections has invalid values")
        table, key = (("writing_chapters", "chapter_uid") if object_type == "chapter"
                      else ("writing_scenes", "scene_uid"))
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            rows = self.db.query("SELECT metadata FROM %s WHERE %s=?" % (table, key), (object_uid,))
            if not rows:
                raise StorageError("writing object not found")
            try:
                metadata = json.loads(rows[0]["metadata"] or "{}")
            except Exception:
                metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            if continuity_filter is None:
                metadata.pop("continuity_filter", None)
            else:
                metadata["continuity_filter"] = continuity_filter
            self.db.exec("UPDATE %s SET metadata=?,updated_at=? WHERE %s=?" % (table, key),
                         (json.dumps(metadata, ensure_ascii=False), now_ts(), object_uid))
            if self.db.exec("UPDATE branches SET state_version=state_version+1 WHERE branch_uid=? AND state_version=?",
                            (branch_uid, expected_version)).rowcount != 1:
                raise VersionConflict("branch state changed while saving continuity filter")
            result = self.get_writing_target(branch_uid, object_type, object_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def add_scene_note(self, branch_uid, scene_uid, note_type, content, expected_version):
        if not self._writing_object_belongs(branch_uid, "scene", scene_uid):
            raise StorageError("scene does not belong to branch story")
        if not isinstance(content, str) or not content.strip():
            raise StorageError("note content must not be empty")
        note_type = note_type.strip() if isinstance(note_type, str) else "general"
        if not note_type:
            note_type = "general"
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            order = self.db.query("SELECT COALESCE(MAX(order_index),-1)+1 AS n FROM writing_scene_notes "
                                  "WHERE branch_uid=? AND scene_uid=? AND lifecycle_state='active'",
                                  (branch_uid, scene_uid))[0]["n"]
            uid = "wnote-" + uuid.uuid4().hex
            now = now_ts()
            self.db.exec("INSERT INTO writing_scene_notes VALUES(?,?,?,?,?,?, 'active',?,?)",
                         (uid, branch_uid, scene_uid, note_type, content.strip(), order, now, now))
            if self.get_state_version(branch_uid) != expected_version + 1:
                raise VersionConflict("branch state changed while adding scene note")
            result = dict(self.db.query("SELECT * FROM writing_scene_notes WHERE note_uid=?", (uid,))[0])
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def add_scene_beat(self, branch_uid, scene_uid, beat_type, content, expected_version,
                       is_optional=True):
        if not self._writing_object_belongs(branch_uid, "scene", scene_uid):
            raise StorageError("scene does not belong to branch story")
        if not isinstance(content, str) or not content.strip():
            raise StorageError("beat content must not be empty")
        beat_type = beat_type.strip() if isinstance(beat_type, str) else "custom"
        if not beat_type:
            beat_type = "custom"
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            order = self.db.query("SELECT COALESCE(MAX(beat_order),-1)+1 AS n FROM writing_scene_beats "
                                  "WHERE branch_uid=? AND scene_uid=? AND lifecycle_state='active'",
                                  (branch_uid, scene_uid))[0]["n"]
            uid = "wbeat-" + uuid.uuid4().hex
            now = now_ts()
            self.db.exec("INSERT INTO writing_scene_beats VALUES(?,?,?,?,?,?,?,'planned','active',?,?)",
                         (uid, branch_uid, scene_uid, order, beat_type, content.strip(),
                          1 if is_optional else 0, now, now))
            if self.get_state_version(branch_uid) != expected_version + 1:
                raise VersionConflict("branch state changed while adding scene beat")
            result = dict(self.db.query("SELECT * FROM writing_scene_beats WHERE beat_uid=?", (uid,))[0])
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def archive_scene_item(self, branch_uid, scene_uid, item_type, item_uid, expected_version):
        if item_type not in ("note", "beat") or not self._writing_object_belongs(branch_uid, "scene", scene_uid):
            raise StorageError("invalid scene item")
        table, key = (("writing_scene_notes", "note_uid") if item_type == "note"
                      else ("writing_scene_beats", "beat_uid"))
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed")
            changed = self.db.exec("UPDATE %s SET lifecycle_state='tombstoned',updated_at=? "
                                   "WHERE %s=? AND branch_uid=? AND scene_uid=? AND lifecycle_state='active'"
                                   % (table, key), (now_ts(), item_uid, branch_uid, scene_uid)).rowcount
            if changed != 1:
                raise StorageError("active scene item not found")
            if self.get_state_version(branch_uid) != expected_version + 1:
                raise VersionConflict("branch state changed while archiving scene item")
            self.db.commit()
            return {"archived": True, "item_uid": item_uid, "item_type": item_type}
        except Exception:
            self.db.rollback()
            raise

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

    def audit_writing_target(self, branch_uid, object_type, object_uid):
        """Check structural integrity and deterministic continuity signals without changing data."""
        from datetime import datetime
        details = self.get_writing_target(branch_uid, object_type, object_uid)
        obj, state = details["object"], details["state"] or {}
        findings = []

        def add(severity, code, message, evidence=None):
            item = {"severity": severity, "code": code, "message": message}
            if evidence is not None:
                item["evidence"] = evidence
            findings.append(item)

        def parse_time(value):
            if not isinstance(value, str) or not value.strip():
                return None
            raw = value.strip().replace("Z", "+00:00")
            try:
                return datetime.fromisoformat(raw)
            except ValueError:
                return None

        if not str(obj.get("title") or "").strip():
            add("error", "missing_title", "Writing target has no title.")
        if not str(state.get("outline_text") or "").strip():
            add("suggestion", "missing_outline", "No author outline or intent is recorded.")
        if not obj.get("pov_uid"):
            add("suggestion", "missing_pov", "POV character is not assigned.")

        if state.get("metadata"):
            try:
                metadata = json.loads(state["metadata"])
                if not isinstance(metadata, dict):
                    raise ValueError("metadata must be an object")
            except (TypeError, ValueError):
                add("error", "invalid_state_metadata", "Writing state metadata is not a valid JSON object.")

        if object_type == "scene":
            if not obj.get("story_time_anchor"):
                add("suggestion", "missing_story_time", "Scene has no story-time anchor.")
            elif parse_time(obj.get("story_time_anchor")) is None:
                add("info", "unparsed_story_time", "Story-time anchor is not ISO-8601; automatic ordering was skipped.",
                    {"value": obj.get("story_time_anchor")})
            if not obj.get("location_uid"):
                add("info", "missing_location", "Scene has no structured location reference.")
            if not details["notes"]:
                add("info", "no_scene_notes", "No author notes are attached to this scene.")
            if not details["beats"]:
                add("suggestion", "no_scene_beats", "No scene beats are defined.")
            table, key = "writing_scene_drafts", "scene_uid"
            if self._branch_placements_enabled():
                placement = self._branch_scene_placement(branch_uid,object_uid)
                parent_rows = self.db.query(
                    "SELECT chapter_uid,pov_uid AS chapter_pov,story_time_start,story_time_end "
                    "FROM writing_chapters WHERE chapter_uid=?", (placement["chapter_uid"],))
                if not parent_rows:
                    raise StorageError("scene placement references a missing chapter")
                siblings = [dict(x) for x in self.db.query(
                    "SELECT s.scene_uid,ROW_NUMBER() OVER(ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid) AS scene_number,"
                    "ROW_NUMBER() OVER(ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid)-1 AS order_index,"
                    "s.story_time_anchor,s.pov_uid FROM writing_scene_placements pl "
                    "JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                    "WHERE pl.branch_uid=? AND pl.chapter_uid=? AND pl.visibility_state<>'tombstoned' "
                    "ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid",
                    (branch_uid,placement["chapter_uid"]))]
            else:
                parent_rows = self.db.query(
                    "SELECT c.chapter_uid,c.pov_uid AS chapter_pov,c.story_time_start,c.story_time_end "
                    "FROM writing_chapters c JOIN writing_scenes s ON s.chapter_uid=c.chapter_uid WHERE s.scene_uid=?",
                    (object_uid,))
                siblings = [dict(x) for x in self.db.query(
                    "SELECT scene_uid,scene_number,order_index,story_time_anchor,pov_uid FROM writing_scenes "
                    "WHERE chapter_uid=? AND NOT EXISTS (SELECT 1 FROM writing_object_state ts "
                    "WHERE ts.branch_uid=? AND ts.object_type='scene' "
                    "AND ts.object_uid=writing_scenes.scene_uid AND ts.lifecycle_state='tombstoned') "
                    "ORDER BY order_index,scene_uid", (parent_rows[0]["chapter_uid"], branch_uid))] if parent_rows else []
            if parent_rows:
                parent = dict(parent_rows[0])
                numbers = [int(x["scene_number"]) for x in siblings]
                if numbers != list(range(1, len(numbers) + 1)):
                    add("warning", "scene_number_gap", "Scene numbering contains gaps or is not ordered consecutively.",
                        {"scene_numbers": numbers})
                if parent.get("chapter_pov") and obj.get("pov_uid") and parent["chapter_pov"] != obj["pov_uid"]:
                    add("info", "scene_chapter_pov_override", "Scene POV differs from the chapter POV; verify this is intentional.",
                        {"chapter_pov_uid": parent["chapter_pov"], "scene_pov_uid": obj["pov_uid"]})
                current_index = next((i for i, x in enumerate(siblings) if x["scene_uid"] == object_uid), None)
                current_time = parse_time(obj.get("story_time_anchor"))
                if current_index is not None and current_time is not None:
                    for neighbour_index in (current_index - 1, current_index + 1):
                        if 0 <= neighbour_index < len(siblings):
                            neighbour = siblings[neighbour_index]
                            neighbour_time = parse_time(neighbour.get("story_time_anchor"))
                            if neighbour_time is not None:
                                try:
                                    reversed_order = (neighbour_index < current_index and neighbour_time > current_time) or (
                                        neighbour_index > current_index and neighbour_time < current_time)
                                except TypeError:
                                    reversed_order = False
                                if reversed_order:
                                    add("warning", "scene_time_order_conflict",
                                        "Scene story-time anchor conflicts with the adjacent scene order.",
                                        {"scene_uid": object_uid, "neighbour_scene_uid": neighbour["scene_uid"],
                                         "scene_time": obj.get("story_time_anchor"),
                                         "neighbour_time": neighbour.get("story_time_anchor")})
        else:
            table, key = "writing_chapter_drafts", "chapter_uid"
            chapter_times = [parse_time(obj.get("story_time_start")), parse_time(obj.get("story_time_end"))]
            if obj.get("story_time_start") and chapter_times[0] is None:
                add("info", "unparsed_chapter_start", "Chapter start time is not ISO-8601; ordering checks may be incomplete.")
            if obj.get("story_time_end") and chapter_times[1] is None:
                add("info", "unparsed_chapter_end", "Chapter end time is not ISO-8601; ordering checks may be incomplete.")
            if all(chapter_times):
                try:
                    if chapter_times[0] > chapter_times[1]:
                        add("warning", "chapter_time_range_reversed", "Chapter start time is later than its end time.")
                except TypeError:
                    add("info", "mixed_timezone_awareness", "Chapter time range mixes timezone-aware and naive values.")
            if self._branch_placements_enabled():
                scenes = [dict(x) for x in self.db.query(
                    "SELECT s.scene_uid,"
                    "ROW_NUMBER() OVER(ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid) AS scene_number,"
                    "ROW_NUMBER() OVER(ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid)-1 AS order_index,"
                    "s.story_time_anchor FROM writing_scene_placements pl "
                    "JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                    "WHERE pl.branch_uid=? AND pl.chapter_uid=? AND pl.visibility_state<>'tombstoned' "
                    "ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid",
                    (branch_uid,object_uid))]
            else:
                scenes = [dict(x) for x in self.db.query(
                    "SELECT scene_uid,scene_number,order_index,story_time_anchor FROM writing_scenes "
                    "WHERE chapter_uid=? AND NOT EXISTS (SELECT 1 FROM writing_object_state ts "
                    "WHERE ts.branch_uid=? AND ts.object_type='scene' "
                    "AND ts.object_uid=writing_scenes.scene_uid "
                    "AND ts.lifecycle_state='tombstoned') "
                    "ORDER BY order_index,scene_uid", (object_uid, branch_uid))]
            numbers = [int(x["scene_number"]) for x in scenes]
            if numbers != list(range(1, len(numbers) + 1)):
                add("warning", "scene_number_gap", "Scene numbering contains gaps or is not ordered consecutively.",
                    {"scene_numbers": numbers})
            previous = None
            for scene in scenes:
                parsed = parse_time(scene.get("story_time_anchor"))
                if parsed is None:
                    continue
                if previous is not None:
                    try:
                        if parsed < previous[1]:
                            add("warning", "chapter_scene_time_order_conflict",
                                "Scene time anchors move backwards relative to scene order.",
                                {"previous_scene_uid": previous[0], "scene_uid": scene["scene_uid"]})
                    except TypeError:
                        add("info", "mixed_scene_timezones",
                            "Scene time anchors use incompatible timezone awareness; comparison was skipped.")
                        break
                previous = (scene["scene_uid"], parsed)

        drafts = [dict(x) for x in self.db.query(
            "SELECT draft_uid,content,content_hash,status,version_no,parent_draft_uid,created_at "
            "FROM %s WHERE branch_uid=? AND %s=? ORDER BY version_no,draft_uid" % (table, key),
            (branch_uid, object_uid))]
        draft_by_uid = {x["draft_uid"]: x for x in drafts}
        for index, draft in enumerate(drafts, 1):
            actual = hashlib.sha256(draft["content"].encode("utf-8")).hexdigest()
            if actual != draft["content_hash"]:
                add("error", "candidate_hash_mismatch",
                    "Candidate %s failed its content hash check." % draft["draft_uid"],
                    {"draft_uid": draft["draft_uid"], "stored_hash": draft["content_hash"],
                     "actual_hash": actual})
            if int(draft["version_no"]) != index:
                add("error", "candidate_version_sequence_gap", "Candidate version sequence is not contiguous.",
                    {"draft_uid": draft["draft_uid"], "version_no": draft["version_no"]})
            parent_uid = draft.get("parent_draft_uid")
            if parent_uid:
                parent_draft = draft_by_uid.get(parent_uid)
                if not parent_draft:
                    add("error", "candidate_parent_missing", "Candidate parent is missing from this branch and target.",
                        {"draft_uid": draft["draft_uid"], "parent_draft_uid": parent_uid})
                elif int(parent_draft["version_no"]) >= int(draft["version_no"]):
                    add("error", "candidate_parent_order_invalid", "Candidate parent must be an earlier version.",
                        {"draft_uid": draft["draft_uid"], "parent_draft_uid": parent_uid})
        accepted = [x for x in drafts if x["status"] == "accepted"]
        accepted_uid = state.get("accepted_draft_uid")
        if accepted_uid and not any(x["draft_uid"] == accepted_uid and x["status"] == "accepted" for x in drafts):
            add("error", "accepted_pointer_invalid", "Accepted Candidate pointer does not resolve to an accepted version.",
                {"accepted_draft_uid": accepted_uid})
        if len(accepted) > 1:
            add("error", "multiple_accepted_candidates", "More than one Candidate is marked accepted for this target.",
                {"draft_uids": [x["draft_uid"] for x in accepted]})
        if accepted and not accepted_uid:
            add("error", "accepted_pointer_missing", "An accepted Candidate exists but the target has no accepted pointer.")
        if not drafts:
            add("info", "no_candidates", "No Candidate versions exist yet.")

        # Only explicit author-declared continuity metadata is reviewed here.
        # This is not prose-level semantic analysis and never mutates story data.
        if object_type == "scene":
            review = self.review_declared_continuity(branch_uid, object_uid)
            findings.extend(review["findings"])

        counts = {severity: sum(1 for item in findings if item["severity"] == severity)
                  for severity in ("error", "warning", "suggestion", "info")}
        return {"target_type": object_type, "target_uid": object_uid,
                "finding_count": len(findings), "counts": counts, "findings": findings,
                "scope": "deterministic_integrity_plus_author_declared_continuity",
                "semantic_continuity_checked": False,
                "declared_continuity_reviewed": object_type == "scene",
                "checks": ["target_ownership", "metadata_json", "candidate_hashes",
                           "candidate_parent_chain", "accepted_pointer", "scene_numbering",
                           "parseable_story_time_order", "pov_and_location_metadata",
                           "author_declared_knowledge_event_dependencies",
                           "author_declared_arrivals_departures"]}

    def audit_author_notes(self, branch_uid, limit=1000):
        """Read-only, branch-scoped scan for unfinished author markers.

        Scans standing Author's Notes, Scene Notes and immutable manuscript
        Candidates. It reports source identity and line number only; it never
        edits, archives, accepts, or promotes any source.
        """
        branches = self.db.query("SELECT story_uid FROM branches WHERE branch_uid=?", (branch_uid,))
        if not branches:
            raise StorageError("unknown branch")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 5000:
            raise StorageError("limit must be an integer from 1 to 5000")
        marker_re = re.compile(
            r"\b(?:TODO|FIXME|XXX|TBD|TBC|PLACEHOLDER)\b|"
            r"\b(?:NEEDS[_\s-]+RESEARCH|VERIFY[_\s-]+LATER|CHECK[_\s-]+LATER)\b|"
            r"\[(?:fix\s*later|todo|fixme|check|verify|needs?\s+research|placeholder)\]|"
            r"\b(?:исправить\s+позже|проверить\s+позже|доработать\s+позже|"
            r"уточнить\s+позже|добавить\s+позже|не\s+забыть)\b|"
            r"\[(?:позже|исправить|доработать|проверить|уточнить|добавить)\]|"
            r"\b(?:виправити\s+пізніше|перевірити\s+пізніше|уточнити\s+пізніше|"
            r"додати\s+пізніше|не\s+забути)\b|"
            r"\[(?:пізніше|виправити|перевірити|уточнити|додати)\]|"
            r"\b(?:später\s+prüfen|später\s+ergänzen|noch\s+zu\s+klären|"
            r"à\s+vérifier|à\s+compléter|à\s+confirmer)\b|"
            r"(?:後で確認|後で修正|要確認|要調査|나중에\s*확인|추후\s*수정|확인\s*필요|조사\s*필요|"
            r"稍后检查|待确认|待补充|需要核实)",
            re.IGNORECASE)
        def marker_kind(value):
            if re.search(r"FIXME|XXX|исправить|виправити|後で修正|추후\s*수정", value, re.IGNORECASE):
                return "fixme"
            if re.search(r"TBD|TBC|PLACEHOLDER|待补充", value, re.IGNORECASE):
                return "placeholder"
            if re.search(r"RESEARCH|調査|조사|需要核实", value, re.IGNORECASE):
                return "research"
            if re.search(r"TODO", value, re.IGNORECASE):
                return "todo"
            if re.search(r"VERIFY|CHECK|провер|перевір|prüf|vérif|確認|确认|확인", value, re.IGNORECASE):
                return "verify"
            return "later"
        sources = []
        # Standing instructions are metadata, not Canon and not Candidate prose.
        if self._branch_placements_enabled():
            rows = self.db.query(
                "SELECT st.object_type,st.object_uid,st.metadata,COALESCE(c.title,s.title) AS title "
                "FROM writing_object_state st "
                "LEFT JOIN writing_chapters c ON st.object_type='chapter' AND c.chapter_uid=st.object_uid "
                "LEFT JOIN writing_scenes s ON st.object_type='scene' AND s.scene_uid=st.object_uid "
                "WHERE st.branch_uid=? AND st.lifecycle_state='active' AND st.object_type IN ('chapter','scene') "
                "AND (st.object_type='chapter' OR EXISTS (SELECT 1 FROM writing_scene_placements pl "
                "WHERE pl.branch_uid=st.branch_uid AND pl.scene_uid=st.object_uid "
                "AND pl.visibility_state<>'tombstoned' "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc WHERE tc.branch_uid=pl.branch_uid "
                "AND tc.object_type='chapter' AND tc.object_uid=pl.chapter_uid AND tc.lifecycle_state='tombstoned')))",
                (branch_uid,))
        else:
            rows = self.db.query(
                "SELECT st.object_type,st.object_uid,st.metadata,COALESCE(c.title,s.title) AS title "
                "FROM writing_object_state st "
                "LEFT JOIN writing_chapters c ON st.object_type='chapter' AND c.chapter_uid=st.object_uid "
                "LEFT JOIN writing_scenes s ON st.object_type='scene' AND s.scene_uid=st.object_uid "
                "WHERE st.branch_uid=? AND st.lifecycle_state='active' AND st.object_type IN ('chapter','scene') "
                "AND NOT EXISTS (SELECT 1 FROM writing_scenes ps JOIN writing_object_state tc "
                "ON tc.branch_uid=st.branch_uid AND tc.object_type='chapter' "
                "AND tc.object_uid=ps.chapter_uid AND tc.lifecycle_state='tombstoned' "
                "WHERE st.object_type='scene' AND ps.scene_uid=st.object_uid)",
                (branch_uid,))
        for row in rows:
            try:
                metadata = json.loads(row["metadata"] or "{}")
            except (TypeError, ValueError):
                metadata = {}
            note = metadata.get("author_note") if isinstance(metadata, dict) else None
            if isinstance(note, dict) and isinstance(note.get("text"), str) and note["text"].strip():
                sources.append(("author_note", row["object_type"], row["object_uid"],
                                row["title"] or row["object_uid"], note["text"]))
        # Scene notes are already branch-scoped and independently archived.
        if self._branch_placements_enabled():
            rows = self.db.query(
                "SELECT n.scene_uid,n.note_uid,n.note_type,n.content,s.title "
                "FROM writing_scene_notes n JOIN writing_scenes s ON s.scene_uid=n.scene_uid "
                "JOIN writing_scene_placements pl ON pl.branch_uid=n.branch_uid AND pl.scene_uid=n.scene_uid "
                "WHERE n.branch_uid=? AND n.lifecycle_state='active' AND pl.visibility_state<>'tombstoned' "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc WHERE tc.branch_uid=pl.branch_uid "
                "AND tc.object_type='chapter' AND tc.object_uid=pl.chapter_uid AND tc.lifecycle_state='tombstoned') "
                "ORDER BY n.created_at,n.note_uid", (branch_uid,))
        else:
            rows = self.db.query(
                "SELECT n.scene_uid,n.note_uid,n.note_type,n.content,s.title "
                "FROM writing_scene_notes n JOIN writing_scenes s ON s.scene_uid=n.scene_uid "
                "WHERE n.branch_uid=? AND n.lifecycle_state='active' "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state ts WHERE ts.branch_uid=n.branch_uid "
                "AND ts.object_type='scene' AND ts.object_uid=n.scene_uid AND ts.lifecycle_state='tombstoned') "
                "AND NOT EXISTS (SELECT 1 FROM writing_scenes ps JOIN writing_object_state tc "
                "ON tc.branch_uid=n.branch_uid AND tc.object_type='chapter' "
                "AND tc.object_uid=ps.chapter_uid AND tc.lifecycle_state='tombstoned' "
                "WHERE ps.scene_uid=n.scene_uid) ORDER BY n.created_at,n.note_uid",
                (branch_uid,))
        for row in rows:
            sources.append(("scene_note", "scene", row["scene_uid"],
                            row["title"] or row["scene_uid"], row["content"],
                            row["note_uid"], row["note_type"]))
        # Immutable scene/chapter/freeform drafts are scanned without changing status.
        draft_specs = (
            ("writing_scene_drafts", "scene_uid", "scene", "writing_scenes", "scene_uid"),
            ("writing_chapter_drafts", "chapter_uid", "chapter", "writing_chapters", "chapter_uid"),
            ("writing_freeform_drafts", "document_uid", "freeform", "writing_freeform_documents", "document_uid"),
        )
        for table, owner_col, kind, owner_table, owner_key in draft_specs:
            scene_visibility = (
                (" AND EXISTS (SELECT 1 FROM writing_scene_placements pl "
                 "WHERE pl.branch_uid=d.branch_uid AND pl.scene_uid=d.scene_uid "
                 "AND pl.visibility_state<>'tombstoned')")
                if kind == "scene" and self._branch_placements_enabled() else
                (" AND NOT EXISTS (SELECT 1 FROM writing_object_state ts "
                 "WHERE ts.branch_uid=d.branch_uid AND ts.object_type='scene' "
                 "AND ts.object_uid=d.scene_uid AND ts.lifecycle_state='tombstoned')")
                if kind == "scene" else "")
            chapter_visibility = (
                " AND NOT EXISTS (SELECT 1 FROM writing_object_state tc "
                "WHERE tc.branch_uid=d.branch_uid AND tc.object_type='chapter' "
                "AND tc.object_uid=d.chapter_uid AND tc.lifecycle_state='tombstoned')"
                if kind == "chapter" else
                (" AND EXISTS (SELECT 1 FROM writing_scene_placements pl "
                 "WHERE pl.branch_uid=d.branch_uid AND pl.scene_uid=d.scene_uid "
                 "AND pl.visibility_state<>'tombstoned' "
                 "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc "
                 "WHERE tc.branch_uid=pl.branch_uid AND tc.object_type='chapter' "
                 "AND tc.object_uid=pl.chapter_uid AND tc.lifecycle_state='tombstoned'))")
                if kind == "scene" and self._branch_placements_enabled() else
                (" AND NOT EXISTS (SELECT 1 FROM writing_scenes ps JOIN writing_object_state tc "
                 "ON tc.branch_uid=d.branch_uid AND tc.object_type='chapter' "
                 "AND tc.object_uid=ps.chapter_uid AND tc.lifecycle_state='tombstoned' "
                 "WHERE ps.scene_uid=d.scene_uid)") if kind == "scene" else "")
            rows = self.db.query(
                "SELECT d.draft_uid,d.%s AS owner_uid,d.version_no,d.status,d.content,o.title "
                "FROM %s d JOIN %s o ON o.%s=d.%s WHERE d.branch_uid=? " %
                (owner_col, table, owner_table, owner_key, owner_col) +
                scene_visibility + chapter_visibility + " ORDER BY d.created_at,d.draft_uid",
                (branch_uid,))
            for row in rows:
                sources.append(("candidate", kind, row["owner_uid"],
                                row["title"] or row["owner_uid"], row["content"],
                                row["draft_uid"], row["version_no"], row["status"]))
        findings = []
        for source in sources:
            source_kind, object_type, object_uid, title, content = source[:5]
            extras = source[5:]
            for line_no, line in enumerate(content.splitlines(), 1):
                for match in marker_re.finditer(line):
                    findings.append({
                        "source_kind": source_kind, "target_type": object_type,
                        "target_uid": object_uid, "title": title,
                        "source_uid": extras[0] if extras else None,
                        "version_no": extras[1] if source_kind == "candidate" else None,
                        "status": extras[2] if source_kind == "candidate" else None,
                        "note_type": extras[1] if source_kind == "scene_note" else None,
                        "line": line_no, "marker": match.group(0),
                        "marker_kind": marker_kind(match.group(0)),
                        "excerpt": line.strip()[:500],
                    })
                    if len(findings) >= limit:
                        return {"branch_uid": branch_uid, "finding_count": len(findings),
                                "truncated": True, "findings": findings}
        return {"branch_uid": branch_uid, "finding_count": len(findings),
                "truncated": False, "findings": findings}
