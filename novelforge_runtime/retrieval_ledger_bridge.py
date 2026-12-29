"""Experimental ledger-only host bridge. Not connected to generation."""
from .retrieval_boundary import AuthorizedSource, RetrievalScope, SourceRef, materialize_authorized


def _current_scope(adapter, scope):
    rows = adapter.db.query("SELECT state_version FROM branches WHERE branch_uid=?",
                            (scope.branch_uid,))
    return bool(rows) and type(rows[0]["state_version"]) is int and rows[0]["state_version"] == scope.revision


def _row(adapter, scope, ref, participants):
    if ref.branch_uid != scope.branch_uid:
        return None
    rows = adapter.db.query(
        "SELECT * FROM ledger WHERE branch_uid=? AND record_uid=? "
        "AND lifecycle_state='active' AND assertion_status='active' AND record_version=?",
        (scope.branch_uid, ref.uid, ref.source_revision))
    if len(rows) != 1:
        return None
    rec = dict(rows[0])
    ok, _ = adapter.acl.can_inject(rec, scope.pov_uid, participants)
    if not ok or not adapter.acl.can_narrate(rec, scope.pov_uid):
        return None
    return rec


def resolve_ledger_ref(adapter, scope, uid, participants=()):
    """Return only a visible active ledger identity in one read snapshot."""
    if not isinstance(scope, RetrievalScope):
        raise TypeError("invalid scope")
    if not isinstance(uid, str) or not uid:
        raise ValueError("ledger UID required")
    participants = tuple(participants)
    with adapter.db.read_snapshot():
        if not _current_scope(adapter, scope):
            return None
        rows = adapter.db.query(
            "SELECT record_version FROM ledger WHERE branch_uid=? AND record_uid=? "
            "AND lifecycle_state='active' AND assertion_status='active'",
            (scope.branch_uid, uid))
        if len(rows) != 1:
            return None
        ref = SourceRef(uid, scope.branch_uid, str(rows[0]["record_version"]))
        return ref if _row(adapter, scope, ref, participants) is not None else None


def materialize_ledger(adapter, scope, candidates, participants=()):
    """Compare scope version, source version, lifecycle and ACL in one snapshot.

    The snapshot covers the complete batch. A stale scope returns no content.
    This bridge only supports ledger now_value strings, not scenes, summaries,
    drafts, arbitrary payloads or production generation.
    """
    if not isinstance(scope, RetrievalScope):
        raise TypeError("invalid scope")
    participants = tuple(participants)
    with adapter.db.read_snapshot():
        if not _current_scope(adapter, scope):
            return ()
        def authorize(s, ref):
            return AuthorizedSource(ref) if _row(adapter, s, ref, participants) is not None else None
        def read_current(s, ref):
            rec = _row(adapter, s, ref, participants)
            if rec is None:
                return None
            value = rec.get("now_value")
            return value if isinstance(value, str) else None
        return materialize_authorized(scope, candidates, authorize, read_current)
