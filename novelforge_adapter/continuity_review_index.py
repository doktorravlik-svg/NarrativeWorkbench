"""Continuity index / character-location / event-link timeline methods (extracted from continuity_review.py)."""
from .common import *


class ContinuityIndexMixin:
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

