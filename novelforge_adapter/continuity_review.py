"""Deterministic checks over explicitly declared scene-continuity metadata."""
from .common import *


class DeclaredContinuityMixin:
    @staticmethod
    def _continuity_metadata(raw):
        try:
            value = json.loads(raw or "{}")
        except (TypeError, ValueError):
            return {}
        if not isinstance(value, dict):
            return {}
        block = value.get("continuity_review", {})
        return block if isinstance(block, dict) else {}

    @staticmethod
    def _continuity_metadata_issue(raw):
        """Diagnose malformed persisted declarations without guessing their meaning."""
        if raw in (None, ""):
            return None
        try:
            value = json.loads(raw)
        except (TypeError, ValueError):
            return "scene metadata is not valid JSON"
        if not isinstance(value, dict):
            return "scene metadata root must be an object"
        if "continuity_review" not in value:
            return None
        block = value.get("continuity_review")
        if not isinstance(block, dict):
            return "continuity_review must be an object"
        allowed = {"requires", "establishes", "requires_presence", "establishes_presence",
                   "arrivals", "departures", "requires_events", "establishes_events", "event_links"}
        for category, items in block.items():
            if category not in allowed:
                return "unsupported continuity category: " + str(category)
            if not isinstance(items, list):
                return category + " must be a list"
            for item in items:
                if not isinstance(item, dict):
                    return category + " entries must be objects"
                field = ("event_id" if category in ("requires_events", "establishes_events", "event_links")
                         else "fact_id" if category in ("requires", "establishes") else "location_uid")
                if category not in ("requires_events", "establishes_events", "event_links"):
                    character = item.get("character_uid")
                    if not isinstance(character, str) or not character.strip():
                        return category + " entry is missing character_uid"
                required = item.get(field)
                if not isinstance(required, str) or not required.strip():
                    return category + " entry is missing " + field
                if category == "event_links":
                    for optional in ("character_uid", "location_uid", "story_time", "relationship"):
                        value = item.get(optional)
                        if value is not None and (not isinstance(value, str) or not value.strip()):
                            return "event_links " + optional + " must be non-empty text when supplied"
                    if item.get("relationship") and item["relationship"] not in (
                        "involves", "occurs_at", "time_anchor", "related_to"
                    ):
                        return "event_links relationship is unsupported"
                    if not any(
                        isinstance(item.get(key), str) and item[key].strip()
                        for key in ("character_uid", "location_uid", "story_time")
                    ):
                        return "event_links entry must reference a character, location or story_time"
        return None

    @staticmethod
    def _knowledge_keys(items):
        keys = set()
        if not isinstance(items, list):
            return keys
        for item in items:
            if not isinstance(item, dict):
                continue
            character, fact = item.get("character_uid"), item.get("fact_id")
            if isinstance(character, str) and character.strip() and isinstance(fact, str) and fact.strip():
                keys.add((character.strip(), fact.strip()))
        return keys

    @staticmethod
    def _presence_keys(items):
        keys = set()
        if not isinstance(items, list):
            return keys
        for item in items:
            if not isinstance(item, dict):
                continue
            character, location = item.get("character_uid"), item.get("location_uid")
            if isinstance(character, str) and character.strip() and isinstance(location, str) and location.strip():
                keys.add((character.strip(), location.strip()))
        return keys

    def save_continuity_metadata(self, branch_uid, scene_uid, continuity, expected_version):
        """Persist author-declared continuity metadata with optimistic concurrency."""
        if not isinstance(continuity, dict):
            raise StorageError("continuity metadata must be a JSON object")
        allowed = {"requires", "establishes", "requires_presence", "establishes_presence", "arrivals", "departures", "requires_events", "establishes_events", "event_links"}
        if set(continuity) - allowed:
            raise StorageError("unsupported continuity metadata keys")
        for key in allowed:
            if key in continuity and not isinstance(continuity[key], list):
                raise StorageError(key + " must be a list")
        for key in ("requires", "establishes", "requires_presence", "establishes_presence", "arrivals", "departures", "requires_events", "establishes_events", "event_links"):
            for item in continuity.get(key, []):
                if not isinstance(item, dict):
                    raise StorageError(key + " entries must be objects")
                if key in ("requires_events", "establishes_events", "event_links"):
                    field = "event_id"
                elif key in ("requires", "establishes"):
                    field = "fact_id"
                else:
                    field = "location_uid"
                if key not in ("requires_events", "establishes_events", "event_links"):
                    if not isinstance(item.get("character_uid"), str) or not item["character_uid"].strip():
                        raise StorageError(key + " entries require character_uid")
                if not isinstance(item.get(field), str) or not item[field].strip():
                    raise StorageError(key + " entries require " + field)
                if key == "event_links":
                    for optional in ("character_uid", "location_uid", "story_time", "relationship"):
                        value = item.get(optional)
                        if value is not None and (not isinstance(value, str) or not value.strip()):
                            raise StorageError("event_links " + optional + " must be non-empty text when supplied")
                    if not any(item.get(name) for name in ("character_uid", "location_uid", "story_time")):
                        raise StorageError("event_links entries must link a character, location or story_time")
                    if item.get("relationship") and item["relationship"] not in ("involves", "occurs_at", "time_anchor", "related_to"):
                        raise StorageError("event_links relationship is unsupported")
        if not self._writing_object_belongs(branch_uid, "scene", scene_uid):
            raise StorageError("scene does not belong to branch story")
        self.db.begin()
        try:
            # writing_object_state has an AFTER INSERT/UPDATE trigger that
            # advances branches.state_version. Use a guarded no-op UPDATE as
            # the atomic compare-and-set, then let that trigger perform the
            # single version increment for the actual metadata mutation.
            if self.db.exec("UPDATE branches SET state_version=state_version "
                            "WHERE branch_uid=? AND state_version=?",
                            (branch_uid, expected_version)).rowcount != 1:
                raise VersionConflict("branch state changed")
            rows = self.db.query(
                "SELECT metadata FROM writing_object_state WHERE branch_uid=? AND object_type='scene' "
                "AND object_uid=? AND lifecycle_state='active'", (branch_uid, scene_uid))
            metadata = {}
            if rows:
                try:
                    metadata = json.loads(rows[0]["metadata"] or "{}")
                except (TypeError, ValueError):
                    metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            # An exact repeat is a true no-op: do not touch the state row,
            # updated_at, branch version trigger, or downstream observers.
            if rows and metadata.get("continuity_review") == continuity:
                result = self.get_writing_target(branch_uid, "scene", scene_uid)
                self.db.commit()
                return result
            metadata["continuity_review"] = continuity
            self.db.exec(
                "INSERT INTO writing_object_state "
                "(branch_uid,object_type,object_uid,status,outline_text,metadata,updated_at) "
                "VALUES (?,'scene',?,'drafting','',?,?) "
                "ON CONFLICT(branch_uid,object_type,object_uid) DO UPDATE SET "
                "metadata=excluded.metadata,updated_at=excluded.updated_at",
                (branch_uid, scene_uid, json.dumps(metadata, ensure_ascii=False), now_ts()))
            # The writing_object_state trigger advances state_version exactly once.
            result = self.get_writing_target(branch_uid, "scene", scene_uid)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def review_declared_continuity(self, branch_uid, scene_uid):
        """Compare declared knowledge/presence prerequisites with earlier scenes in the same book."""
        if not self._writing_object_belongs(branch_uid, "scene", scene_uid):
            raise StorageError("scene does not belong to branch story")
        rows = self.db.query(
            "SELECT s.scene_uid,s.order_index,s.scene_number,st.metadata "
            "FROM writing_scenes s "
            "JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid "
            "JOIN writing_books b ON b.book_uid=c.book_uid "
            "LEFT JOIN writing_object_state st ON st.object_type='scene' "
            "AND st.object_uid=s.scene_uid AND st.branch_uid=? AND st.lifecycle_state='active' "
            # Phase 7 slice 5: merged-away scenes (tombstoned in this branch)
            # never establish facts/presence for later scenes.
            "AND NOT EXISTS (SELECT 1 FROM writing_object_state ts WHERE ts.branch_uid=? "
            "AND ts.object_type='scene' AND ts.object_uid=s.scene_uid "
            "AND ts.lifecycle_state='tombstoned') "
            "WHERE b.book_uid=(SELECT c2.book_uid FROM writing_scenes s2 "
            "JOIN writing_chapters c2 ON c2.chapter_uid=s2.chapter_uid WHERE s2.scene_uid=?) "
            "ORDER BY c.order_index,c.chapter_number,c.chapter_uid,s.order_index,s.scene_uid",
            (branch_uid, branch_uid, scene_uid))
        current_index = next((i for i, row in enumerate(rows) if row["scene_uid"] == scene_uid), None)
        if current_index is None:
            raise StorageError("scene not found in its book")
        established_facts, established_events = set(), set()
        fact_sources, event_sources, presence_sources = {}, {}, {}
        # Presence is a set of explicitly declared current locations per character.
        # This permits simultaneous/multi-location scenes without inventing travel.
        presence_state = {}
        presence_known = set()
        metadata_issues = []
        for row in rows[:current_index]:
            issue = self._continuity_metadata_issue(row["metadata"])
            if issue:
                metadata_issues.append({"scene_uid": row["scene_uid"], "message": issue})
            block = self._continuity_metadata(row["metadata"])
            for key in self._knowledge_keys(block.get("establishes")):
                established_facts.add(key)
                fact_sources[key] = row["scene_uid"]
            for event_id in self._event_keys(block.get("establishes_events")):
                established_events.add(event_id)
                event_sources[event_id] = row["scene_uid"]
            for character_uid, location_uid in self._presence_keys(block.get("establishes_presence")):
                presence_known.add(character_uid)
                presence_state.setdefault(character_uid, set()).add(location_uid)
                presence_sources[(character_uid, location_uid)] = row["scene_uid"]
            for character_uid, location_uid in self._presence_keys(block.get("departures")):
                presence_known.add(character_uid)
                presence_state.setdefault(character_uid, set()).discard(location_uid)
                presence_sources.pop((character_uid, location_uid), None)
            for character_uid, location_uid in self._presence_keys(block.get("arrivals")):
                presence_known.add(character_uid)
                presence_state.setdefault(character_uid, set()).add(location_uid)
                presence_sources[(character_uid, location_uid)] = row["scene_uid"]
        current_row = rows[current_index]
        current_issue = self._continuity_metadata_issue(current_row["metadata"])
        current = self._continuity_metadata(current_row["metadata"])
        findings = [{
            "severity": "warning", "code": "declared_continuity_metadata_malformed",
            "message": issue["message"] + "; continuity checks using this scene's declarations may be incomplete.",
            "source_refs": {"scene_uid": issue["scene_uid"]},
            "evidence": {"scene_uid": issue["scene_uid"], "metadata_issue": issue["message"]},
        } for issue in metadata_issues]
        if current_issue:
            findings.append({
                "severity": "warning", "code": "declared_continuity_metadata_malformed",
                "message": current_issue + "; declarations in this scene were not interpreted.",
                "source_refs": {"scene_uid": scene_uid},
                "evidence": {"scene_uid": scene_uid, "metadata_issue": current_issue},
            })
        history_incomplete = bool(metadata_issues)
        for character_uid, fact_id in sorted(self._knowledge_keys(current.get("requires"))):
            if (character_uid, fact_id) not in established_facts:
                findings.append({
                    "severity": "info" if history_incomplete else "warning",
                    "code": "declared_knowledge_state_unknown_due_to_malformed_metadata" if history_incomplete else "declared_knowledge_prerequisite_unmet",
                    "message": "A scene requires character knowledge not established in an earlier scene in this book.",
                    "source_refs": {"scene_uid": scene_uid, "character_uid": character_uid,
                                    "fact_id": fact_id, "searched_scope": "earlier_scenes_in_same_book"},
                    "evidence": {"requirement": {"character_uid": character_uid, "fact_id": fact_id},
                                 "establishing_scene_uid": fact_sources.get((character_uid, fact_id))},
                })
        for character_uid, location_uid in sorted(self._presence_keys(current.get("requires_presence"))):
            known_locations = presence_state.get(character_uid, set())
            if character_uid not in presence_known:
                findings.append({
                    "severity": "info", "code": "declared_presence_state_unknown",
                    "message": "No earlier scene declares a current location for this character; presence cannot be verified.",
                    "source_refs": {"scene_uid": scene_uid, "character_uid": character_uid,
                                    "location_uid": location_uid, "searched_scope": "earlier_scenes_in_same_book"},
                    "evidence": {"requirement": {"character_uid": character_uid, "location_uid": location_uid},
                                 "known_locations": []},
                })
            elif location_uid not in known_locations and history_incomplete:
                findings.append({
                    "severity": "info", "code": "declared_presence_state_unknown_due_to_malformed_metadata",
                    "message": "Earlier scene metadata is malformed, so the character's declared location cannot be verified.",
                    "source_refs": {"scene_uid": scene_uid, "character_uid": character_uid,
                                    "location_uid": location_uid, "searched_scope": "earlier_scenes_in_same_book"},
                    "evidence": {"requirement": {"character_uid": character_uid, "location_uid": location_uid}},
                })
            elif location_uid not in known_locations:
                findings.append({
                    "severity": "warning", "code": "declared_presence_prerequisite_unmet",
                    "message": "A scene requires a character at a location that is not among their currently declared locations.",
                    "source_refs": {"scene_uid": scene_uid, "character_uid": character_uid,
                                    "location_uid": location_uid, "searched_scope": "earlier_scenes_in_same_book"},
                    "evidence": {"requirement": {"character_uid": character_uid, "location_uid": location_uid},
                                 "known_locations": sorted(known_locations),
                                 "location_sources": {loc: presence_sources.get((character_uid, loc))
                                                      for loc in sorted(known_locations)}},
                })
        for event_id in sorted(self._event_keys(current.get("requires_events"))):
            if event_id not in established_events:
                findings.append({
                    "severity": "info" if history_incomplete else "warning",
                    "code": "declared_event_state_unknown_due_to_malformed_metadata" if history_incomplete else "declared_event_prerequisite_unmet",
                    "message": "A scene requires an event not established in an earlier scene in this book.",
                    "source_refs": {"scene_uid": scene_uid, "event_id": event_id,
                                    "searched_scope": "earlier_scenes_in_same_book"},
                    "evidence": {"requirement": {"event_id": event_id},
                                 "establishing_scene_uid": event_sources.get(event_id)},
                })
        # Validate current-scene departures against the state before this scene.
        for character_uid, location_uid in sorted(self._presence_keys(current.get("departures"))):
            if character_uid not in presence_known:
                findings.append({
                    "severity": "info", "code": "declared_departure_state_unknown",
                    "message": "A departure is declared, but no earlier location state exists to validate it.",
                    "source_refs": {"scene_uid": scene_uid, "character_uid": character_uid,
                                    "location_uid": location_uid},
                    "evidence": {"departure": {"character_uid": character_uid, "location_uid": location_uid}},
                })
            elif location_uid not in presence_state.get(character_uid, set()) and history_incomplete:
                findings.append({
                    "severity": "info", "code": "declared_departure_state_unknown_due_to_malformed_metadata",
                    "message": "Earlier scene metadata is malformed, so this departure cannot be validated.",
                    "source_refs": {"scene_uid": scene_uid, "character_uid": character_uid,
                                    "location_uid": location_uid},
                    "evidence": {"departure": {"character_uid": character_uid, "location_uid": location_uid}},
                })
            elif location_uid not in presence_state.get(character_uid, set()):
                findings.append({
                    "severity": "warning", "code": "declared_departure_without_presence",
                    "message": "A scene declares departure from a location where the character was not declared present.",
                    "source_refs": {"scene_uid": scene_uid, "character_uid": character_uid,
                                    "location_uid": location_uid},
                    "evidence": {"departure": {"character_uid": character_uid, "location_uid": location_uid},
                                 "known_locations": sorted(presence_state.get(character_uid, set()))},
                })
        resulting_presence = {key: sorted(value) for key, value in presence_state.items() if value}
        for character_uid, location_uid in self._presence_keys(current.get("departures")):
            resulting_presence.setdefault(character_uid, [])
            resulting_presence[character_uid] = [x for x in resulting_presence[character_uid] if x != location_uid]
        for character_uid, location_uid in (self._presence_keys(current.get("arrivals")) | self._presence_keys(current.get("establishes_presence"))):
            resulting_presence.setdefault(character_uid, [])
            if location_uid not in resulting_presence[character_uid]:
                resulting_presence[character_uid].append(location_uid)
                resulting_presence[character_uid].sort()
        return {"scene_uid": scene_uid, "findings": findings,
                "scope": "author_declared_metadata_only", "natural_language_inference": False,
                "earlier_scene_count": current_index, "declared_presence_after_scene": resulting_presence}

    @staticmethod
    def _event_keys(items):
        keys = set()
        if not isinstance(items, list):
            return keys
        for item in items:
            if isinstance(item, dict):
                event_id = item.get("event_id")
                if isinstance(event_id, str) and event_id.strip():
                    keys.add(event_id.strip())
        return keys

    def _branch_scene_rows(self, branch_uid, book_uid=None):
        """Read ordered scene declarations for one branch; no prose or cross-branch inference."""
        if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
            raise StorageError("unknown branch")
        params = [branch_uid, branch_uid, branch_uid, branch_uid]
        book_filter = ""
        if book_uid:
            belongs = self.db.query(
                "SELECT 1 FROM writing_books b JOIN writing_projects p ON p.project_uid=b.project_uid "
                "JOIN branches br ON br.story_uid=p.story_uid WHERE br.branch_uid=? AND b.book_uid=?",
                (branch_uid, book_uid))
            if not belongs:
                raise StorageError("book does not belong to branch story")
            book_filter = " AND b.book_uid=?"
        if self.db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
            params = [branch_uid]
            if book_uid:
                params.append(book_uid)
            return [dict(row) for row in self.db.query(
                "SELECT s.scene_uid,s.title AS scene_title,"
                "ROW_NUMBER() OVER(PARTITION BY pl.chapter_uid ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid) AS scene_number,"
                "ROW_NUMBER() OVER(PARTITION BY pl.chapter_uid ORDER BY pl.sort_key COLLATE BINARY,pl.scene_uid)-1 AS scene_order,"
                "s.pov_uid,s.location_uid,s.story_time_anchor,pl.chapter_uid AS chapter_uid,"
                "c.title AS chapter_title,c.chapter_number,c.order_index AS chapter_order,"
                "b.book_uid,b.title AS book_title,b.order_index AS book_order,"
                "pl.sort_key AS scene_sort_key,st.metadata "
                "FROM writing_scene_placements pl JOIN writing_scenes s ON s.scene_uid=pl.scene_uid "
                "JOIN writing_chapters c ON c.chapter_uid=pl.chapter_uid "
                "JOIN writing_books b ON b.book_uid=c.book_uid "
                "JOIN writing_projects p ON p.project_uid=b.project_uid "
                "LEFT JOIN writing_object_state st ON st.branch_uid=pl.branch_uid "
                "AND st.object_type='scene' AND st.object_uid=s.scene_uid AND st.lifecycle_state='active' "
                "WHERE pl.branch_uid=? AND pl.visibility_state<>'tombstoned' "
                "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc WHERE tc.branch_uid=pl.branch_uid "
                "AND tc.object_type='chapter' AND tc.object_uid=pl.chapter_uid AND tc.lifecycle_state='tombstoned')"
                + book_filter +
                " ORDER BY b.order_index,c.order_index,pl.sort_key COLLATE BINARY,s.scene_uid",
                tuple(params))]
        return [dict(row) for row in self.db.query(
            "SELECT s.scene_uid,s.title AS scene_title,s.scene_number,s.order_index AS scene_order,"
            "s.pov_uid,s.location_uid,s.story_time_anchor,c.chapter_uid,c.title AS chapter_title,c.chapter_number,"
            "c.order_index AS chapter_order,b.book_uid,b.title AS book_title,b.order_index AS book_order,st.metadata "
            "FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid "
            "JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid "
            "JOIN branches br ON br.story_uid=p.story_uid "
            "LEFT JOIN writing_object_state st ON st.branch_uid=? AND st.object_type='scene' "
            "AND st.object_uid=s.scene_uid AND st.lifecycle_state='active' "
            "AND NOT EXISTS (SELECT 1 FROM writing_object_state ts WHERE ts.branch_uid=? "
            "AND ts.object_type='scene' AND ts.object_uid=s.scene_uid AND ts.lifecycle_state='tombstoned') "
            "AND NOT EXISTS (SELECT 1 FROM writing_object_state tc WHERE tc.branch_uid=? "
            "AND tc.object_type='chapter' AND tc.object_uid=c.chapter_uid AND tc.lifecycle_state='tombstoned') "
            "WHERE br.branch_uid=?" + book_filter +
            " ORDER BY b.order_index,c.order_index,s.order_index,s.scene_uid", tuple(params))]

    def get_continuity_index(self, branch_uid):
        """Return a deterministic, branch-scoped index of explicitly declared mention targets."""
        with self.db.lock:
            rows = self._branch_scene_rows(branch_uid)
            collections = {"characters": {}, "locations": {}, "events": {}, "facts": {}}
            metadata_issues = []

            def add(kind, identifier, row, extra=None):
                if not isinstance(identifier, str) or not identifier.strip():
                    return
                identifier = identifier.strip()
                item = collections[kind].setdefault(identifier, {
                    "id": identifier, "label": identifier, "source_refs": []
                })
                source = {
                    "scene_uid": row["scene_uid"], "scene_title": row["scene_title"],
                    "chapter_uid": row["chapter_uid"], "chapter_title": row["chapter_title"],
                    "story_time": row.get("story_time_anchor"),
                }
                if source not in item["source_refs"]:
                    item["source_refs"].append(source)
                if extra:
                    for key, value in extra.items():
                        if value is not None and key not in item:
                            item[key] = value

            for row in rows:
                if row.get("pov_uid"):
                    add("characters", row["pov_uid"], row)
                if row.get("location_uid"):
                    add("locations", row["location_uid"], row)
                issue = self._continuity_metadata_issue(row.get("metadata"))
                if issue:
                    metadata_issues.append({"scene_uid": row["scene_uid"], "message": issue})
                block = self._continuity_metadata(row.get("metadata"))
                for category in ("requires", "establishes"):
                    for item in block.get(category, []) if isinstance(block.get(category), list) else []:
                        if not isinstance(item, dict):
                            continue
                        add("characters", item.get("character_uid"), row)
                        add("facts", item.get("fact_id"), row, {"character_uid": item.get("character_uid")})
                for category in ("requires_presence", "establishes_presence", "arrivals", "departures"):
                    for item in block.get(category, []) if isinstance(block.get(category), list) else []:
                        if not isinstance(item, dict):
                            continue
                        add("characters", item.get("character_uid"), row)
                        add("locations", item.get("location_uid"), row)
                for category in ("requires_events", "establishes_events", "event_links"):
                    for item in block.get(category, []) if isinstance(block.get(category), list) else []:
                        if not isinstance(item, dict):
                            continue
                        add("events", item.get("event_id"), row)
                        add("characters", item.get("character_uid"), row)
                        add("locations", item.get("location_uid"), row)

            result = {
                "branch_uid": branch_uid,
                "scope": "explicit_scene_metadata_and_author_declared_continuity",
                "natural_language_inference": False,
                "metadata_issues": metadata_issues,
            }
            for kind, items in collections.items():
                result[kind] = [items[key] for key in sorted(items)]
            return result

    def get_character_location_timeline(self, branch_uid, character_uid, book_uid=None):
        # Keep the multi-query projection on one consistent SQLite snapshot.
        with self.db.lock:
            return self._get_character_location_timeline_locked(branch_uid, character_uid, book_uid)

    def _get_character_location_timeline_locked(self, branch_uid, character_uid, book_uid=None):
        """Project author-declared arrivals, departures and presence with exact scene provenance."""
        if not isinstance(character_uid, str) or not character_uid.strip():
            raise StorageError("character_uid is required")
        rows = self._branch_scene_rows(branch_uid, book_uid=book_uid)
        state, known, timeline = set(), False, []
        metadata_issues = []
        for row in rows:
            issue = self._continuity_metadata_issue(row.get("metadata"))
            if issue:
                metadata_issues.append({"scene_uid": row["scene_uid"], "message": issue})
            block = self._continuity_metadata(row.get("metadata"))
            evidence = []
            for category, verb in (("establishes_presence", "presence_established"),
                                   ("arrivals", "arrived"), ("departures", "departed")):
                for char, location in sorted(self._presence_keys(block.get(category))):
                    if char != character_uid:
                        continue
                    if category == "departures":
                        if known:
                            state.discard(location)
                    else:
                        known = True
                        state.add(location)
                    evidence.append({"declaration": category, "action": verb, "location_uid": location})
            if evidence:
                timeline.append({
                    "scene_uid": row["scene_uid"], "scene_title": row["scene_title"],
                    "chapter_uid": row["chapter_uid"], "chapter_title": row["chapter_title"],
                    "book_uid": row["book_uid"], "book_title": row["book_title"],
                    "story_time_anchor": row.get("story_time_anchor"), "evidence": evidence,
                    "locations_after_scene": sorted(state), "location_state_known": known,
                    "source_ref": {"type": "scene_continuity_declaration", "scene_uid": row["scene_uid"]},
                })
        return {"branch_uid": branch_uid, "character_uid": character_uid, "book_uid": book_uid,
                "scope": "explicit_scene_declarations_only", "natural_language_inference": False,
                "current_locations": sorted(state), "location_state_known": known,
                "location_state_complete": not metadata_issues, "metadata_issues": metadata_issues,
                "timeline": timeline}

    def get_event_link_timeline(self, branch_uid, event_id=None):
        with self.db.lock:
            return self._get_event_link_timeline_locked(branch_uid, event_id)

    def _get_event_link_timeline_locked(self, branch_uid, event_id=None):
        """List explicit event-to-scene/character/location/story-time links in this branch."""
        rows = self._branch_scene_rows(branch_uid)
        links = []
        metadata_issues = []
        for row in rows:
            issue = self._continuity_metadata_issue(row.get("metadata"))
            if issue:
                metadata_issues.append({"scene_uid": row["scene_uid"], "message": issue})
            block = self._continuity_metadata(row.get("metadata"))
            for category in ("requires_events", "establishes_events", "event_links"):
                items = block.get(category, [])
                if not isinstance(items, list):
                    continue
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    current_id = item.get("event_id")
                    if not isinstance(current_id, str) or not current_id.strip():
                        continue
                    if event_id and current_id != event_id:
                        continue
                    links.append({
                        "event_id": current_id, "link_type": category,
                        "character_uid": item.get("character_uid"), "location_uid": item.get("location_uid"),
                        "story_time": item.get("story_time") or row.get("story_time_anchor"),
                        "relationship": item.get("relationship"),
                        "scene_uid": row["scene_uid"], "scene_title": row["scene_title"],
                        "chapter_uid": row["chapter_uid"], "chapter_title": row["chapter_title"],
                        "book_uid": row["book_uid"], "book_title": row["book_title"],
                        "scene_story_time_anchor": row.get("story_time_anchor"),
                        "source_ref": {"type": "scene_continuity_declaration", "scene_uid": row["scene_uid"]},
                    })
        return {"branch_uid": branch_uid, "event_id": event_id,
                "scope": "explicit_event_declarations_only", "natural_language_inference": False,
                "link_count": len(links), "links": links,
                "metadata_issues": metadata_issues}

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
        has_placements = bool(self.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"))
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
            has_placements = bool(self.db.query(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"))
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

    def analyze_writing_impact(self, branch_uid, target_type, target_uid):
        # Reviews and report classification must observe the same branch snapshot.
        with self.db.lock:
            return self._analyze_writing_impact_locked(branch_uid, target_type, target_uid)

    def _analyze_writing_impact_locked(self, branch_uid, target_type, target_uid):
        """Read-only impact preview for continuity checks and saved reports after an earlier edit."""
        if target_type not in ("scene", "chapter"):
            raise StorageError("impact target_type must be scene or chapter")
        if not self._writing_object_belongs(branch_uid, target_type, target_uid):
            raise StorageError("impact target does not belong to branch story")
        rows = self._branch_scene_rows(branch_uid)
        target_rows = [r for r in rows if (r["scene_uid"] == target_uid if target_type == "scene"
                                           else r["chapter_uid"] == target_uid)]
        if not target_rows:
            raise StorageError("impact target has no scenes in this branch")
        first = target_rows[0]
        book_rows = [r for r in rows if r["book_uid"] == first["book_uid"]]
        first_index = next(i for i, r in enumerate(book_rows) if r["scene_uid"] == first["scene_uid"])
        affected = book_rows[first_index:]
        continuity = []
        for row in affected:
            review = self.review_declared_continuity(branch_uid, row["scene_uid"])
            continuity.append({
                "scene_uid": row["scene_uid"], "scene_title": row["scene_title"],
                "chapter_uid": row["chapter_uid"], "chapter_title": row["chapter_title"],
                "story_time_anchor": row.get("story_time_anchor"),
                "finding_count": len(review["findings"]), "findings": review["findings"],
                "recomputed_read_only": True,
            })
        reports = self.list_agent_reports(branch_uid, limit=200)
        impacted_reports = []
        affected_ids = {r["scene_uid"] for r in affected}
        changed_ids = ({target_uid} if target_type == "scene" else
                       {r["scene_uid"] for r in target_rows})
        for report in reports:
            source_target = report.get("target_uid")
            source_type = report.get("target_type")
            has_source_candidate = bool(report.get("source_draft_uid"))
            direct = ((source_type == target_type and source_target == target_uid) or
                      (target_type == "chapter" and source_type == "scene" and source_target in changed_ids))
            def references_scene(value):
                if isinstance(value, str):
                    return value in changed_ids
                if isinstance(value, dict):
                    return any(references_scene(k) or references_scene(v) for k, v in value.items())
                if isinstance(value, (list, tuple)):
                    return any(references_scene(item) for item in value)
                return False
            referenced = references_scene(report.get("context_source_refs") or [])
            downstream_source = (has_source_candidate and source_target in affected_ids
                                 and source_target not in changed_ids)
            stale = bool(report.get("stale"))
            impact = ("direct_source" if direct else "context_reference" if referenced else
                      "downstream_source" if downstream_source else
                      "branch_scope_unknown" if stale else "not_stale")
            impacted_reports.append({
                "report_uid": report["report_uid"], "role_id": report["role_id"],
                "created_at": report["created_at"], "stale": stale,
                "stale_reasons": report.get("stale_reasons", []), "impact": impact,
                "source_draft_uid": report.get("source_draft_uid"),
                "target_type": source_type, "target_uid": source_target,
            })
        return {
            "branch_uid": branch_uid, "target_type": target_type, "target_uid": target_uid,
            "scope": "same_book_from_target_scene_forward", "read_only": True,
            "mutates_manuscript": False, "mutates_canon": False, "model_called": False,
            "affected_scene_count": len(affected), "continuity": continuity, "reports": impacted_reports,
            "report_counts": {
                "direct_source": sum(1 for r in impacted_reports if r["impact"] == "direct_source"),
                "context_reference": sum(1 for r in impacted_reports if r["impact"] == "context_reference"),
                "downstream_source": sum(1 for r in impacted_reports if r["impact"] == "downstream_source"),
                "branch_scope_unknown": sum(1 for r in impacted_reports if r["impact"] == "branch_scope_unknown"),
                "not_stale": sum(1 for r in impacted_reports if r["impact"] == "not_stale"),
            },
        }

