"""Diff/metrics/stats analytics methods (extracted from analytics.py)."""
import difflib

from .common import *
from .morphology import split_narrative_sentences, tokenize_narrative

_DIALOGUE_PREFIXES = ("\u2014", "-", "\u00ab", "\u201c", "\"", "\u2013")


class AnalyticsDiffMetricsMixin:
    def diff_drafts(self, branch_uid, object_type, object_uid, draft_a, draft_b,
                    *, audience="narrative", pov_char=None):
        """Diff two drafts; narrative requires authorization for both in one snapshot.

        Editor is an explicit trusted caller boundary, not an HTTP privilege.
        """
        if audience not in ("narrative", "editor"):
            raise ValueError("audience must be narrative or editor")
        if audience == "narrative" and (not isinstance(pov_char, str) or not pov_char.strip()):
            raise ValueError("narrative diff requires explicit pov_char")
        with self.db.read_snapshot():
            return self._diff_drafts_snapshot(branch_uid, object_type, object_uid,
                                              draft_a, draft_b, audience, pov_char)

    def _diff_drafts_snapshot(self, branch_uid, object_type, object_uid,
                              draft_a, draft_b, audience, pov_char):
        if object_type == "freeform":
            table, col = "writing_freeform_drafts", "document_uid"
        else:
            table, col = self._draft_table(object_type)
        rows = self.db.query(
            "SELECT draft_uid,content FROM %s WHERE branch_uid=? AND %s=? AND draft_uid IN (?,?)"
            % (table, col), (branch_uid, object_uid, draft_a, draft_b))
        content = {r["draft_uid"]: r["content"] for r in rows}
        missing = draft_a not in content or draft_b not in content
        if audience == "narrative":
            kind = object_type + "_draft"
            if missing or any(not self._authorized_writing_source(branch_uid, kind, uid, pov_char)
                              for uid in (draft_a, draft_b)):
                # Do not reveal whether a hidden draft exists.
                raise StorageError("one or both drafts are unavailable for this audience")
        elif missing:
            raise StorageError("one or both drafts do not belong to this branch and target")
        a = split_narrative_sentences(content[draft_a])
        b = split_narrative_sentences(content[draft_b])
        ops = difflib.SequenceMatcher(a=a, b=b).get_opcodes()
        changes = []
        for tag, i1, i2, j1, j2 in ops:
            if tag == "equal":
                continue
            changes.append({"op": tag, "old": a[i1:i2], "new": b[j1:j2]})
        return {"draft_a": draft_a, "draft_b": draft_b, "changes": changes}

    def _audience_accepted_draft(self, branch_uid, object_type, object_uid,
                                 audience, pov_char):
        """Resolve the accepted draft for an explicit analysis audience.

        ``editor`` is the trusted author-tooling surface (the author already
        sees the accepted prose in the editor). ``narrative`` requires an
        explicit ``pov_char`` and applies the Source Policy/POV gate with a
        single generic denial that never reveals whether the target exists.
        """
        if audience not in ("narrative", "editor"):
            raise ValueError("audience must be narrative or editor")
        if audience == "narrative" and (not isinstance(pov_char, str) or not pov_char.strip()):
            raise ValueError("narrative analysis requires explicit pov_char")
        with self.db.read_snapshot():
            row = self._accepted_draft_row(branch_uid, object_type, object_uid)
            if audience == "narrative":
                if row is None or self._authorized_writing_source(
                        branch_uid, object_type + "_draft", row["draft_uid"], pov_char) is None:
                    raise StorageError("accepted draft is unavailable for this audience")
            return row

    def analyze_writing_metrics(self, branch_uid, object_type, object_uid, *,
                                audience="editor", pov_char=None):
        """Word/sentence/dialogue metrics and character frequency for one target."""
        row = self._audience_accepted_draft(branch_uid, object_type, object_uid,
                                            audience, pov_char)
        content = (row["content"] if row else None) or ""
        tokens = tokenize_narrative(content)
        sentences = split_narrative_sentences(content)
        words = [t for t in tokens if not t.isdigit()]
        dialogue = sum(
            1 for line in content.splitlines()
            if line.strip().startswith(_DIALOGUE_PREFIXES))
        names = set()
        for row in self.db.query(
            "SELECT idempotency_key FROM ledger WHERE branch_uid=? AND rec_type='character' "
            "AND lifecycle_state='active' AND assertion_status='active'", (branch_uid,)):
            entity_id = parse_ledger_entity_id(row["idempotency_key"])
            if entity_id is not None:
                names.add(entity_id)
        for row in self.db.query(
            "SELECT entity_id FROM init_cards WHERE branch_uid=? AND card_type='character' "
            "AND lifecycle_state='active'", (branch_uid,)):
            if row["entity_id"]:
                names.add(row["entity_id"])
        freq = {}
        for name in names:
            if name and len(name) >= 3:
                cnt = len(re.findall(r"(?<!\w)" + re.escape(name) + r"(?!\w)",
                                     content, re.IGNORECASE))
                if cnt:
                    freq[name] = cnt
        avg = round(sum(len(s) for s in sentences) / len(sentences), 1) if sentences else 0
        return {"word_count": len(words), "sentence_count": len(sentences),
                "avg_sentence_chars": avg, "dialogue_lines": dialogue,
                "character_mentions": freq}

    def get_branch_manuscript_stats(self, branch_uid):
        """Branch manuscript volume + compile gaps (read-only, p. 304 tail).

        Counts words/sentences over ACCEPTED scene/chapter drafts only
        (same source as export), per chapter and for the branch, and marks
        scenes without accepted text as compile gaps ("пробелы" сборки).
        Never mutates state and never calls a model.
        """
        if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
            raise StorageError("unknown branch")
        if self._has_scene_placements():
            rows = self.db.query(
                "SELECT b.book_uid,b.title AS book_title,c.chapter_uid,"
                "c.chapter_number,c.title AS chapter_title,s.scene_uid,"
                "ROW_NUMBER() OVER(PARTITION BY pl.chapter_uid ORDER BY pl.sort_key COLLATE BINARY,s.scene_uid) AS scene_number,"
                "s.title AS scene_title,d.content AS accepted_content "
                "FROM writing_books b JOIN writing_projects p ON p.project_uid=b.project_uid "
                "JOIN branches br ON br.story_uid=p.story_uid "
                "JOIN writing_scene_placements pl ON pl.branch_uid=br.branch_uid "
                "JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                "JOIN writing_chapters c ON c.chapter_uid=pl.chapter_uid "
                "LEFT JOIN writing_object_state ast ON ast.branch_uid=br.branch_uid "
                "AND ast.object_type='scene' AND ast.object_uid=s.scene_uid AND ast.lifecycle_state='active' "
                "LEFT JOIN writing_scene_drafts d ON d.branch_uid=br.branch_uid "
                "AND d.scene_uid=s.scene_uid AND d.draft_uid=ast.accepted_draft_uid AND d.status='accepted' "
                "WHERE br.branch_uid=? AND pl.visibility_state<>'tombstoned' "
                "ORDER BY b.order_index,c.order_index,c.chapter_number,pl.sort_key COLLATE BINARY,s.scene_uid",
                (branch_uid,))
        else:
            rows = self.db.query(
                "SELECT b.book_uid,b.title AS book_title,c.chapter_uid,"
                "c.chapter_number,c.title AS chapter_title,s.scene_uid,"
                "s.scene_number,s.title AS scene_title,d.content AS accepted_content "
                "FROM writing_books b "
                "JOIN writing_projects p ON p.project_uid=b.project_uid "
                "JOIN branches br ON br.story_uid=p.story_uid "
                "JOIN writing_chapters c ON c.book_uid=b.book_uid "
                "JOIN writing_scenes s ON s.chapter_uid=c.chapter_uid "
                "LEFT JOIN writing_object_state ast ON ast.branch_uid=br.branch_uid "
                "AND ast.object_type='scene' AND ast.object_uid=s.scene_uid "
                "AND ast.lifecycle_state='active' "
                "LEFT JOIN writing_scene_drafts d ON d.branch_uid=br.branch_uid "
                "AND d.scene_uid=s.scene_uid AND d.draft_uid=ast.accepted_draft_uid "
                "AND d.status='accepted' "
                # Phase 7 slice 5: merged-away scenes are not compile gaps here.
                "WHERE br.branch_uid=? AND NOT EXISTS (SELECT 1 FROM writing_object_state ts "
                "WHERE ts.branch_uid=? AND ts.object_type='scene' AND ts.object_uid=s.scene_uid "
                "AND ts.lifecycle_state='tombstoned') "
                "ORDER BY b.order_index,c.order_index,c.chapter_number,s.order_index,s.scene_uid",
                (branch_uid, branch_uid))
        latest_rows = self.db.query(
            "SELECT d.scene_uid,d.draft_uid,d.status,d.version_no,d.content "
            "FROM writing_scene_drafts d "
            "JOIN (SELECT scene_uid, MAX(version_no) AS max_v "
            "      FROM writing_scene_drafts WHERE branch_uid=? GROUP BY scene_uid) m "
            "ON m.scene_uid=d.scene_uid AND m.max_v=d.version_no "
            "WHERE d.branch_uid=?",
            (branch_uid, branch_uid))
        latest_by_scene = {}
        for lr in latest_rows:
            latest_by_scene[lr["scene_uid"]] = lr

        chapters = {}
        order = []
        total = {"words": 0, "sentences": 0, "scenes": 0,
                 "accepted_scenes": 0, "gap_scenes": 0,
                 "draft_scenes": 0, "draft_diverged_scenes": 0}
        for row in rows:
            chapter_key = row["chapter_uid"]
            if chapter_key not in chapters:
                chapters[chapter_key] = {
                    "chapter_uid": chapter_key,
                    "book_uid": row["book_uid"],
                    "book_title": row["book_title"],
                    "chapter_number": row["chapter_number"],
                    "chapter_title": row["chapter_title"],
                    "words": 0, "sentences": 0, "scenes": []}
                order.append(chapters[chapter_key])
            words = sentences = 0
            has_text = False
            accepted_content = ""
            if row["accepted_content"] is not None:
                accepted_content = row["accepted_content"] or ""
                words = len([t for t in tokenize_narrative(accepted_content)
                             if not t.isdigit()])
                sentences = len(split_narrative_sentences(accepted_content))
                has_text = bool(accepted_content.strip())
            latest = latest_by_scene.get(row["scene_uid"])
            latest_info = None
            latest_differs = False
            if latest is not None:
                latest_content = latest["content"] or ""
                latest_words = len([t for t in tokenize_narrative(latest_content)
                                    if not t.isdigit()])
                latest_sentences = len(split_narrative_sentences(latest_content))
                latest_differs = (latest_content != accepted_content)
                latest_info = {
                    "draft_uid": latest["draft_uid"],
                    "status": latest["status"],
                    "version_no": latest["version_no"],
                    "words": latest_words,
                    "sentences": latest_sentences,
                    "differs_from_accepted": latest_differs,
                }
            chapters[chapter_key]["words"] += words
            chapters[chapter_key]["sentences"] += sentences
            chapters[chapter_key]["scenes"].append({
                "scene_uid": row["scene_uid"],
                "scene_number": row["scene_number"],
                "title": row["scene_title"],
                "has_accepted": has_text,
                "words": words,
                "sentences": sentences,
                "latest_draft": latest_info,
            })
            total["scenes"] += 1
            total["words"] += words
            total["sentences"] += sentences
            if has_text:
                total["accepted_scenes"] += 1
            else:
                total["gap_scenes"] += 1
            if latest_info is not None:
                total["draft_scenes"] += 1
                if latest_differs:
                    total["draft_diverged_scenes"] += 1
        return {"branch_uid": branch_uid, "scope": "accepted_text_only",
                "totals": total, "chapters": order}

