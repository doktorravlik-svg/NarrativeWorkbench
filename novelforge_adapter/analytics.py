"""AnalyticsMixin: read-only narrative analytics built on existing tables.

No schema migration: export to Markdown, sentence-level draft diff, pacing /
readability metrics, point-in-time character state, Chekhov's-gun thread audit
and adjacent-sentence repetition detection. All methods are branch-scoped and
never mutate state.
"""
import difflib
import re

from .common import *
from .morphology import split_narrative_sentences, stem_narrative_token, tokenize_narrative

_DIALOGUE_PREFIXES = ("\u2014", "-", "\u00ab", "\u201c", "\"", "\u2013")


_COMPILE_MODES = ("accepted", "latest")
_COMPILE_PROVENANCE_TAGS = {
    "mixed": "[AI+Author]", "ai": "[AI]", "import": "[Import]",
    "human": "[Author]", "unknown": "[?]",
}
_COMPILE_PROVENANCE_DESCRIPTIONS = {
    "mixed": "AI basis + author revision", "ai": "AI Candidate",
    "import": "Imported", "human": "Human", "unknown": "Unknown origin",
}
_MENTION_RE = re.compile(r"(?<!\w)@([\w][\w\-.:]*)", re.UNICODE)


from .analytics_narrative import AnalyticsNarrativeMixin


class AnalyticsMixin(AnalyticsNarrativeMixin):
    def _accepted_draft_row(self, branch_uid, object_type, object_uid):
        if object_type == "freeform":
            rows = self.db.query(
                "SELECT d.* FROM writing_freeform_drafts d "
                "JOIN writing_freeform_state s ON s.branch_uid=d.branch_uid "
                "AND s.document_uid=d.document_uid AND s.accepted_draft_uid=d.draft_uid "
                "WHERE d.branch_uid=? AND d.document_uid=?", (branch_uid, object_uid))
        else:
            table, col = self._draft_table(object_type)
            rows = self.db.query(
                "SELECT d.* FROM %s d JOIN writing_object_state s "
                "ON s.branch_uid=d.branch_uid AND s.object_type=? AND s.object_uid=d.%s "
                "AND s.accepted_draft_uid=d.draft_uid "
                "WHERE d.branch_uid=? AND d.%s=?" % (table, col, col),
                (object_type, branch_uid, object_uid))
        return dict(rows[0]) if rows else None

    def _latest_draft_row(self, branch_uid, object_type, object_uid):
        # "latest" compile mode: highest version_no among candidate/review/
        # accepted drafts (rejected/archived never export silently).
        if object_type == "freeform":
            table, col = "writing_freeform_drafts", "document_uid"
        else:
            table, col = self._draft_table(object_type)
        rows = self.db.query(
            "SELECT * FROM %s WHERE branch_uid=? AND %s=? "
            "AND status IN ('candidate','review','accepted') "
            "ORDER BY version_no DESC LIMIT 1" % (table, col),
            (branch_uid, object_uid))
        return dict(rows[0]) if rows else None

    def _compile_draft_row(self, branch_uid, object_type, object_uid, mode,
                           by_target):
        """Resolve the export draft for one target and record ``by_target``.

        ``mode == "accepted"`` follows the branch accepted pointer;
        ``"latest"`` takes the newest candidate/review/accepted version.
        Server-side mirror of editor.js provenanceForDraft(): walks the
        parent_draft_uid chain within the same branch+target (all versions),
        cycle- and missing-parent-safe.
        """
        if mode == "accepted":
            draft = self._accepted_draft_row(branch_uid, object_type, object_uid)
        else:
            draft = self._latest_draft_row(branch_uid, object_type, object_uid)
        if draft is None:
            return None, None
        if object_type == "freeform":
            table, col = "writing_freeform_drafts", "document_uid"
        else:
            table, col = self._draft_table(object_type)
        rows = self.db.query(
            "SELECT * FROM %s WHERE branch_uid=? AND %s=?" % (table, col),
            (branch_uid, object_uid))
        by_uid = {r["draft_uid"]: dict(r) for r in rows}
        chain, seen, cur = [], set(), draft
        while cur is not None and cur["draft_uid"] not in seen:
            seen.add(cur["draft_uid"])
            chain.append(cur)
            parent = cur.get("parent_draft_uid")
            cur = by_uid.get(parent) if parent else None
        has_generation = any(x.get("source_type") == "generation" for x in chain)
        has_import = any(x.get("source_type") == "import" for x in chain)
        has_author_edit = any(
            x.get("source_type") in ("revision", "manual") for x in chain)
        if has_generation and has_author_edit:
            kind = "mixed"
        elif has_generation:
            kind = "ai"
        elif draft.get("source_type") == "import":
            kind = "import"
        elif draft.get("source_type") in ("manual", "revision"):
            kind = "human"
        elif has_import and not has_author_edit:
            kind = "import"
        else:
            kind = "unknown"
        provenance = {
            "kind": kind,
            "tag": _COMPILE_PROVENANCE_TAGS[kind],
            "description": _COMPILE_PROVENANCE_DESCRIPTIONS[kind],
            "source_type": draft.get("source_type") or "",
            "draft_uid": draft["draft_uid"],
            "version_no": draft.get("version_no"),
            "parent_draft_uid": draft.get("parent_draft_uid") or None,
            "status": draft.get("status") or "",
            "chain_draft_uids": [x["draft_uid"] for x in chain],
        }
        by_target.setdefault(object_type, {})[object_uid] = provenance
        return draft, provenance

    def _accepted_draft(self, branch_uid, object_type, object_uid):
        row = self._accepted_draft_row(branch_uid, object_type, object_uid)
        return row["content"] if row else None

    def export_branch_markdown(self, branch_uid, *, pov_char=None):
        """Legacy Markdown entry point; uses the same narrative POV boundary."""
        model = self.compile_branch(branch_uid, mode="accepted", pov_char=pov_char)
        out = []
        for book in model["books"]:
            out.append("# " + (book["title"] or "Book"))
            for chapter in book["chapters"]:
                out.append("## " + (chapter["title"] or "Chapter"))
                for scene in chapter["scenes"]:
                    out.append("### " + (scene["title"] or "Scene"))
                    if scene.get("content"):
                        out.append(scene["content"])
        return "\n\n".join(out)

    def _compile_name_map(self, branch_uid):
        """Best display name per entity id for ``@uid`` expansion at compile.

        Priority: latest active ledger ``character.name``/``location.name``
        rows (id parsed from the idempotency key like ``story_aliases()``,
        falling back to ``entity_uid``), then continuity-index labels that
        differ from the id itself. Character/location names are not
        secret-classified, so the three-axis ACL does not filter them; rows
        must still be active lifecycle/assertion to count.
        """
        names = {}
        rows = self.db.query(
            "SELECT entity_uid,idempotency_key,now_value FROM ledger "
            "WHERE branch_uid=? AND rec_type IN ('character','location') "
            "AND field_path='name' AND lifecycle_state='active' "
            "AND assertion_status='active' ORDER BY record_version DESC",
            (branch_uid,))
        for row in rows:
            parsed = parse_ledger_entity_id(row["idempotency_key"])
            ident = parsed.strip() if parsed is not None else ""
            if not ident:
                ident = (row["entity_uid"] or "").strip()
            value = (row["now_value"] or "").strip()
            if ident and value and ident not in names:
                names[ident] = value
        try:
            index = self.get_continuity_index(branch_uid)
        except Exception:
            index = {}
        for kind in ("characters", "locations", "events", "facts"):
            for item in index.get(kind, []) or []:
                ident = item.get("id")
                label = str(item.get("label") or "").strip()
                if ident and label and label != ident and ident not in names:
                    names[ident] = label
        return names

    def _expand_mentions(self, content, names):
        """Replace ``@uid`` tokens with display names (unknown ids untouched).

        Trailing ``.``/``:`` sentence punctuation is preserved: the token is
        looked up without it and only the core is replaced.
        """
        if not content or "@" not in content or not names:
            return content

        def _replace(match):
            token = match.group(1)
            core = token.rstrip(".:")
            suffix = token[len(core):]
            return "@" + names[core] + suffix if core in names else match.group(0)

        return _MENTION_RE.sub(_replace, content)

    def _compile_validate(self, branch_uid, mode, chapter_uid, document_uid,
                          include_titles, mark_missing, expand_mentions,
                          scene_separator):
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if mode not in _COMPILE_MODES + ("freeform",):
            raise StorageError("compile mode must be accepted, latest or freeform")
        for name, value in (("chapter_uid", chapter_uid),
                            ("document_uid", document_uid)):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise StorageError(name + " must be a non-empty string or null")
        if chapter_uid and document_uid:
            raise StorageError("chapter_uid and document_uid cannot be combined")
        if document_uid and mode != "freeform":
            raise StorageError("document_uid requires freeform mode")
        if chapter_uid and mode == "freeform":
            raise StorageError("chapter_uid requires a manuscript mode")
        for name, value in (("include_titles", include_titles),
                            ("mark_missing", mark_missing),
                            ("expand_mentions", expand_mentions)):
            if not isinstance(value, bool):
                raise StorageError(name + " must be a boolean")
        if not isinstance(scene_separator, str) or len(scene_separator) > 64:
            raise StorageError(
                "scene_separator must be text of at most 64 characters")

    def _compile_finish(self, model, provenance, books_out, documents_out):
        title_by_target = {}
        for book in books_out:
            for chapter in book["chapters"]:
                title_by_target[("chapter", chapter["chapter_uid"])] = chapter["title"]
                for scene in chapter["scenes"]:
                    title_by_target[("scene", scene["scene_uid"])] = scene["title"]
        for document in documents_out:
            title_by_target[("freeform", document["document_uid"])] = document["title"]
        for target_type, entries in provenance.items():
            for uid, entry in entries.items():
                entry["title"] = title_by_target.get((target_type, uid), "")
        fallback = ("Freeform documents" if model["mode"] == "freeform"
                    else "Untitled manuscript")
        model["title"] = model.get("title") or fallback
        model["provenance"] = provenance
        return model

    def _compile_manuscript(self, branch_uid, chapter_uid, _text, model,
                            provenance):
        books = self.db.query(
            "SELECT b.book_uid,b.title FROM writing_books b "
            "JOIN writing_projects p ON p.project_uid=b.project_uid "
            "JOIN branches br ON br.story_uid=p.story_uid "
            "WHERE br.branch_uid=? ORDER BY b.order_index,b.book_uid",
            (branch_uid,))
        if not model.get("title") and books:
            model["title"] = books[0]["title"] or None
        only_book_uid = None
        if chapter_uid:
            owned = self.db.query(
                "SELECT c.book_uid FROM writing_chapters c "
                "JOIN writing_books b ON b.book_uid=c.book_uid "
                "JOIN writing_projects p ON p.project_uid=b.project_uid "
                "JOIN branches br ON br.story_uid=p.story_uid "
                "WHERE br.branch_uid=? AND c.chapter_uid=? "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc WHERE tc.branch_uid=? "
                "AND tc.object_type='chapter' AND tc.object_uid=c.chapter_uid "
                "AND tc.lifecycle_state='tombstoned')",
                (branch_uid, chapter_uid, branch_uid))
            if not owned:
                raise StorageError("chapter does not belong to branch story")
            only_book_uid = owned[0]["book_uid"]
        books_out = []
        for book in books:
            if only_book_uid and book["book_uid"] != only_book_uid:
                continue
            chapters = self.db.query(
                "SELECT chapter_uid,title,chapter_number FROM writing_chapters "
                "WHERE book_uid=? AND NOT EXISTS (SELECT 1 FROM writing_object_state tc "
                "WHERE tc.branch_uid=? AND tc.object_type='chapter' "
                "AND tc.object_uid=writing_chapters.chapter_uid AND tc.lifecycle_state='tombstoned') "
                "ORDER BY order_index,chapter_number,chapter_uid",
                (book["book_uid"], branch_uid))
            if chapter_uid:
                chapters = [c for c in chapters if c["chapter_uid"] == chapter_uid]
            chapters_out = []
            for chapter in chapters:
                if self._has_scene_placements():
                    scenes = self.db.query(
                        "SELECT s.scene_uid,s.title,"
                        "ROW_NUMBER() OVER(ORDER BY pl.sort_key COLLATE BINARY,s.scene_uid) AS scene_number "
                        "FROM writing_scene_placements pl JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                        "WHERE pl.branch_uid=? AND pl.chapter_uid=? AND pl.visibility_state<>'tombstoned' "
                        "ORDER BY pl.sort_key COLLATE BINARY,s.scene_uid",
                        (branch_uid,chapter["chapter_uid"]))
                else:
                    scenes = self.db.query(
                        "SELECT scene_uid,title,scene_number FROM writing_scenes "
                        "WHERE chapter_uid=? AND NOT EXISTS (SELECT 1 FROM writing_object_state ts "
                        "WHERE ts.branch_uid=? AND ts.object_type='scene' "
                        "AND ts.object_uid=writing_scenes.scene_uid AND ts.lifecycle_state='tombstoned') "
                        "ORDER BY order_index,scene_uid",
                        (chapter["chapter_uid"], branch_uid))
                scenes_out = [{
                    "scene_uid": scene["scene_uid"],
                    "title": scene["title"] or "Scene",
                    "number": scene["scene_number"],
                    "content": _text("scene", scene["scene_uid"]),
                } for scene in scenes]
                chapter_content = None
                if not any(s["content"] for s in scenes_out):
                    chapter_content = _text("chapter", chapter["chapter_uid"])
                if chapter_content:
                    for scene in scenes_out:
                        provenance["scene"].pop(scene["scene_uid"], None)
                else:
                    for scene in scenes_out:
                        if not scene["content"]:
                            model["missing"].append({
                                "target_type": "scene",
                                "uid": scene["scene_uid"],
                                "title": scene["title"],
                                "chapter_uid": chapter["chapter_uid"],
                            })
                chapters_out.append({
                    "chapter_uid": chapter["chapter_uid"],
                    "title": chapter["title"] or "Chapter",
                    "number": chapter["chapter_number"],
                    "content": chapter_content,
                    "scenes": scenes_out,
                })
            books_out.append({
                "book_uid": book["book_uid"],
                "title": book["title"] or "Book",
                "chapters": chapters_out,
            })
        model["books"] = books_out
        return model

    def _compile_freeform(self, branch_uid, document_uid, _text, model):
        documents = self.db.query(
            "SELECT d.document_uid,d.title FROM writing_freeform_documents d "
            "JOIN writing_freeform_state s ON s.document_uid=d.document_uid "
            "JOIN branches b ON b.branch_uid=s.branch_uid AND b.story_uid=d.story_uid "
            "WHERE s.branch_uid=? ORDER BY d.updated_at DESC,d.document_uid",
            (branch_uid,))
        if document_uid:
            owned = self.db.query(
                "SELECT 1 FROM writing_freeform_documents d "
                "JOIN branches b ON b.story_uid=d.story_uid "
                "WHERE b.branch_uid=? AND d.document_uid=?",
                (branch_uid, document_uid))
            if not owned:
                raise StorageError(
                    "freeform document does not belong to branch story")
            documents = [d for d in documents
                         if d["document_uid"] == document_uid]
        documents_out = []
        for document in documents:
            content = _text("freeform", document["document_uid"])
            doc_title = document["title"] or "Untitled manuscript"
            documents_out.append({
                "document_uid": document["document_uid"],
                "title": doc_title,
                "content": content,
            })
            if not content:
                model["missing"].append({
                    "target_type": "document",
                    "uid": document["document_uid"],
                    "title": doc_title,
                })
        model["documents"] = documents_out
        return model

    def compile_branch(self, branch_uid, mode="accepted", chapter_uid=None,
                       document_uid=None, include_titles=True, mark_missing=False,
                       expand_mentions=False, scene_separator="\n\n***\n\n",
                       audience="narrative", pov_char=None):
        """Compile all content and authorization checks from one SQLite snapshot."""
        with self.db.read_snapshot():
            return self._compile_branch_snapshot(branch_uid, mode, chapter_uid,
                document_uid, include_titles, mark_missing, expand_mentions,
                scene_separator, audience, pov_char)

    def _compile_branch_snapshot(self, branch_uid, mode="accepted", chapter_uid=None,
                       document_uid=None, include_titles=True,
                       mark_missing=False, expand_mentions=False,
                       scene_separator="\n\n***\n\n", audience="narrative", pov_char=None):
        """Assemble an export-ready manuscript model for one branch (read-only).

        Mirrors ``export_branch_markdown()`` ordering/scope (branch ->
        ``story_uid``, books by ``order_index``, chapters by
        ``chapter_number``, scenes by ``order_index``) and returns structured
        data for the runtime exporter (md/txt/html/epub):

        - ``mode="accepted"`` follows each target's accepted pointer;
          ``"latest"`` takes the newest candidate/review/accepted draft;
          ``"freeform"`` compiles Freeform documents only (mode isolation:
          manuscript modes never include Freeform documents and vice versa).
        - ``chapter_uid`` (manuscript modes) / ``document_uid`` (freeform
          mode) narrow the scope to one chapter/document.
        - A chapter whose scenes all lack text falls back to its accepted /
          latest chapter-level draft (recorded in provenance); its scenes
          are then not reported missing.
        - ``provenance`` records, per target uid, the chain-aware origin of
          the exported draft (server mirror of ``provenanceForDraft()``).
        - ``expand_mentions`` rewrites ``@uid`` tokens to display names via
          ``_compile_name_map()``; unknown ids stay untouched.
        """
        if audience not in ("narrative", "editor"):
            raise ValueError("audience must be narrative or editor")
        if audience == "narrative" and (not isinstance(pov_char, str) or not pov_char.strip()):
            raise ValueError("narrative export requires explicit pov_char")
        self._compile_validate(branch_uid, mode, chapter_uid, document_uid,
                               include_titles, mark_missing, expand_mentions,
                               scene_separator)
        branch_rows = self.db.query(
            "SELECT story_uid FROM branches WHERE branch_uid=?", (branch_uid,))
        if not branch_rows:
            raise StorageError("unknown branch " + branch_uid)
        story_uid = branch_rows[0]["story_uid"]
        names = self._compile_name_map(branch_uid) if expand_mentions else {}
        provenance = {"scene": {}, "chapter": {}, "freeform": {}}

        def _text(target_type, target_uid):
            target_provenance = {}
            draft, _prov = self._compile_draft_row(
                branch_uid, target_type, target_uid, mode, target_provenance)
            if draft is None:
                return None
            if audience == "narrative" and not self._authorized_writing_source(
                    branch_uid, target_type + "_draft", draft["draft_uid"], pov_char):
                return None
            provenance[target_type].update(target_provenance.get(target_type, {}))
            content = draft.get("content") or ""
            return self._expand_mentions(content, names) if expand_mentions else content

        model = {
            "title": None,
            "mode": mode,
            "branch_uid": branch_uid,
            "story_uid": story_uid,
            "include_titles": include_titles,
            "mark_missing": mark_missing,
            "expand_mentions": expand_mentions,
            "scene_separator": scene_separator,
            "books": [],
            "documents": [],
            "missing": [],
        }
        project_rows = self.db.query(
            "SELECT title FROM writing_projects WHERE story_uid=?", (story_uid,))
        if project_rows and (project_rows[0]["title"] or "").strip():
            model["title"] = project_rows[0]["title"]
        if mode == "freeform":
            self._compile_freeform(branch_uid, document_uid, _text, model)
        else:
            self._compile_manuscript(branch_uid, chapter_uid, _text, model,
                                       provenance)
        return self._compile_finish(model, provenance, model["books"],
                                    model["documents"])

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
        chapters = {}
        order = []
        total = {"words": 0, "sentences": 0, "scenes": 0,
                 "accepted_scenes": 0, "gap_scenes": 0}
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
            if row["accepted_content"] is not None:
                content = row["accepted_content"] or ""
                words = len([t for t in tokenize_narrative(content)
                             if not t.isdigit()])
                sentences = len(split_narrative_sentences(content))
                has_text = bool(content.strip())
            chapters[chapter_key]["words"] += words
            chapters[chapter_key]["sentences"] += sentences
            chapters[chapter_key]["scenes"].append({
                "scene_uid": row["scene_uid"],
                "scene_number": row["scene_number"],
                "title": row["scene_title"],
                "has_accepted": has_text,
                "words": words,
                "sentences": sentences,
            })
            total["scenes"] += 1
            total["words"] += words
            total["sentences"] += sentences
            if has_text:
                total["accepted_scenes"] += 1
            else:
                total["gap_scenes"] += 1
        return {"branch_uid": branch_uid, "scope": "accepted_text_only",
                "totals": total, "chapters": order}

    def _acl_allows_record(self, rec, pov_char, participants=None):
        """Return True when POV ACL allows reading this ledger record.

        No POV means no POV filter (author/editor context). The helper combines
        can_inject + can_narrate; callers keep any record-type-specific guards.
        """
        if pov_char is None:
            return True
        ok, _ = self.acl.can_inject(rec, pov_char, participants)
        return bool(ok) and bool(self.acl.can_narrate(rec, pov_char))
