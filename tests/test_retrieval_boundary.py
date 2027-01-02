import unittest

from novelforge_runtime.retrieval_boundary import (
    RetrievalScope, SourceRef, AuthorizedSource, fuse_authorized, materialize_authorized)


class RetrievalBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.scope = RetrievalScope("branch-a", "pov-mira", 7)
        self.a = SourceRef("a", "branch-a", "r1")
        self.b = SourceRef("b", "branch-a", "r1")
        self.foreign = SourceRef("foreign", "branch-b", "r1")
        self.allowed = {self.a, self.b}
        self.calls = []

    def auth(self, scope, ref):
        self.calls.append((scope, ref))
        return AuthorizedSource(ref) if ref in self.allowed else None

    def test_scope_before_limit_and_duplicate(self):
        secret = SourceRef("secret", "branch-a", "r1")
        rankings = {"fts": [secret] * 100 + [self.foreign, self.a, self.a, self.b],
                    "dense": [secret, self.b]}
        result = fuse_authorized(self.scope, rankings, self.auth, limit=2)
        self.assertEqual({ref.uid for ref, _ in result}, {"a", "b"})
        self.assertNotIn(self.foreign, [ref for _, ref in self.calls])

    def test_conflicting_revision_discarded(self):
        stale = SourceRef("a", "branch-a", "r0")
        result = fuse_authorized(self.scope, {"fts": [self.a, stale, self.b],
                                             "dense": [self.a]}, self.auth)
        self.assertEqual([ref.uid for ref, _ in result], ["b"])

    def test_revoked_source_not_materialized(self):
        candidates = fuse_authorized(self.scope, {"fts": [self.a, self.b]}, self.auth)
        self.allowed.remove(self.a)
        reads = []
        def read(scope, ref):
            reads.append(ref)
            return "visible"
        result = materialize_authorized(self.scope, candidates, self.auth, read)
        self.assertEqual(reads, [self.b])
        self.assertEqual(result[0].text, "visible")

    def test_stale_read_fails_closed_without_refill(self):
        candidates = fuse_authorized(self.scope, {"fts": [self.a, self.b]}, self.auth)
        def read(scope, ref):
            return None if ref == self.a else "current"
        result = materialize_authorized(self.scope, candidates, self.auth, read)
        self.assertEqual([item.ref for item in result], [self.b])

    def test_truthy_non_contract_does_not_authorize(self):
        self.assertEqual(fuse_authorized(self.scope, {"fts": [self.a]},
                         lambda scope, ref: True), ())
        self.assertEqual(fuse_authorized(self.scope, {"fts": [self.a]},
                         lambda scope, ref: AuthorizedSource(self.b)), ())

    def test_callback_exception_propagates(self):
        def broken(scope, ref):
            raise RuntimeError("storage failure")
        with self.assertRaises(RuntimeError):
            fuse_authorized(self.scope, {"fts": [self.a]}, broken)

    def test_scope_and_limit_validation(self):
        with self.assertRaises(ValueError):
            RetrievalScope("branch-a", "", 0)
        with self.assertRaises(ValueError):
            RetrievalScope("branch-a", "pov", True)
        with self.assertRaises(ValueError):
            fuse_authorized(self.scope, {}, self.auth, limit=True)
        self.assertEqual(fuse_authorized(self.scope, {}, self.auth, limit=0), ())

    def test_materializer_contract(self):
        candidates = fuse_authorized(self.scope, {"fts": [self.a]}, self.auth)
        with self.assertRaises(TypeError):
            materialize_authorized(self.scope, candidates, self.auth,
                                   lambda scope, ref: {"text": "wrong shape"})
