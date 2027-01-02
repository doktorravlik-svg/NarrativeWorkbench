"""Project metadata, World Info, canon/pinned resolution, author-note methods (extracted from writing.py)."""
from .common import *


class WritingProjectConfigMixin:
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
