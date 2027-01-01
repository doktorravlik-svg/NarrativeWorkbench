"""Tests for the zero-dependency morphology module and its FTS5 integration."""
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from novelforge_adapter.morphology import (
    stem_narrative_token,
    tokenize_narrative,
    split_narrative_sentences,
    build_fts5_match_query,
)
from novelforge_adapter import Adapter
from helpers import make_load_tests

REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


def new_adapter():
    f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    f.close()
    a = Adapter(f.name, REGISTRY)
    a.ensure_branch("b1", "story-1", "chat-1")
    return a, f.name


def cleanup(a, p):
    a.close()
    for suffix in ("", "-wal", "-shm"):
        try:
            os.unlink(p + suffix)
        except OSError:
            pass


def test_stem_russian_forms():
    for w in ("мечом", "меча", "мечу"):
        assert stem_narrative_token(w) == "меч", (w, stem_narrative_token(w))
    assert stem_narrative_token("книгу") == "книг"
    assert stem_narrative_token("сражался") == "сраж"


def test_stem_english_forms():
    assert stem_narrative_token("running") == "run"
    assert stem_narrative_token("stories") == "story"
    assert stem_narrative_token("cats") == "cat"


def test_stem_conservative_guards():
    # Hyphenated / apostrophe words: hyphen preserved; apostrophe dropped for stemming.
    assert stem_narrative_token("из-за") == "из-за"
    assert stem_narrative_token("Д'Артаньян") == "дартаньян"
    assert stem_narrative_token("дом") == "дом"


def test_tokenizer_preserves_hyphen_and_apostrophe():
    toks = tokenize_narrative("Д'Артаньян, Жан-Люк и из-за don't")
    assert "Д'Артаньян" in toks
    assert "Жан-Люк" in toks
    assert "из-за" in toks


def test_sentence_splitter_protects_abbreviations():
    sents = split_narrative_sentences("А. С. Пушкин т. д. был велик. Mr. Smith left.")
    # Abbreviations must not create spurious splits.
    assert len(sents) == 2, sents
    assert "Пушкин" in sents[0]


def test_search_matches_inflected_form_without_lang():
    a, p = new_adapter()
    try:
        doc = a.create_freeform_document("b1", title="Ru")
        a.accept_freeform_draft(
            "b1", doc["document_uid"],
            a.create_freeform_draft("b1", doc["document_uid"], "мечом рассекает тьму",
                                    a.get_state_version("b1"))["draft_uid"],
            a.get_state_version("b1"))
        # Candidate generation is independent from source authorization.
        safe = a._fts_query("меча")
        candidates = a.db.query(
            "SELECT source_uid FROM fts_narrative WHERE fts_narrative MATCH ? "
            "AND branch_uid=? AND source_kind='freeform_draft'", (safe, "b1"))
        assert candidates, candidates
        # Schema 0.2.3 has no non-Ledger source policy; do not leak it.
        assert a.search_narrative("b1", "меча") == []
    finally:
        cleanup(a, p)


def test_sqlite_fts5_trigram_capability_probe_for_cjk_substrings():
    # Optional capability probe only: production schema is not changed by this test.
    conn = sqlite3.connect(":memory:")
    try:
        try:
            conn.execute("CREATE VIRTUAL TABLE trigram_probe USING fts5(text, tokenize='trigram')")
        except sqlite3.OperationalError as exc:
            message = str(exc).lower()
            if "trigram" in message or "no such module" in message:
                return
            raise
        conn.execute("INSERT INTO trigram_probe(text) VALUES(?)", ("私は東京駅で友人に会った",))
        hits = conn.execute(
            "SELECT rowid FROM trigram_probe WHERE text MATCH ?", ("東京駅",)).fetchall()
        assert hits, "FTS5 trigram tokenizer did not find a 3-character CJK substring"
    finally:
        conn.close()


load_tests = make_load_tests()


if __name__ == "__main__":
    unittest.main()

def test_shared_russian_ukrainian_suppletive_forms_keep_both_groups():
    # Shared forms must resolve to both language families, independent of
    # declaration order; Ukrainian "людина" must remain reachable from "люди".
    stem = stem_narrative_token("люди")
    assert "людина" in stem, stem
    assert "человек" in stem, stem


def test_near_query_keeps_short_non_stopword_token():
    query = build_fts5_match_query("Ян пошёл домой")
    near_part = query.split("NEAR(", 1)[-1] if "NEAR(" in query else ""
    assert '"ян"' in near_part, query
