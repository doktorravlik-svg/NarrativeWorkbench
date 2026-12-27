"""Isolated in-memory FTS5 baseline for retrieval experiments."""
import sqlite3
from typing import Mapping


def _tokens(text):
    # FTS query operators are never accepted from untrusted benchmark text.
    import re
    return re.findall(r"[^\W_]+", text, flags=re.UNICODE)


class SQLiteFTSBaseline:
    def __init__(self, documents: Mapping[str, str]):
        self.db = sqlite3.connect(":memory:")
        try:
            self.db.execute("CREATE VIRTUAL TABLE search_fts USING fts5(uid UNINDEXED, body)")
            self.db.executemany("INSERT INTO search_fts(uid,body) VALUES (?,?)",
                                sorted(documents.items()))
        except BaseException:
            self.db.close()
            raise

    def search(self, query: str, eligible_ids, *, limit=20):
        if limit < 0:
            raise ValueError("limit must be nonnegative")
        if not limit:
            return []
        tokens = _tokens(query)
        if not tokens:
            return []
        expression = " OR ".join('"' + token + '"' for token in tokens)
        # A temporary relational scope avoids SQLite's variable limit and is
        # applied before ORDER/LIMIT, not after retrieving global candidates.
        with self.db:
            self.db.execute("CREATE TEMP TABLE IF NOT EXISTS eligible(uid TEXT PRIMARY KEY) WITHOUT ROWID")
            self.db.execute("DELETE FROM eligible")
            self.db.executemany("INSERT OR IGNORE INTO eligible(uid) VALUES (?)",
                                ((uid,) for uid in eligible_ids))
            return [row[0] for row in self.db.execute(
                "SELECT f.uid FROM search_fts AS f JOIN eligible AS e ON e.uid=f.uid "
                "WHERE search_fts MATCH ? ORDER BY bm25(search_fts), f.uid LIMIT ?",
                (expression, limit))]

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
