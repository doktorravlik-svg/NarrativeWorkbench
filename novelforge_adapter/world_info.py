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


RECURSION_MAX_DEPTH = 4


def _turn_state(state_snapshot):
    """Extract an explicit accepted-turn descriptor (never inferred from prose)."""
    if not isinstance(state_snapshot, dict):
        return None
    turn = state_snapshot.get("turn")
    if not isinstance(turn, dict):
        return None
    ordinal = turn.get("ordinal")
    if isinstance(ordinal, bool) or not isinstance(ordinal, int) or ordinal < 0:
        ordinal = None
    seed = turn.get("seed") or turn.get("identity") or turn.get("turn_id")
    if not isinstance(seed, str) or not seed.strip():
        seed = None
    history = turn.get("history")
    hist = {}
    if isinstance(history, dict):
        for key, value in history.items():
            last = value.get("last_activated") if isinstance(value, dict) else value
            if isinstance(last, bool) or not isinstance(last, int) or last < 0:
                continue
            hist[str(key)] = last
    return {"ordinal": ordinal, "seed": seed, "history": hist}


def _turn_gate(entry, uid, turn, *, matched):
    """Deterministic delay/sticky/cooldown/probability gating.

    Returns (decision_override, reason) where decision_override is True/False
    when the turn state decides activation, or None when normal matching wins.
    """
    if turn is None:
        return None, None
    ordinal = turn["ordinal"]

    def _nonneg(value):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return 0
        return value

    sticky = _nonneg(entry.get("sticky"))
    cooldown = _nonneg(entry.get("cooldown"))
    delay = _nonneg(entry.get("delay"))
    if matched and ordinal is not None and delay and ordinal < delay:
        return False, "delayed"
    last = turn["history"].get(str(uid))
    if last is not None and ordinal is not None and ordinal > last:
        delta = ordinal - last
        if sticky and delta <= sticky:
            return True, "sticky_active"
        if cooldown and delta <= sticky + cooldown:
            return False, "cooldown"
    if matched and entry.get("useProbability"):
        probability = _nonneg(entry.get("probability"))
        if probability < 100:
            seed = turn.get("seed")
            if seed is not None:
                digest = hashlib.sha256(("%s|%s" % (seed, uid)).encode("utf-8")).digest()
                roll = int.from_bytes(digest[:4], "big") % 100
                if roll >= probability:
                    return False, "probability_roll"
    return None, None


def _static_block(entry, state_snapshot, allowed_paths):
    uid = entry.get("uid")
    if not evaluate_character_filter(
            entry.get("characterFilter"),
            character=state_snapshot.get("character", "") if isinstance(state_snapshot, dict) else "",
            tags=state_snapshot.get("tags", ()) if isinstance(state_snapshot, dict) else (),
            persona=state_snapshot.get("persona", "") if isinstance(state_snapshot, dict) else ""):
        return "character_filter_mismatch"
    if entry.get("disable"):
        return "disabled"
    if not isinstance(entry.get("content"), str) or not entry.get("content").strip():
        return "empty_content"
    if "state_condition" in entry:
        try:
            ok = evaluate_state_condition(
                entry.get("state_condition"),
                {} if state_snapshot is None else state_snapshot,
                allowed_paths)["matched"]
        except (ConditionValidationError, TypeError, ValueError):
            ok = False
        if not ok:
            return "state_condition_false_or_invalid"
    return None


def evaluate_world_info_activation(world_info, scan_texts, *, state_snapshot=None, allowed_paths=frozenset()):
    """Return deterministic per-entry dry-run decisions without mutating input.

    Turn-scoped semantics (delay/sticky/cooldown/probability) are evaluated only
    when the caller supplies an explicit accepted-turn descriptor under
    ``state_snapshot["turn"]``. Recursion is evaluated only when the book sets
    ``recursiveScanning``; depth is bounded and cycles are stopped by an
    activated-set visited guard.
    """
    if not isinstance(world_info, dict) or not isinstance(world_info.get("entries"), list):
        return []
    texts = [str(item) for item in (scan_texts or [])]
    book_depth = world_info.get("scanDepth")
    if isinstance(book_depth, bool) or not isinstance(book_depth, int):
        book_depth = 4
    entries = [entry for entry in world_info["entries"] if isinstance(entry, dict)]
    entries.sort(key=lambda entry: (
        entry.get("order", 100)
        if isinstance(entry.get("order"), int) and not isinstance(entry.get("order"), bool)
        else 100
    ))
    turn = _turn_state(state_snapshot)
    recursive = bool(world_info.get("recursiveScanning"))
    max_depth = world_info.get("recursionDepth")
    if isinstance(max_depth, bool) or not isinstance(max_depth, int) or not 0 <= max_depth <= 100:
        max_depth = RECURSION_MAX_DEPTH
    static = [_static_block(entry, state_snapshot, allowed_paths) for entry in entries]
    pending = {i for i, reason in enumerate(static) if reason is None}
    activated = {}
    blocked = {}
    pass_texts = list(texts)
    boundary_texts = []
    for depth in range(0, max_depth + 1):
        if not pending:
            break
        added_texts = []
        progressed = False
        for idx in sorted(pending, key=lambda i: (
                entries[i].get("order", 100)
                if isinstance(entries[i].get("order"), int) and not isinstance(entries[i].get("order"), bool)
                else 100)):
            entry = entries[idx]
            uid = entry.get("uid")
            if depth == 0 and entry.get("delayUntilRecursion"):
                continue
            if depth > 0 and entry.get("excludeRecursion"):
                continue
            matched_reason = None
            if entry.get("constant"):
                if depth == 0:
                    matched_reason = "constant"
            elif _entry_matches(entry, book_depth, pass_texts):
                matched_reason = "keyword_match" if depth == 0 else "recursion_match"
            override, gate_reason = _turn_gate(entry, uid, turn, matched=bool(matched_reason))
            if override is False:
                blocked[idx] = gate_reason
                pending.discard(idx)
                progressed = True
                continue
            if override is True:
                activated[idx] = gate_reason
                pending.discard(idx)
                progressed = True
                if recursive and not entry.get("preventRecursion"):
                    content = str(entry.get("content") or "")
                    (added_texts if depth < max_depth else boundary_texts).append(content)
                continue
            if matched_reason:
                activated[idx] = matched_reason
                pending.discard(idx)
                progressed = True
                if recursive and not entry.get("preventRecursion"):
                    content = str(entry.get("content") or "")
                    (added_texts if depth < max_depth else boundary_texts).append(content)
        if added_texts:
            pass_texts.extend(added_texts)
        if depth > 0 and not progressed and not added_texts:
            break
    boundary_scan = pass_texts + boundary_texts
    decisions = []
    for idx, entry in enumerate(entries):
        uid = entry.get("uid")
        if idx in activated:
            reason = activated[idx]
            activated_flag = True
        elif idx in blocked:
            reason = blocked[idx]
            activated_flag = False
        elif static[idx] is not None:
            reason = static[idx]
            activated_flag = False
        else:
            # Recursion depth cap: the entry would match text produced at the
            # last permitted pass, so report the cap instead of silently hiding.
            if (recursive and not entry.get("excludeRecursion")
                    and _entry_matches(entry, book_depth, boundary_scan)):
                reason = "recursion_cap"
            else:
                reason = "no_match"
            activated_flag = False
        decisions.append({
            "uid": uid,
            "order": entry.get("order") if isinstance(entry.get("order"), int)
                     and not isinstance(entry.get("order"), bool) else 100,
            "activated": activated_flag,
            "reason": reason,
            "content": entry.get("content", "") if activated_flag else "",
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
    """Hash the host-owned identity and all activation-relevant entry fields.

    The ACL envelope binds the exact content, keys and activation metadata
    (state_condition, probability, sticky/cooldown/delay, recursion controls,
    order/filters). The envelope itself and the host-owned revision counter are
    excluded so that classifying an entry can compute its own content digest.
    """
    if not isinstance(entry, dict):
        return None
    uid = entry.get("uid")
    if (isinstance(uid, bool) or not isinstance(uid, (str, int))
            or (isinstance(uid, int) and abs(uid) > 9007199254740991)
            or (isinstance(uid, str) and not uid.strip())
            or not isinstance(entry.get("content"), str)):
        return None
    resource = {key: value for key, value in entry.items()
                if key not in ("source_policy", "host_revision")}
    try:
        payload = json.dumps(
            {"uid": uid, "resource": resource},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def validate_world_info_policy_envelope(entry):
    """Return True only for a current, host-shaped, hash-bound policy envelope."""
    if not isinstance(entry, dict):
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
            or type(policy.get("source_uid")) is not type(entry.get("uid"))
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
    return True


def authorize_world_info_entry(entry, acl, pov_uid, participants=None):
    """Validate a host-supplied per-entry ACL envelope; never infer legacy access."""
    if not isinstance(entry, dict) or acl is None or not isinstance(pov_uid, str) or not pov_uid.strip():
        return False
    if not validate_world_info_policy_envelope(entry):
        return False
    record = dict(entry["source_policy"], rec_type="writing_source")
    try:
        allowed, _ = acl.can_inject(record, pov_uid, participants)
        return bool(allowed and acl.can_narrate(record, pov_uid))
    except Exception:
        # ACL failures are denials; never expose content or exception details.
        return False


def select_authorized_world_info_entries(world_info, scan_texts, *, acl, pov_uid,
                                         participants=None, **state):
    """Production selection: authorize host entries before activation or content egress."""
    if not isinstance(world_info, dict) or not isinstance(world_info.get("entries"), list):
        return []
    authorized = [entry for entry in world_info["entries"]
                  if authorize_world_info_entry(entry, acl, pov_uid, participants)]
    return select_world_info_entries(dict(world_info, entries=authorized), scan_texts, **state)


def resolve_native_world_info_pov(*, branch_uid, character_avatar, mappings):
    """Resolve only an explicit branch/avatar binding; never use display names."""
    if (not isinstance(branch_uid, str) or not branch_uid.strip()
            or not isinstance(character_avatar, str) or not character_avatar.strip()
            or not isinstance(mappings, (list, tuple))):
        return None
    matches = [item for item in mappings if isinstance(item, dict)
               and item.get("branch_uid") == branch_uid
               and item.get("character_avatar") == character_avatar]
    if len(matches) != 1:
        return None
    pov = matches[0].get("pov_uid")
    return pov if isinstance(pov, str) and pov.strip() else None


def authorize_native_world_info_batch(*, generation_id, branch_uid, character_avatar,
                                      mappings, books, host_snapshots, acl, participants=None):
    """Reference pre-scan contract; returns authorized entries only, not a provider guard.

    Each book is paired by exact name with a trusted host snapshot. All books are
    validated before any content is returned. UID types are preserved (1 != "1").
    Caller must supply snapshots directly from the trusted host, not browser input.
    """
    def deny(reason):
        return {"generation_id": generation_id, "allowed": False,
                "reason": reason, "books": []}

    if not isinstance(generation_id, str) or not generation_id.strip():
        return deny("generation_identity_missing")
    pov = resolve_native_world_info_pov(branch_uid=branch_uid,
                                       character_avatar=character_avatar,
                                       mappings=mappings)
    if pov is None or acl is None:
        return deny("explicit_pov_mapping_missing")
    if not isinstance(books, list) or not isinstance(host_snapshots, list):
        return deny("host_snapshot_invalid")
    snapshots = {}
    for snapshot in host_snapshots:
        if not isinstance(snapshot, dict):
            return deny("host_snapshot_invalid")
        name, revision, entries = snapshot.get("name"), snapshot.get("host_revision"), snapshot.get("entries")
        if (not isinstance(name, str) or not name.strip() or name in snapshots
                or not isinstance(revision, str) or len(revision) != 64
                or any(c not in "0123456789abcdef" for c in revision)
                or not isinstance(entries, list)
                or type(snapshot.get("entry_count")) is not int
                or snapshot["entry_count"] != len(entries)):
            return deny("host_snapshot_invalid")
        index = {}
        for item in entries:
            if not isinstance(item, dict):
                return deny("host_snapshot_invalid")
            uid, digest = item.get("uid"), item.get("source_hash")
            if (type(uid) not in (str, int) or (isinstance(uid, str) and not uid.strip())
                    or (isinstance(uid, int) and abs(uid) > 9007199254740991)
                    or not isinstance(digest, str) or len(digest) != 64
                    or any(c not in "0123456789abcdef" for c in digest)):
                return deny("host_snapshot_invalid")
            key = (type(uid), uid)
            if key in index:
                return deny("host_snapshot_invalid")
            index[key] = digest
        snapshots[name] = (revision, index)
    selected = []
    seen_books = set()
    for book in books:
        if not isinstance(book, dict):
            return deny("book_invalid")
        name, entries = book.get("name"), book.get("entries")
        if not isinstance(name, str) or name not in snapshots or name in seen_books or not isinstance(entries, list):
            return deny("book_snapshot_mismatch")
        seen_books.add(name)
        revision, index = snapshots[name]
        if len(entries) != len(index):
            return deny("book_snapshot_mismatch")
        approved, seen = [], set()
        for entry in entries:
            if not isinstance(entry, dict):
                return deny("book_snapshot_mismatch")
            uid = entry.get("uid")
            if (type(uid) not in (str, int)
                    or (isinstance(uid, int) and abs(uid) > 9007199254740991)):
                return deny("book_snapshot_mismatch")
            key = (type(uid), uid)
            if key in seen or key not in index or world_info_source_digest(entry) != index[key]:
                return deny("book_snapshot_mismatch")
            seen.add(key)
            if authorize_world_info_entry(entry, acl, pov, participants):
                approved.append(dict(entry))
        selected.append({"name": name, "host_revision": revision, "entries": approved})
    if seen_books != set(snapshots):
        return deny("book_snapshot_mismatch")
    return {"generation_id": generation_id, "allowed": True, "reason": None,
            "pov_uid": pov, "books": selected}



def prepare_native_world_info_batch(*, generation_id, branch_uid, character_avatar,
                                    books, load_mapping, load_host_snapshots,
                                    load_acl, participants=None):
    """Trusted-server preparation with optimistic revalidation; not a dispatch lock."""
    from copy import deepcopy

    def deny(reason):
        return {"generation_id": generation_id, "allowed": False,
                "reason": reason, "books": []}

    def valid(mapping):
        return (isinstance(mapping, dict) and mapping.get("branch_uid") == branch_uid
                and mapping.get("character_avatar") == character_avatar
                and isinstance(mapping.get("pov_uid"), str) and bool(mapping["pov_uid"].strip())
                and type(mapping.get("revision")) is int and mapping["revision"] > 0)

    if not isinstance(generation_id, str) or not generation_id.strip():
        return deny("generation_identity_missing")
    if not all(callable(fn) for fn in (load_mapping, load_host_snapshots, load_acl)):
        return deny("trusted_loader_missing")
    if not isinstance(books, list):
        return deny("book_invalid")
    try:
        candidate = deepcopy(books)
        names = [b.get("name") for b in candidate if isinstance(b, dict)]
        if (len(names) != len(candidate) or any(not isinstance(n, str) or not n.strip() for n in names)
                or len(set(names)) != len(names)):
            return deny("book_invalid")
        mapping = deepcopy(load_mapping(branch_uid, character_avatar))
        if not valid(mapping):
            return deny("explicit_pov_mapping_missing")
        snapshots = deepcopy(load_host_snapshots(tuple(names)))
        acl = load_acl(branch_uid)
        if acl is None:
            return deny("acl_unavailable")
        def authorize(m, s, a):
            return authorize_native_world_info_batch(
                generation_id=generation_id, branch_uid=branch_uid,
                character_avatar=character_avatar, mappings=[m], books=candidate,
                host_snapshots=s, acl=a, participants=deepcopy(participants))
        first = authorize(mapping, snapshots, acl)
        if not first["allowed"]:
            return first
        current_mapping = deepcopy(load_mapping(branch_uid, character_avatar))
        if not valid(current_mapping) or current_mapping != mapping:
            return deny("pov_mapping_changed")
        current_snapshots = deepcopy(load_host_snapshots(tuple(names)))
        if current_snapshots != snapshots:
            return deny("host_snapshot_changed")
        current_acl = load_acl(branch_uid)
        if current_acl is None:
            return deny("acl_unavailable")
        final = authorize(current_mapping, current_snapshots, current_acl)
        if not final["allowed"]:
            return final
        if final != first:
            return deny("authorization_changed")
        return final
    except Exception:
        return deny("trusted_revalidation_failed")
