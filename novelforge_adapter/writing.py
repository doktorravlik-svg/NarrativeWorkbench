"""Story manuscript hierarchy API over the existing 0.1.7 tables."""
from .common import *
from .writing_audit import WritingAuditMixin
from .writing_scene_lifecycle import WritingSceneLifecycleMixin
from .writing_scene_mutations import WritingSceneMutationsMixin


class WritingMixin(WritingAuditMixin, WritingSceneLifecycleMixin, WritingSceneMutationsMixin):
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
