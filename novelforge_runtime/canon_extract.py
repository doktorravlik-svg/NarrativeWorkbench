"""Post-Accept Canon Extract and LLM Canon Extractor (Phase 5).

Two strictly separate paths, never mixed:
1. deterministic post-Accept parsing of an already-validated Candidate
   (``metadata.proposed_state``) via the adapter — no model call, runs after
   the Accept transaction has committed, fail-soft (``extract_after_accept``);
2. an explicit LLM extractor over an accepted Candidate's prose, run as a
   separate web background job (``/api/canon-extract``) — never inside the
   Accept path. Its output is validated record-by-record and only ever
   becomes pending Canon Proposals (``approve -> apply`` stays mandatory).

Both paths are strictly opt-in: by default nothing runs implicitly.
"""
import json
import re

MAX_CANON_EXTRACT_RECORDS = 100
MAX_CANON_EXTRACT_TEXT_CHARS = 200000

CANON_EXTRACTOR_INSTRUCTION = (
    "You extract durable manuscript facts from the supplied accepted Candidate "
    "text into Canon Proposal records. Return ONLY a JSON array of record "
    "objects (no markdown fences, no commentary) or an empty array [] when "
    "nothing durable was established. Keys are strictly English and fixed: "
    "type, id, field, scope, ref, was, now, cause, when, certainty, status "
    "(plus source, known_by, reveal_condition only where the rules below say "
    "so). scope is one of immutable/mutable/transient; certainty is one of "
    "confirmed/inferred/rumor/unknown/disputed/disproved; status is one of "
    "active/superseded/retracted. ref must look like E123. Values of now, "
    "cause, when and entity identifiers stay in the language of the "
    "manuscript; reuse existing entity ids listed in the context instead of "
    "inventing new spellings. Only report facts the prose actually "
    "establishes; never invent missing facts. For secret/knowledge/clue "
    "records include source, and for secret also reveal_condition and a "
    "non-empty known_by list."
)


def _canon_extract_flag(adapter, branch_uid):
    resolve = getattr(adapter, "resolve_canon_extract_after_accept", None)
    if resolve is None:
        return False
    try:
        return bool(resolve(branch_uid))
    except Exception:
        return False


def extract_after_accept(adapter, branch_uid, target_type, target_uid, draft_uid,
                         state_version, actor="standalone_ui", force=False):
    """Fail-soft deterministic post-Accept extraction from proposed_state.

    Returns a small status dict; never raises. Disabled (default) and
    ``force=False`` return ``{"enabled": False}`` without touching proposals.
    A parse/validation failure is reported, never rolled back into Accept
    (the Accept transaction has already committed by design).
    """
    if not force and not _canon_extract_flag(adapter, branch_uid):
        return {"enabled": False, "created": [], "count": 0, "existing": 0}
    try:
        result = adapter.create_canon_proposals_from_candidate(
            branch_uid, target_type, target_uid, draft_uid,
            state_version, actor=actor)
        return {"enabled": True, "ok": True,
                "created": result.get("created", []),
                "count": result.get("count", 0),
                "existing": result.get("existing", 0),
                "skipped": result.get("skipped", "")}
    except Exception as exc:  # fail-soft: Accept already committed
        return {"enabled": True, "ok": False,
                "error": "%s: %s" % (type(exc).__name__, exc),
                "created": [], "count": 0, "existing": 0}



def _extract_json_array(text):
    """Pull the first JSON array out of a model reply (fence-aware)."""
    if not isinstance(text, str):
        return None
    stripped = text.strip()
    candidates = []
    fenced = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", stripped,
                       re.DOTALL | re.IGNORECASE)
    if fenced:
        candidates.append(fenced.group(1))
    candidates.append(stripped)
    start = stripped.find("[")
    end = stripped.rfind("]")
    if start >= 0 and end > start:
        candidates.append(stripped[start:end + 1])
    for candidate in candidates:
        try:
            value = json.loads(candidate)
        except (ValueError, TypeError):
            continue
        if isinstance(value, list):
            return value
    return None


def _load_candidate(adapter, branch_uid, target_type, target_uid, draft_uid):
    if target_type == "freeform":
        drafts = adapter.list_freeform_drafts(branch_uid, target_uid)
    elif target_type in ("scene", "chapter"):
        drafts = adapter.list_drafts(branch_uid, target_type, target_uid)
    else:
        raise ValueError("target_type must be freeform, scene or chapter")
    for item in drafts:
        if item.get("draft_uid") == draft_uid:
            return item
    raise ValueError("source Candidate does not belong to this branch and target")


def run_llm_canon_extract(runtime, adapter, branch_uid, target_type, target_uid,
                          draft_uid, prompt="", cancel_event=None):
    """LLM extraction over one accepted Candidate; proposals only, no Canon."""
    if target_type not in ("freeform", "scene", "chapter"):
        raise ValueError("target_type must be freeform, scene or chapter")
    candidate = _load_candidate(adapter, branch_uid, target_type, target_uid, draft_uid)
    if candidate.get("status") not in ("accepted", "candidate", "review"):
        raise ValueError("Canon Extract requires an accepted Candidate (or candidate/review)")
    aliases = []
    story_aliases = getattr(adapter, "story_aliases", None)
    if story_aliases is not None:
        try:
            aliases = story_aliases(branch_uid, str(candidate.get("content") or "")) or []
        except Exception:
            aliases = []
    text = str(candidate.get("content") or "")
    if len(text) > MAX_CANON_EXTRACT_TEXT_CHARS:
        text = text[:MAX_CANON_EXTRACT_TEXT_CHARS]
    system = CANON_EXTRACTOR_INSTRUCTION
    if aliases:
        system += ("\nExisting entity identifiers already used in this branch "
                   "(reuse these exact ids): "
                   + ", ".join(str(a) for a in aliases[:50]))
    user = ("Extract durable facts from this accepted Candidate "
            "(target_type=%s; target_uid=%s; draft_uid=%s).\n"
            "<candidate_text>\n%s\n</candidate_text>"
            % (target_type, target_uid, draft_uid, text))
    if prompt and str(prompt).strip():
        user += "\n\nAuthor focus (optional): " + str(prompt).strip()[:2000]
    if cancel_event is not None and cancel_event.is_set():
        raise ValueError("canon extract cancelled before provider request")
    profile = dict(getattr(runtime, "profile", {}) or {})
    try:
        temperature = float(profile.get("temperature", 0.2) or 0.2)
    except (TypeError, ValueError):
        temperature = 0.2
    profile["temperature"] = min(temperature, 0.3)
    raw = runtime.client.chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        model=runtime.model, profile=profile, stream=False,
        cancel_event=cancel_event)
    if cancel_event is not None and cancel_event.is_set():
        raise ValueError("canon extract cancelled")
    records = _extract_json_array(raw)
    if records is None:
        return {"created": [], "count": 0, "existing": 0, "rejected": [],
                "parse_error": "provider reply did not contain a JSON array of records"}
    records = records[:MAX_CANON_EXTRACT_RECORDS]
    validate = getattr(adapter, "_validate_canon_records", None)
    rejected = []
    valid = []
    for index, record in enumerate(records):
        try:
            if validate is not None:
                validate([record])
            else:
                verdict, detail = adapter.validator.validate_update(record, False)
                if verdict != "accept":
                    raise ValueError(detail)
            valid.append(record)
        except Exception as exc:
            rejected.append({"index": index, "error": str(exc)})
    if valid:
        version = adapter.get_state_version(branch_uid)
        result = adapter.create_canon_proposals_from_records(
            branch_uid, target_type, target_uid, draft_uid, valid, version,
            actor="canon_extractor")
    else:
        result = {"created": [], "count": 0, "existing": 0}
    return {"created": result.get("created", []), "count": result.get("count", 0),
            "existing": result.get("existing", 0), "rejected": rejected,
            "state_version": adapter.get_state_version(branch_uid)}
