"""Real SQLite test for the host-side compare-and-read contract, not Adapter integration."""
import sqlite3
import unittest

from novelforge_runtime.retrieval_boundary import (
    RetrievalScope, SourceRef, AuthorizedSource, fuse_authorized, materialize_authorized)


class RetrievalSQLiteFenceTests(unittest.TestCase):
    def test_archive_fork_and_revision_change(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE source(uid TEXT, branch TEXT, revision TEXT, "
                   "active INTEGER, known_by TEXT, body TEXT, PRIMARY KEY(uid, branch))")
        db.executemany("INSERT INTO source VALUES (?,?,?,?,?,?)", [
            ("a", "main", "1", 1, "mira", "main current"),
            ("a", "fork", "1", 1, "mira", "fork private"),
            ("b", "main", "1", 1, "mira", "archived"),
            ("c", "main", "1", 1, "other", "secret"),
        ])
        scope = RetrievalScope("main", "mira", 1)
        a, b, c = [SourceRef(x, "main", "1") for x in "abc"]
        def read(s, r):
            row = db.execute("SELECT body FROM source WHERE uid=? AND branch=? "
                "AND revision=? AND active=1 AND known_by=?", 
                (r.uid, s.branch_uid, r.source_revision, s.pov_uid)).fetchone()
            return row[0] if row else None
        def authorize(s, r):
            return AuthorizedSource(r) if read(s, r) is not None else None
        candidates = fuse_authorized(scope, {"fts": [c, a, b]}, authorize)
        db.execute("UPDATE source SET revision='2', body='new' WHERE uid='a' AND branch='main'")
        db.execute("UPDATE source SET active=0 WHERE uid='b' AND branch='main'")
        self.assertEqual(materialize_authorized(scope, candidates, authorize, read), ())
        db.execute("UPDATE source SET revision='1', active=1 WHERE uid='b' AND branch='main'")
        self.assertEqual([x.text for x in materialize_authorized(scope, candidates, authorize, read)],
                         ["archived"])
