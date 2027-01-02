"""Story manuscript hierarchy API over the existing 0.1.7 tables."""
from .common import *
from .writing_audit import WritingAuditMixin
from .writing_scene_lifecycle import WritingSceneLifecycleMixin
from .writing_scene_mutations import WritingSceneMutationsMixin
from .writing_sidecars import WritingSidecarsMixin
from .writing_project_config import WritingProjectConfigMixin


class WritingMixin(WritingAuditMixin, WritingSceneLifecycleMixin, WritingSceneMutationsMixin, WritingSidecarsMixin, WritingProjectConfigMixin):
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
