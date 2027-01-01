"""Scene/chapter sidecar operations: summaries, arcs, structure, metadata, notes/beats (extracted from writing.py)."""
from .common import *


class WritingSidecarsMixin:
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
