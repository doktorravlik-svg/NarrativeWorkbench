"""Fail-closed retrieval boundary; host supplies canonical authorization and content."""
from dataclasses import dataclass
from typing import Callable, Mapping, Iterable

from .hybrid_retrieval import reciprocal_rank_fusion


def _identity(value):
    return isinstance(value, str) and bool(value.strip())


@dataclass(frozen=True)
class RetrievalScope:
    branch_uid: str
    pov_uid: str
    revision: int

    def __post_init__(self):
        if not _identity(self.branch_uid) or not _identity(self.pov_uid):
            raise ValueError("branch and POV required")
        if type(self.revision) is not int or self.revision < 0:
            raise ValueError("invalid revision")


@dataclass(frozen=True)
class SourceRef:
    uid: str
    branch_uid: str
    source_revision: str

    def __post_init__(self):
        if not all(_identity(v) for v in (self.uid, self.branch_uid, self.source_revision)):
            raise ValueError("invalid source identity")


@dataclass(frozen=True)
class AuthorizedSource:
    """Authorization and revision identity, not source text."""
    ref: SourceRef


@dataclass(frozen=True)
class MaterializedSource:
    ref: SourceRef
    text: str
    channels: tuple[str, ...]


def _authorized(scope, ref, authorize):
    if not isinstance(ref, SourceRef) or ref.branch_uid != scope.branch_uid:
        return False
    result = authorize(scope, ref)
    return isinstance(result, AuthorizedSource) and result.ref == ref


def fuse_authorized(scope: RetrievalScope, rankings: Mapping[str, Iterable[SourceRef]],
                    authorize: Callable[[RetrievalScope, SourceRef], AuthorizedSource | None],
                    *, limit=20):
    """Check canonical authorization before channel ranks or output limit.

    A UID with conflicting revisions is discarded entirely. No source content
    or rejection reason is exposed. Callback failures propagate, never fail open.
    """
    if not isinstance(scope, RetrievalScope):
        raise TypeError("invalid scope")
    if type(limit) is not int or not 0 <= limit <= 100:
        raise ValueError("invalid limit")
    if not limit:
        return ()
    by_uid = {}
    conflicts = set()
    approved = {}
    for channel in sorted(rankings):
        approved[channel] = []
        for ref in rankings[channel]:
            if not isinstance(ref, SourceRef):
                continue
            prior = by_uid.setdefault(ref.uid, ref)
            if prior != ref:
                conflicts.add(ref.uid)
                continue
            if ref.uid in conflicts or not _authorized(scope, ref, authorize):
                continue
            approved[channel].append(ref.uid)
    allowed = {uid for values in approved.values() for uid in values} - conflicts
    fused = reciprocal_rank_fusion(approved, allowed, limit=limit)
    return tuple((by_uid[c.uid], c.channels) for c in fused)


def materialize_authorized(scope, candidates, authorize, read_current):
    """Recheck authorization and exact revision; read_current must atomically
    enforce scope/revision at its storage boundary and return text or None.
    Never refill from unvalidated candidates after a stale result.
    """
    if not isinstance(scope, RetrievalScope):
        raise TypeError("invalid scope")
    output = []
    seen = set()
    for ref, channels in candidates:
        if not isinstance(ref, SourceRef) or ref.uid in seen:
            continue
        seen.add(ref.uid)
        if not _authorized(scope, ref, authorize):
            continue
        text = read_current(scope, ref)
        if text is None:
            continue
        if not isinstance(text, str):
            raise TypeError("materializer must return text or None")
        output.append(MaterializedSource(ref, text, tuple(channels)))
    return tuple(output)
