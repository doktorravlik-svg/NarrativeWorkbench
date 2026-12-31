"""Writing audit / author-notes scan methods (extracted from writing.py)."""
from .common import *


class WritingAuditMixin:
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
