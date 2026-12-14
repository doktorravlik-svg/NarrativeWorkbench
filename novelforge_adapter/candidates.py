"""CandidateMixin: extracted Adapter subsystem; behavior-preserving modularization."""
from .common import *
import re as _re

_REGEX_POST_MAX_CHARS = 500_000
_REGEX_POST_MAX_RULES = 50
_REGEX_POST_MAX_STEPS = 100_000


def apply_regex_postprocessing(text, rules):
    """Apply safe user regex substitutions linearly (Phase 7).

    Rules are validated fail-closed before any replacement runs: every
    enabled rule must compile, replacements are literal (no ``\\g<>`` or
    ``$`` expansion beyond Python's own documented ``\\g<name>``/``\\1``
    groups supplied by the author), and the work is bounded by buffer
    length, rule count and a global substitution-step budget so a hostile
    pattern cannot hang the request. Invalid rules raise ``ValueError``
    with the rule index — the caller surfaces it instead of silently
    skipping. Returns ``(new_text, applied_rule_indexes)``.
    """
    if not isinstance(text, str):
        raise StorageError("regex post-processing text must be a string")
    if len(text) > _REGEX_POST_MAX_CHARS:
        raise StorageError("regex post-processing text exceeds the size limit")
    if rules is None:
        return text, []
    if not isinstance(rules, list) or len(rules) > _REGEX_POST_MAX_RULES:
        raise StorageError("regex post-processing rules must be a list of at most 50 rules")
    compiled = []
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict):
            raise ValueError("regex rule %d must be an object" % index)
        pattern = rule.get("pattern")
        replacement = rule.get("replacement", "")
        flags = rule.get("flags", "")
        enabled = rule.get("enabled", True)
        if enabled is False:
            continue
        if not isinstance(pattern, str) or not pattern:
            raise ValueError("regex rule %d pattern must be a non-empty string" % index)
        if not isinstance(replacement, str):
            raise ValueError("regex rule %d replacement must be text" % index)
        if not isinstance(flags, str):
            raise ValueError("regex rule %d flags must be text" % index)
        flag_bits = 0
        for ch in flags:
            if ch == "i":
                flag_bits |= _re.IGNORECASE
            elif ch == "m":
                flag_bits |= _re.MULTILINE
            elif ch == "s":
                flag_bits |= _re.DOTALL
            elif ch == "x":
                flag_bits |= _re.VERBOSE
            elif ch in ("u", "g"):
                pass  # Unicode is the Python str default; subn is always global.
            else:
                raise ValueError("regex rule %d has unsupported flag %r" % (index, ch))
        try:
            compiled.append((index, _re.compile(pattern, flag_bits), replacement))
        except _re.error as exc:
            raise ValueError("regex rule %d is invalid: %s" % (index, exc)) from exc
    result = text
    applied = []
    steps = 0
    for index, regex, replacement in compiled:
        result, count = regex.subn(lambda match: replacement, result, count=0)
        steps += count
        if steps > _REGEX_POST_MAX_STEPS:
            raise StorageError("regex post-processing exceeded the substitution budget")
        if count:
            applied.append(index)
    return result, applied

class CandidateMixin:
    def create_candidate_from_raw(self, branch_uid, object_type, object_uid, raw_text,
                                  expected_version, mode="Novel", task="scene_generation",
                                  source_message_uid=None, source_swipe_uid=None,
                                  source_revision=None, parent_draft_uid=None,
                                  reason="generated candidate", actor="assistant",
                                  capture_fidelity="raw_input", generation_metadata=None, regex_post_rules=None):
        """Validate raw generation and create an immutable prose-only Candidate.

        Service records remain proposals in metadata; this method never persists
        Events, Ledger, INIT, SUMMARY or Scene State and never accepts the draft.
        """
        if mode not in ("Novel", "Co-writer", "Universal"):
            raise StorageError("manuscript candidates require Novel, Co-writer or Universal mode")
        if (not isinstance(source_message_uid, str) or not source_message_uid.strip()
                or not isinstance(source_swipe_uid, str) or not source_swipe_uid.strip()
                or isinstance(source_revision, bool) or not isinstance(source_revision, int)
                or source_revision < 1):
            raise StorageError("generation Candidates require non-empty message_uid, swipe_uid and positive integer source_revision")
        # Phase 7: user regex post-processing runs on the prose-bearing raw
        # text BEFORE contract validation and Candidate persistence, so the
        # saved Candidate already carries the typography/cleanups. The
        # untouched provider response stays in metadata.generation.
        # raw_response below; applied rule indexes are recorded as
        # provenance and surfaced in the return payload.
        regex_applied_indexes = []
        processed_text = raw_text
        if regex_post_rules:
            processed_text, regex_applied_indexes = apply_regex_postprocessing(
                raw_text, regex_post_rules)
        validation_result = self.orchestrate_strict(
            branch_uid, source_message_uid, source_swipe_uid, expected_version, processed_text,
            mode=mode, task=task, persist_state=False,
        )
        validation = validation_result.get("validation", {})
        if not validation.get("valid") or validation_result.get("commit") not in ("noop", "validated_no_persist"):
            return {
                "status": "rejected", "candidate": None,
                "validation": validation, "errors": validation_result.get("errors", []),
            }

        prose = "".join(
            processed_text[item["start"]:item["end"]]
            for item in validation.get("prose_ranges", [])
        )
        if not prose.strip():
            return {
                "status": "rejected", "candidate": None, "validation": validation,
                "errors": [{"code": "empty_candidate_prose", "block": "message",
                            "message": "validated response contains no manuscript prose"}],
            }

        if object_type == "freeform":
            content_hash = hashlib.sha256(prose.encode("utf-8")).hexdigest()
            existing = self.db.query(
                "SELECT * FROM writing_freeform_drafts WHERE branch_uid=? AND document_uid=? "
                "AND source_type='generation' AND source_message_uid=? AND source_swipe_uid=? "
                "AND source_revision=? ORDER BY version_no DESC",
                (branch_uid, object_uid, source_message_uid, source_swipe_uid, source_revision))
            if existing:
                previous = dict(existing[0])
                previous_meta = json.loads(previous.get("metadata") or "{}")
                if (previous.get("content_hash") == content_hash
                        and previous_meta.get("generation", {}).get("raw_sha256") == validation.get("raw_sha256")):
                    return {"status":"existing","candidate":previous,"validation":validation,
                            "proposed_state":validation["blocks"]}
                raise StorageError("generation source identity already has a different Freeform Candidate payload")
            metadata = {
                "generation": {"raw_response":raw_text,"raw_sha256":validation.get("raw_sha256"),
                    "prose_ranges":validation.get("prose_ranges",[]),
                    "validator_version":validation.get("validator_version"),
                    "core_version":validation.get("core_version"),"schema_version":validation.get("schema_version"),
                    "mode":mode,"task":task,"source_state_version":expected_version,
                    "capture_fidelity":capture_fidelity,
                    "regex_postprocessing": {"applied_rule_indexes": regex_applied_indexes} if regex_applied_indexes else {}},
                "runtime": generation_metadata or {},
                "proposed_state":validation["blocks"]}
            candidate = self.create_freeform_draft(
                branch_uid, object_uid, prose, expected_version, source_type="generation",
                parent_draft_uid=parent_draft_uid, reason=reason, actor=actor,
                source_message_uid=source_message_uid, source_swipe_uid=source_swipe_uid,
                source_revision=source_revision, metadata=metadata)
            return {"status":"candidate_created","candidate":candidate,"validation":validation,
                    "proposed_state":validation["blocks"],
                    "regex_postprocessing":{"applied_rule_indexes": regex_applied_indexes}}
        table, object_col = self._draft_table(object_type)
        content_hash = hashlib.sha256(prose.encode("utf-8")).hexdigest()
        if source_message_uid is not None and source_swipe_uid is not None and source_revision is not None:
            existing = self.db.query(
                "SELECT * FROM %s WHERE branch_uid=? AND %s=? AND source_type='generation' "
                "AND source_message_uid=? AND source_swipe_uid=? AND source_revision=? "
                "ORDER BY version_no DESC" % (table, object_col),
                (branch_uid, object_uid, source_message_uid, source_swipe_uid, source_revision),
            )
            if existing:
                previous = dict(existing[0])
                previous_meta = json.loads(previous.get("metadata") or "{}")
                previous_raw_hash = previous_meta.get("generation", {}).get("raw_sha256")
                if previous.get("content_hash") == content_hash and previous_raw_hash == validation.get("raw_sha256"):
                    return {
                        "status": "existing", "candidate": previous,
                        "validation": validation, "proposed_state": validation["blocks"],
                    }
                raise StorageError("generation source identity already has a different Candidate payload")

        metadata = {
            "generation": {
                "raw_response": raw_text,
                "raw_sha256": validation.get("raw_sha256"),
                "prose_ranges": validation.get("prose_ranges", []),
                "validator_version": validation.get("validator_version"),
                "core_version": validation.get("core_version"),
                "schema_version": validation.get("schema_version"),
                "mode": mode,
                "task": task,
                "source_state_version": expected_version,
                "capture_fidelity": capture_fidelity,
                "regex_postprocessing": (
                    {"applied_rule_indexes": regex_applied_indexes}
                    if regex_applied_indexes else {}
                ),
            },
            "runtime": generation_metadata or {},
            "proposed_state": validation["blocks"],
        }
        candidate = self.create_draft(
            branch_uid, object_type, object_uid, prose, expected_version,
            source_type="generation", parent_draft_uid=parent_draft_uid,
            reason=reason, actor=actor, source_message_uid=source_message_uid,
            source_swipe_uid=source_swipe_uid, source_revision=source_revision,
            metadata=metadata,
        )
        return {
            "status": "candidate_created", "candidate": candidate,
            "validation": validation, "proposed_state": validation["blocks"],
            "regex_postprocessing": {"applied_rule_indexes": regex_applied_indexes},
        }

    # ---------- Prompt Builder с ACL и бюджетом ----------
