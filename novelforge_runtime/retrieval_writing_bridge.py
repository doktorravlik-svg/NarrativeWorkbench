"""Experimental branch-scoped retrieval bridge for accepted writing and summaries.

This bridge is deliberately read-only and is not connected to generation.
Candidate/review/rejected drafts, archived writing objects and stale summaries
are never materialized.
"""
import hashlib
import json

from .retrieval_boundary import AuthorizedSource, RetrievalScope, SourceRef, materialize_authorized


_KINDS = {
    "scene_draft": ("writing_scene_drafts", "scene", "scene_uid"),
    "chapter_draft": ("writing_chapter_drafts", "chapter", "chapter_uid"),
}
_SUMMARY_KINDS = {"scene_summary": "scene", "chapter_summary": "chapter"}


def _current_scope(adapter, scope):
    rows = adapter.db.query(
        "SELECT state_version FROM branches WHERE branch_uid=?", (scope.branch_uid,))
    return (len(rows) == 1 and type(rows[0]["state_version"]) is int
            and rows[0]["state_version"] == scope.revision)


def _target_active(adapter, scope, object_type, object_uid, accepted_uid):
    if not adapter._writing_object_belongs(scope.branch_uid, object_type, object_uid):
        return False
    state = adapter.db.query(
        "SELECT accepted_draft_uid FROM writing_object_state "
        "WHERE branch_uid=? AND object_type=? AND object_uid=? "
        "AND lifecycle_state='active'",
        (scope.branch_uid, object_type, object_uid))
    if len(state) != 1 or state[0]["accepted_draft_uid"] != accepted_uid:
        return False
    if object_type == "scene":
        placements = adapter.db.query(
            "SELECT chapter_uid FROM writing_scene_placements "
            "WHERE branch_uid=? AND scene_uid=? AND visibility_state='active'",
            (scope.branch_uid, object_uid))
        if len(placements) != 1:
            return False
        chapter = adapter.db.query(
            "SELECT 1 FROM writing_object_state WHERE branch_uid=? "
            "AND object_type='chapter' AND object_uid=? "
            "AND lifecycle_state='tombstoned'",
            (scope.branch_uid, placements[0]["chapter_uid"]))
        if chapter:
            return False
    return True


def _draft(adapter, scope, object_type, object_uid, draft_uid):
    table, owner = (("writing_scene_drafts", "scene_uid") if object_type == "scene"
                    else ("writing_chapter_drafts", "chapter_uid"))
    rows = adapter.db.query(
        "SELECT draft_uid,branch_uid,%s AS object_uid,content,content_hash,status "
        "FROM %s WHERE branch_uid=? AND %s=? AND draft_uid=?" %
        (owner, table, owner),
        (scope.branch_uid, object_uid, draft_uid))
    if len(rows) != 1:
        return None
    row = dict(rows[0])
    if row["status"] != "accepted" or not isinstance(row["content"], str):
        return None
    actual = hashlib.sha256(row["content"].encode("utf-8")).hexdigest()
    if actual != row["content_hash"]:
        return None
    if not _target_active(adapter, scope, object_type, object_uid, draft_uid):
        return None
    source_kind = "scene_draft" if object_type == "scene" else "chapter_draft"
    # The bridge is an egress boundary: accepted/current is necessary but
    # never sufficient without a fresh explicit POV policy.
    if adapter._authorized_writing_source(
            scope.branch_uid, source_kind, draft_uid, scope.pov_uid, None) is None:
        return None
    return row


def _parse_ref(ref):
    if not isinstance(ref, SourceRef):
        return None
    prefix, separator, uid = ref.uid.partition("/")
    if not separator or not uid:
        return None
    if prefix in _KINDS:
        _, object_type, _ = _KINDS[prefix]
        return ("draft", prefix, object_type, uid)
    if prefix in _SUMMARY_KINDS:
        return ("summary", prefix, _SUMMARY_KINDS[prefix], uid)
    return None


def _load(adapter, scope, kind, uid):
    if kind in _KINDS:
        table, object_type, owner = _KINDS[kind]
        rows = adapter.db.query(
            "SELECT %s AS object_uid FROM %s WHERE branch_uid=? AND draft_uid=?" %
            (owner, table), (scope.branch_uid, uid))
        if len(rows) != 1:
            return None
        row = _draft(adapter, scope, object_type, rows[0]["object_uid"], uid)
        if row is None:
            return None
        return row["content"], row["content_hash"]

    if kind in _SUMMARY_KINDS:
        object_type = _SUMMARY_KINDS[kind]
        rows = adapter.db.query(
            "SELECT summary_uid,target_uid,source_draft_uid,source_content_hash,"
            "summary_text,summary_kind,updated_at FROM memory_summaries "
            "WHERE branch_uid=? AND summary_uid=? AND target_type=? AND status='ready'",
            (scope.branch_uid, uid, object_type))
        if len(rows) != 1:
            return None
        summary = dict(rows[0])
        accepted = _draft(adapter, scope, object_type, summary["target_uid"],
                          summary["source_draft_uid"])
        if (accepted is None
                or accepted["content_hash"] != summary["source_content_hash"]
                or not isinstance(summary["summary_text"], str)
                or not summary["summary_text"].strip()):
            return None
        identity = json.dumps(
            [summary["source_draft_uid"], summary["source_content_hash"],
             summary["summary_kind"], summary["summary_text"], summary["updated_at"]],
            ensure_ascii=False, separators=(",", ":"))
        revision = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        return summary["summary_text"], revision
    return None


def resolve_writing_ref(adapter, scope, source_kind, uid):
    """Resolve an accepted scene/chapter draft or current scene/chapter summary."""
    if not isinstance(scope, RetrievalScope):
        raise TypeError("invalid scope")
    if not isinstance(source_kind, str) or (source_kind not in _KINDS and source_kind not in _SUMMARY_KINDS):
        raise ValueError("unsupported writing source kind")
    if not isinstance(uid, str) or not uid:
        raise ValueError("writing source UID required")
    with adapter.db.read_snapshot():
        if not _current_scope(adapter, scope):
            return None
        loaded = _load(adapter, scope, source_kind, uid)
        if loaded is None:
            return None
        return SourceRef(source_kind + "/" + uid, scope.branch_uid, loaded[1])


def materialize_writing(adapter, scope, candidates):
    """Recheck current accepted pointer, lifecycle, placement and source revision.

    The entire batch shares one SQLite read snapshot. A stale branch scope
    returns no content; individually stale or hidden sources are dropped.
    """
    if not isinstance(scope, RetrievalScope):
        raise TypeError("invalid scope")
    with adapter.db.read_snapshot():
        if not _current_scope(adapter, scope):
            return ()

        def load(s, ref):
            parsed = _parse_ref(ref)
            if parsed is None or ref.branch_uid != s.branch_uid:
                return None
            _, kind, _, uid = parsed
            return _load(adapter, s, kind, uid)

        def authorize(s, ref):
            loaded = load(s, ref)
            if loaded is None or loaded[1] != ref.source_revision:
                return None
            return AuthorizedSource(ref)

        def read_current(s, ref):
            loaded = load(s, ref)
            if loaded is None or loaded[1] != ref.source_revision:
                return None
            return loaded[0]

        return materialize_authorized(scope, candidates, authorize, read_current)
