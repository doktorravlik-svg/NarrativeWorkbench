"""SearchMixin: full-text narrative search with branch isolation and POV ACL.

The FTS index (fts_narrative) is derived state populated by SQLite triggers.
This mixin only reads it and enforces the three-axis KnowledgeAccessController
so a limited-POV query never leaks secret/knowledge/clue records.
"""
from .common import *
from .morphology import build_fts5_match_query, tokenize_narrative
from .literal_search import literal_contains


class SearchMixin:
    @staticmethod
    def _unclassified_search_source(kind):
        """Non-Ledger FTS entries have no persisted source ACL in Schema 0.2.3.

        Ranking/index presence is not authorization. Keep this gate shared by
        literal and FTS paths until a branch-scoped source-policy resolver exists.
        Unknown kinds also fail closed.
        """
        return kind != "ledger"

    @staticmethod
    def _fts_query(query, lang=None):
        """Build a safe FTS5 MATCH query (zero-dependency multilingual morphology).

        ``lang`` is accepted for API compatibility; the built-in stemmer is
        language-agnostic (script-based) and needs no external data.
        """
        return build_fts5_match_query(query)

    def story_aliases(self, branch_uid, query):
        """Character identifiers referenced by the query (from idempotency keys).

        Lets a search for a short name reach the character's canonical id (e.g.
        "artem" -> "chr_artem") without a separate lexicon table.
        """
        tokens = [t.casefold() for t in tokenize_narrative(query) if len(t) >= 3]
        if not tokens:
            return []
        rows = self.db.query(
            "SELECT idempotency_key FROM ledger WHERE branch_uid=? "
            "AND rec_type='character' AND lifecycle_state='active'", (branch_uid,))
        aliases = []
        for row in rows:
            parts = row["idempotency_key"].split("|")
            if len(parts) < 2 or ":" not in parts[1]:
                continue
            cand = parts[1].split(":", 1)[1]
            if not cand:
                continue
            folded = cand.casefold()
            # Only match when the query token is part of the id (artem -> chr_artem),
            # not the reverse (which makes "tom" match "tomorrow").
            if any(len(tok) >= 4 and tok in folded for tok in tokens) or folded in tokens:
                if cand not in aliases:
                    aliases.append(cand)
        return aliases

    @staticmethod
    def _cjk_trigram_query(query):
        """Build phrase queries for CJK script tokens that support substring matching."""
        def is_cjk(char):
            code = ord(char)
            return (
                0x3400 <= code <= 0x4DBF or 0x4E00 <= code <= 0x9FFF
                or 0xF900 <= code <= 0xFAFF or 0x3040 <= code <= 0x30FF
                or 0x31F0 <= code <= 0x31FF or 0xAC00 <= code <= 0xD7AF
                or 0x1100 <= code <= 0x11FF or 0xA960 <= code <= 0xA97F
                or 0xD7B0 <= code <= 0xD7FF or 0x20000 <= code <= 0x2FA1F)
        tokens = [token for token in tokenize_narrative(query or "") if len(token) >= 3]
        if not any(is_cjk(char) for token in tokens for char in token):
            return None
        # Trigram FTS matches a quoted phrase anywhere in the indexed text;
        # no trailing * (which would restore start-of-token prefix semantics).
        return " AND ".join('"' + token.replace('"', '""') + '"' for token in tokens)

    def _trigram_search_enabled(self):
        rows = self.db.query("SELECT value FROM meta WHERE key='search_trigram_mode'")
        if not rows or rows[0]["value"] != "trigram":
            return False
        return bool(self.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='fts_narrative_trigram'"))


    def _canonical_fts_rows(self, branch_uid):
        """Canonical rows that should be present in the FTS narrative index."""
        rows = []
        for kind, table, uid_col, parent_col, title_col, body_col, predicate in (
            ("scene_draft", "writing_scene_drafts", "draft_uid", "scene_uid", "''", "content", "status='accepted'"),
            ("chapter_draft", "writing_chapter_drafts", "draft_uid", "chapter_uid", "''", "content", "status='accepted'"),
            ("freeform_draft", "writing_freeform_drafts", "draft_uid", "document_uid", "''", "content", "status='accepted'"),
            ("scene_note", "writing_scene_notes", "note_uid", "scene_uid", "note_type", "content", "lifecycle_state='active'"),
            ("ledger", "ledger", "record_uid", "rec_type", "field_path", "now_value", "lifecycle_state='active' AND assertion_status='active'"),
        ):
            sql = (f"SELECT {uid_col} AS source_uid, {parent_col} AS parent_uid, "
                   f"{title_col} AS title, {body_col} AS body FROM {table} "
                   f"WHERE branch_uid=? AND {predicate}")
            for row in self.db.query(sql, (branch_uid,)):
                rows.append({
                    "source_kind": kind,
                    "source_uid": row["source_uid"],
                    "parent_uid": row["parent_uid"],
                    "title": row["title"] or "",
                    "body": row["body"] or "",
                })
        return rows

    def _fts_table_present(self, name):
        return bool(self.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)))

    def inspect_fts_index(self, branch_uid, sample_limit=20):
        """Read-only FTS parity diagnostics against canonical accepted/active rows."""
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
            raise StorageError("unknown branch")
        if isinstance(sample_limit, bool) or not isinstance(sample_limit, int) or not 1 <= sample_limit <= 200:
            raise StorageError("sample_limit must be between 1 and 200")
        canonical = self._canonical_fts_rows(branch_uid)
        expected = {(r["source_kind"], r["source_uid"]): r for r in canonical}

        def _compare_table(table_name):
            present = self._fts_table_present(table_name)
            if not present:
                return {"present": False, "canonical_count": len(expected), "index_count": 0,
                        "missing": [], "orphan": [], "stale": [],
                        "missing_count": len(expected), "orphan_count": 0, "stale_count": 0}
            actual_rows = self.db.query(
                f"SELECT source_kind, source_uid, parent_uid, title, body FROM {table_name} WHERE branch_uid=?",
                (branch_uid,))
            actual = {}
            for row in actual_rows:
                key = (row["source_kind"], row["source_uid"])
                actual[key] = {"source_kind": row["source_kind"], "source_uid": row["source_uid"],
                               "parent_uid": row["parent_uid"], "title": row["title"] or "",
                               "body": row["body"] or ""}
            missing = [k for k in sorted(expected) if k not in actual]
            orphan = [k for k in sorted(actual) if k not in expected]
            stale = []
            for key in sorted(expected):
                if key in actual:
                    exp = expected[key]
                    act = actual[key]
                    if (str(exp["parent_uid"] or "") != str(act["parent_uid"] or "")
                            or str(exp["title"] or "") != str(act["title"] or "")
                            or str(exp["body"] or "") != str(act["body"] or "")):
                        stale.append(key)
            return {
                "present": True,
                "canonical_count": len(expected),
                "index_count": len(actual),
                "missing_count": len(missing),
                "orphan_count": len(orphan),
                "stale_count": len(stale),
                "missing": [{"source_kind": k[0], "source_uid": k[1]} for k in missing[:sample_limit]],
                "orphan": [{"source_kind": k[0], "source_uid": k[1]} for k in orphan[:sample_limit]],
                "stale": [{"source_kind": k[0], "source_uid": k[1]} for k in stale[:sample_limit]],
                "truncated": (len(missing) > sample_limit or len(orphan) > sample_limit or len(stale) > sample_limit),
            }

        primary = _compare_table("fts_narrative")
        trigram = _compare_table("fts_narrative_trigram")
        trigram_enabled = self._trigram_search_enabled()
        healthy = (primary["missing_count"] == 0 and primary["orphan_count"] == 0 and primary["stale_count"] == 0)
        return {
            "branch_uid": branch_uid,
            "read_only": True,
            "fts_narrative": primary,
            "fts_narrative_trigram": trigram,
            "trigram_enabled": trigram_enabled,
            "healthy": healthy,
        }

    def repair_fts_index(self, branch_uid, expected_version, reason=""):
        """Rebuild FTS derived rows for one branch (canonical tables untouched)."""
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if isinstance(expected_version, bool) or not isinstance(expected_version, int) or expected_version < 0:
            raise StorageError("expected_version must be a non-negative integer")
        if not isinstance(reason, str) or not reason.strip():
            raise StorageError("reason is required")
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch changed")
            canonical = self._canonical_fts_rows(branch_uid)
            rebuilt = {"fts_narrative": 0, "fts_narrative_trigram": 0}
            for table in ("fts_narrative", "fts_narrative_trigram"):
                if not self._fts_table_present(table):
                    continue
                self.db.exec(f"DELETE FROM {table} WHERE branch_uid=?", (branch_uid,))
                for row in canonical:
                    self.db.exec(
                        f"INSERT INTO {table}(branch_uid,source_kind,source_uid,parent_uid,title,body) "
                        f"VALUES (?,?,?,?,?,?)",
                        (branch_uid, row["source_kind"], row["source_uid"],
                         row["parent_uid"], row["title"], row["body"]))
                    rebuilt[table] += 1
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return {
            "ok": True,
            "branch_uid": branch_uid,
            "reason": reason.strip(),
            "rebuilt_counts": rebuilt,
            "inspect": self.inspect_fts_index(branch_uid),
        }

    def _literal_narrative_search(self, branch_uid, query, pov_char, participants, kinds, limit):
        """Canonical exact substring scan, deterministic source/UID order, no ranking."""
        if not query or (kinds is not None and not kinds):
            return []
        sources = (
            ("scene_draft", "writing_scene_drafts", "draft_uid", "scene_uid", "''", "content", "status='accepted'"),
            ("chapter_draft", "writing_chapter_drafts", "draft_uid", "chapter_uid", "''", "content", "status='accepted'"),
            ("freeform_draft", "writing_freeform_drafts", "draft_uid", "document_uid", "''", "content", "status='accepted'"),
            ("scene_note", "writing_scene_notes", "note_uid", "scene_uid", "note_type", "content", "lifecycle_state='active'"),
            ("ledger", "ledger", "record_uid", "rec_type", "field_path", "now_value", "lifecycle_state='active' AND assertion_status='active'"),
        )
        results = []
        for kind, table, uid, parent, title, body, predicate in sources:
            if kinds is not None and kind not in kinds:
                continue
            cursor = None
            while len(results) < limit:
                sql = (f"SELECT branch_uid, {uid} AS source_uid, {parent} AS parent_uid, "
                       f"{title} AS title, {body} AS body FROM {table} "
                       f"WHERE branch_uid=? AND {predicate}")
                params = [branch_uid]
                if cursor is not None:
                    sql += f" AND {uid}>?"
                    params.append(cursor)
                sql += f" ORDER BY {uid} LIMIT 128"
                rows = self.db.query(sql, tuple(params))
                if not rows:
                    break
                cursor = rows[-1]["source_uid"]
                for row in rows:
                    if kind != "ledger":
                        canonical = self._authorized_writing_source(branch_uid, kind, row["source_uid"], pov_char, participants)
                        if canonical is None:
                            continue
                        row = canonical
                    if kind == "ledger":
                        records = self.db.query(
                            "SELECT * FROM ledger WHERE branch_uid=? AND record_uid=?",
                            (branch_uid, row["source_uid"]))
                        if not records:
                            continue
                        rec = dict(records[0])
                        ok, _ = self.acl.can_inject(rec, pov_char, participants)
                        if not ok or not self.acl.can_narrate(rec, pov_char):
                            continue
                    title_value = row["title"] or ""
                    body_value = row["body"] or ""
                    body_matches = literal_contains(body_value, query)
                    if not body_matches and not literal_contains(title_value, query):
                        continue
                    # Do not return unrelated body text for a title-only hit.
                    snippet = (body_value if body_matches else title_value)[:240]
                    result = {"branch_uid": row["branch_uid"], "source_kind": kind,
                              "source_uid": row["source_uid"], "parent_uid": row["parent_uid"],
                              "title": title_value, "snippet": snippet}
                    if kind == "ledger":
                        result.update({
                            "rec_type": rec["rec_type"],
                            "certainty": rec.get("certainty"),
                            "assertion_status": rec.get("assertion_status"),
                            "known_by": rec.get("known_by"),
                            "visibility": rec.get("visibility"),
                            "epistemic_role": rec.get("epistemic_role", "unspecified"),
                        })
                    results.append(result)
                    if len(results) >= limit:
                        return results
                if len(rows) < 128:
                    break
        return results

    def search_narrative(self, branch_uid, query, pov_char=None, participants=None,
                         kinds=None, limit=20, lang=None, mode="morphology"):
        """Search and apply all source ACL checks inside one SQLite read snapshot."""
        with self.db.read_snapshot():
            return self._search_narrative_in_snapshot(branch_uid, query, pov_char, participants, kinds, limit, lang, mode)

    def _search_narrative_in_snapshot(self, branch_uid, query, pov_char=None, participants=None,
                         kinds=None, limit=20, lang=None, mode="morphology"):
        """Search accepted drafts, active notes and active Canon facts in one branch.

        Morphology mode ranks by bm25; emitted text is read from canonical storage.
        Literal mode scans canonical records in source/UID order and is unranked.
        Non-Ledger sources require a current branch-scoped policy and canonical FTS parity.\n        Ledger results are filtered through the ACL for the current POV character,
        so secrets the POV does not know are dropped even when their text matched.
        All FTS, canonical-source and ACL reads share the caller snapshot.
        """
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if not isinstance(query, str):
            raise StorageError("search query must be text")
        if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
            raise StorageError("unknown branch")
        if mode not in ("morphology", "literal"):
            raise StorageError("unknown narrative search mode")
        if mode == "literal":
            if kinds is not None and not isinstance(kinds, (str, list, tuple, set)):
                raise StorageError("search kinds must be a string or a collection of strings")
            selected = [kinds] if isinstance(kinds, str) else kinds
            if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
                limit = 20
            with self.db.read_snapshot():
                # Recheck branch inside the same snapshot used by all source
                # pages and ACL reads; an outer transaction remains caller-owned.
                if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
                    raise StorageError("unknown branch")
                return self._literal_narrative_search(
                    branch_uid, query, pov_char, participants, selected, min(limit, 100))
        trigram_query = self._cjk_trigram_query(query) if self._trigram_search_enabled() else None
        fts_table = "fts_narrative_trigram" if trigram_query else "fts_narrative"
        safe = trigram_query or self._fts_query(query, lang=lang)
        if not safe:
            return []
        aliases = [] if trigram_query else self.story_aliases(branch_uid, query)
        if aliases:
            alias_clause = " OR ".join('"' + a.replace('"', '""') + '"*' for a in aliases)
            safe = "(" + safe + ") OR (" + alias_clause + ")"
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            limit = 20
        limit = min(limit, 100)
        clauses = [fts_table + " MATCH ?", "branch_uid = ?"]
        params = [safe, branch_uid]
        if kinds:
            if isinstance(kinds, str):
                kinds = [kinds]
            elif not isinstance(kinds, (list, tuple, set)):
                raise StorageError("search kinds must be a string or a collection of strings")
            kinds = [k for k in kinds if isinstance(k, str) and k]
            if not kinds:
                return []
            clauses.append("source_kind IN (%s)" % ",".join("?" for _ in kinds))
            params.extend(kinds)
        # ACL filtering happens after reading FTS rows. Page through the ranked
        # result set until enough visible hits are found; a fixed 4x over-fetch
        # silently lost public hits whenever more than 4x secrets ranked first.
        page_size = max(40, limit * 4)
        sql = (
            "SELECT branch_uid, source_kind, source_uid, parent_uid, title, "
            "body AS indexed_body "
            "FROM " + fts_table + " WHERE " + " AND ".join(clauses) +
            " ORDER BY bm25(" + fts_table + ", 0, 0, 0, 0, 2.0, 1.0), source_kind, source_uid LIMIT ? OFFSET ?"
        )
        results = []
        offset = 0
        while len(results) < limit:
            rows = self.db.query(sql, tuple(params + [page_size, offset]))
            if not rows:
                break
            # Batch only this ranked page; ACL still evaluates every ledger
            # record independently before its snippet can leave the adapter.
            ledger_ids = list(dict.fromkeys(
                row["source_uid"] for row in rows if row["source_kind"] == "ledger"))
            ledger_by_uid = {}
            for start in range(0, len(ledger_ids), 400):
                batch = ledger_ids[start:start + 400]
                placeholders = ",".join("?" for _ in batch)
                records = self.db.query(
                    "SELECT * FROM ledger WHERE branch_uid=? AND record_uid IN (" +
                    placeholders + ")", (branch_uid, *batch))
                ledger_by_uid.update((rec["record_uid"], dict(rec)) for rec in records)
            for row in rows:
                if row["source_kind"] != "ledger":
                    canonical = self._authorized_writing_source(branch_uid, row["source_kind"], row["source_uid"], pov_char, participants)
                    if (canonical is None or row["title"] != canonical["title"] or row["indexed_body"] != canonical["body"] or row["parent_uid"] != canonical["parent_uid"]):
                        continue
                    results.append({"branch_uid": branch_uid, "source_kind": row["source_kind"],
                                    "source_uid": row["source_uid"], "parent_uid": canonical["parent_uid"],
                                    "title": canonical["title"] or "", "snippet": (canonical["body"] or "")[:240]})
                    if len(results) >= limit:
                        break
                    continue
                if row["source_kind"] == "ledger":
                    rec = ledger_by_uid.get(row["source_uid"])
                    if (rec is None or rec.get("lifecycle_state") != "active"
                            or rec.get("assertion_status") != "active"):
                        continue
                    # FTS is derived state: stale or forged text cannot prove
                    # a canonical match. Compare both indexed fields in this snapshot.
                    if (row["title"] != rec.get("field_path")
                            or row["indexed_body"] != rec.get("now_value")):
                        continue
                    ok, _ = self.acl.can_inject(rec, pov_char, participants)
                    if not ok or not self.acl.can_narrate(rec, pov_char):
                        continue
                result = {key: row[key] for key in ("branch_uid", "source_kind", "source_uid")}
                if row["source_kind"] == "ledger":
                    # FTS is a candidate index, not an authority for emitted text.
                    # Never expose its stored snippet or title: an old/corrupt index
                    # can contain text from a prior or otherwise unrelated revision.
                    result["parent_uid"] = rec["rec_type"]
                    result["title"] = rec.get("field_path") or ""
                    result["snippet"] = (rec.get("now_value") or "")[:240]
                    # Preserve epistemic qualifiers alongside the matching text:
                    # a disproved/rumored belief must not be flattened into a fact.
                    result["rec_type"] = rec["rec_type"]
                    result["certainty"] = rec.get("certainty")
                    result["assertion_status"] = rec.get("assertion_status")
                    result["known_by"] = rec.get("known_by")
                    result["visibility"] = rec.get("visibility")
                    result["epistemic_role"] = rec.get("epistemic_role", "unspecified")
                results.append(result)
                if len(results) >= limit:
                    break
            offset += len(rows)
            if len(rows) < page_size:
                break
        return results