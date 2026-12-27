"""Pure SillyTavern-compatible World Info activation shared by runtime and dry-run.

This module deliberately has no Adapter, database, provider, or ACL dependency.
Callers must build scan text only from data already authorized for the active POV.
"""
from __future__ import annotations

import hashlib
import json

from .state_conditions import ConditionValidationError, evaluate_state_condition


def _valid_scan_depth(value, fallback):
    if isinstance(value, bool) or not isinstance(value, int):
        value = fallback
    if isinstance(value, bool) or not isinstance(value, int):
        value = 4
    return max(0, min(value, 100))


def evaluate_character_filter(character_filter, *, character="", tags=(), persona=""):
    """Evaluate the SillyTavern 1.20 character/tag/persona filter contract."""
    if character_filter is None or character_filter == []:
        return True
    if not isinstance(character_filter, list):
        return False
    if not isinstance(tags, (list, tuple, set)) or any(not isinstance(tag, str) for tag in tags):
        return False
    active_tags = set(tags)
    valid_types = {"character", "tag", "persona"}
    valid_states = {"oneOf", "required", "excluded"}
    for item in character_filter:
        if (not isinstance(item, dict) or item.get("type") not in valid_types
                or item.get("state") not in valid_states
                or not isinstance(item.get("name"), str) or not item["name"]):
            return False
    def matches(item):
        if item["type"] == "character":
            return bool(character) and item["name"] == character
        if item["type"] == "persona":
            return bool(persona) and item["name"] == persona
        return item["name"] in active_tags
    excluded = [x for x in character_filter if x["state"] == "excluded"]
    required = [x for x in character_filter if x["state"] == "required"]
    one_of = [x for x in character_filter if x["state"] == "oneOf"]
    if any(matches(x) for x in excluded):
        return False
    if not all(matches(x) for x in required):
        return False
    return not one_of or any(matches(x) for x in one_of)

def _entry_matches(entry, book_scan_depth, scan_texts):
    def match(key):
        if not isinstance(key, str) or not key.strip():
            return False
        needle = key.strip()
        depth = _valid_scan_depth(entry.get("scanDepth"), book_scan_depth)
        messages = scan_texts[-depth:] if depth else ()
        for message in messages:
            message = str(message)
            if entry.get("caseSensitive"):
                if needle in message:
                    return True
            elif needle.casefold() in message.casefold():
                return True
        return False

    primary = entry.get("key") or []
    if not isinstance(primary, (list, tuple)):
        primary = []
    if not primary:
        return False
    primary_hit = any(match(key) for key in primary)
    if not primary_hit or not entry.get("selective"):
        return primary_hit

    secondary = entry.get("keysecondary") or []
    if not isinstance(secondary, (list, tuple)) or not secondary:
        return primary_hit
    logic = entry.get("selectiveLogic")
    if isinstance(logic, bool) or not isinstance(logic, int):
        logic = 0
    hits = [match(key) for key in secondary]
    if logic == 3:  # AND_ALL
        return all(hits)
    if logic == 1:  # NOT_ALL
        return not all(hits)
    if logic == 2:  # NOT_ANY
        return not any(hits)
    return any(hits)  # AND_ANY (default)


def evaluate_world_info_activation(world_info, scan_texts, *, state_snapshot=None, allowed_paths=frozenset()):
    """Return deterministic per-entry dry-run decisions without mutating input."""
    if not isinstance(world_info, dict) or not isinstance(world_info.get("entries"), list):
        return []
    texts = [str(item) for item in (scan_texts or [])]
    book_depth = world_info.get("scanDepth")
    if isinstance(book_depth, bool) or not isinstance(book_depth, int):
        book_depth = 4
    decisions = []
    entries = [entry for entry in world_info["entries"] if isinstance(entry, dict)]
    entries.sort(key=lambda entry: (
        entry.get("order", 100)
        if isinstance(entry.get("order"), int) and not isinstance(entry.get("order"), bool)
        else 100
    ))
    for entry in entries:
        uid = entry.get("uid")
        condition = entry.get("state_condition")
        condition_ok = True
        if "state_condition" in entry:
            try:
                condition_ok = evaluate_state_condition(condition, {} if state_snapshot is None else state_snapshot, allowed_paths)["matched"]
            except (ConditionValidationError, TypeError, ValueError):
                condition_ok = False
        if not evaluate_character_filter(
                entry.get("characterFilter"),
                character=state_snapshot.get("character", "") if isinstance(state_snapshot, dict) else "",
                tags=state_snapshot.get("tags", ()) if isinstance(state_snapshot, dict) else (),
                persona=state_snapshot.get("persona", "") if isinstance(state_snapshot, dict) else ""):
            reason = "character_filter_mismatch"
        elif entry.get("disable"):
            reason = "disabled"
        elif not isinstance(entry.get("content"), str) or not entry["content"].strip():
            reason = "empty_content"
        elif not condition_ok:
            reason = "state_condition_false_or_invalid"
        elif entry.get("constant"):
            reason = "constant"
        elif _entry_matches(entry, book_depth, texts):
            reason = "keyword_match"
        else:
            reason = "no_match"
        decisions.append({
            "uid": uid,
            "order": entry.get("order") if isinstance(entry.get("order"), int)
                     and not isinstance(entry.get("order"), bool) else 100,
            "activated": reason in ("constant", "keyword_match"),
            "reason": reason,
            "content": entry.get("content", "") if reason in ("constant", "keyword_match") else "",
        })
    return decisions


def select_world_info_entries(world_info, scan_texts, **state):
    """The single activation path used by Context Builder and dry-run."""
    return [
        decision for decision in evaluate_world_info_activation(world_info, scan_texts, **state)
        if decision["activated"]
    ]


def dry_run_world_info(world_info, scan_texts, **state):
    """Explain activation using the exact same evaluator as production selection."""
    return evaluate_world_info_activation(world_info, scan_texts, **state)


def world_info_source_digest(entry):
    """Hash the host-owned identity and exact text covered by its ACL envelope."""
    uid = entry.get("uid")
    content = entry.get("content")
    if (isinstance(uid, bool) or not isinstance(uid, (str, int))
            or (isinstance(uid, str) and not uid.strip()) or not isinstance(content, str)):
        return None
    payload = json.dumps([uid, content], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def authorize_world_info_entry(entry, acl, pov_uid, participants=None):
    """Validate a host-supplied per-entry ACL envelope; never infer legacy access."""
    if not isinstance(entry, dict) or acl is None or not isinstance(pov_uid, str) or not pov_uid.strip():
        return False
    policy = entry.get("source_policy")
    if not isinstance(policy, dict):
        return False
    revision, host_revision = policy.get("policy_revision"), policy.get("host_revision")
    entry_host_revision = entry.get("host_revision")
    known_by, visibility, role = policy.get("known_by"), policy.get("visibility"), policy.get("epistemic_role")
    if (type(revision) is not int or revision < 1
            or not isinstance(host_revision, str) or not host_revision.strip()
            or type(entry_host_revision) is not int or entry_host_revision < 1
            or host_revision != str(entry_host_revision)
            or policy.get("source_uid") != entry.get("uid")
            or policy.get("source_hash") != world_info_source_digest(entry)
            or visibility not in ("character", "author_only")
            or role not in ("unspecified", "world_fact", "character_belief", "rumor", "author_knowledge")
            or ((visibility == "author_only") != (role == "author_knowledge"))
            or not isinstance(known_by, list)
            or any(not isinstance(x, str) or not x.strip() for x in known_by)
            or len(set(known_by)) != len(known_by)):
        return False
    if visibility == "author_only" or (role in ("character_belief", "rumor") and not known_by):
        return False
    record = dict(policy, rec_type="writing_source")
    allowed, _ = acl.can_inject(record, pov_uid, participants)
    return bool(allowed and acl.can_narrate(record, pov_uid))


def select_authorized_world_info_entries(world_info, scan_texts, *, acl, pov_uid,
                                         participants=None, **state):
    """Production selection: authorize host entries before activation or content egress."""
    if not isinstance(world_info, dict) or not isinstance(world_info.get("entries"), list):
        return []
    authorized = [entry for entry in world_info["entries"]
                  if authorize_world_info_entry(entry, acl, pov_uid, participants)]
    return select_world_info_entries(dict(world_info, entries=authorized), scan_texts, **state)
