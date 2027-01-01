"""Isolated P2 benchmark harness wired to real Adapter & SearchMixin.

Does NOT modify production defaults or schema.
Measures:
  - Lane A: morphology.py (real FTS5 + canonical check) vs snowballstemmer query expansion
  - Lane B: <3 chars & CJK queries (trigram-bypassed FTS5 vs literal vs bounded literal vs 2-gram satellite)
  - Lane C: Environment probe for sqlite-vec, lindera-python, sqlean-text (size, license, binary wheel)
"""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import sqlite3
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from novelforge_adapter import Adapter
from novelforge_adapter.morphology import (
    _cjk_bigrams,
    build_fts5_match_query,
    fold_case,
    fold_diacritics,
    tokenize_narrative,
)

try:
    import snowballstemmer
except ImportError:
    snowballstemmer = None


SNOWBALL_LANGS = {
    "en": "english",
    "ru": "russian",
    "de": "german",
    "fr": "french",
    "es": "spanish",
}


@dataclass
class SearchBenchRecord:
    lane: str
    variant: str
    search_path: str
    lang: str
    query: str
    latency_ms: float
    sqlite_vm_steps: int
    auth_checks: int
    hits_count: int
    recall: float
    precision: float
    budget_capped: bool = False


def _build_snowball_fts_query(raw_query: str, lang: str) -> str:
    """Alternative query builder using snowballstemmer prefix terms for Lane A comparison."""
    sb_lang = SNOWBALL_LANGS.get(lang)
    if snowballstemmer is None or not sb_lang:
        return build_fts5_match_query(raw_query)
    stemmer = snowballstemmer.stemmer(sb_lang)
    tokens = tokenize_narrative(str(raw_query or "")[:500])[:16]
    if not tokens:
        return ""
    clauses = []
    for raw in tokens:
        folded = fold_case(raw)
        stem = stemmer.stemWord(folded)
        q_exact = '"' + folded.replace('"', '""') + '"'
        if len(stem) >= 3:
            q_stem = '"' + stem.replace('"', '""') + '"*'
            clauses.append(f"({q_stem} OR {q_exact})" if q_stem != f"{q_exact}*" else q_stem)
        else:
            clauses.append(q_exact)
    return " AND ".join(clauses)


def _measure_adapter_search(
    adapter: Adapter,
    *,
    lane: str,
    variant: str,
    search_path: str,
    branch_uid: str,
    query: str,
    lang: str,
    expected_uids: set[str],
    mode: str = "morphology",
    pov_char: str | None = None,
    limit: int = 20,
) -> SearchBenchRecord:
    vm_steps = 0
    auth_checks = 0

    def _progress_cb() -> int:
        nonlocal vm_steps
        vm_steps += 100
        return 0

    orig_auth = adapter._authorized_writing_source

    def _wrapped_auth(*args, **kwargs):
        nonlocal auth_checks
        auth_checks += 1
        return orig_auth(*args, **kwargs)

    adapter.db.conn.set_progress_handler(_progress_cb, 100)
    adapter._authorized_writing_source = _wrapped_auth
    try:
        t0 = time.perf_counter()
        hits = adapter.search_narrative(
            branch_uid,
            query,
            pov_char=pov_char,
            limit=limit,
            lang=lang,
            mode=mode,
        )
        latency_ms = (time.perf_counter() - t0) * 1000.0
    finally:
        adapter.db.conn.set_progress_handler(None, 0)
        adapter._authorized_writing_source = orig_auth

    found_uids = {h["source_uid"] for h in hits}
    recall = len(found_uids & expected_uids) / len(expected_uids) if expected_uids else 1.0
    precision = (
        len(found_uids & expected_uids) / len(found_uids)
        if found_uids
        else (1.0 if not expected_uids else 0.0)
    )
    return SearchBenchRecord(
        lane=lane,
        variant=variant,
        search_path=search_path,
        lang=lang,
        query=query,
        latency_ms=round(latency_ms, 4),
        sqlite_vm_steps=vm_steps,
        auth_checks=auth_checks,
        hits_count=len(hits),
        recall=round(recall, 4),
        precision=round(precision, 4),
    )


def run_bounded_literal_prototype(
    adapter: Adapter,
    *,
    branch_uid: str,
    query: str,
    lang: str,
    expected_uids: set[str],
    pov_char: str | None = None,
    limit: int = 20,
    max_scanned_rows: int = 256,
) -> SearchBenchRecord:
    """Prototype bounded literal fallback for <3 chars / short CJK (tagged search_path)."""
    from novelforge_adapter.literal_search import literal_contains

    vm_steps = 0
    scanned = 0
    auth_checks = 0
    results = []

    def _progress_cb() -> int:
        nonlocal vm_steps
        vm_steps += 100
        return 0

    adapter.db.conn.set_progress_handler(_progress_cb, 100)
    t0 = time.perf_counter()
    try:
        with adapter.db.read_snapshot():
            rows = adapter.db.query(
                "SELECT draft_uid AS source_uid, scene_uid AS parent_uid, content AS body "
                "FROM writing_scene_drafts WHERE branch_uid=? AND status='accepted' "
                "ORDER BY draft_uid LIMIT ?",
                (branch_uid, max_scanned_rows),
            )
            for row in rows:
                scanned += 1
                auth_checks += 1
                canonical = adapter._authorized_writing_source(
                    branch_uid, "scene_draft", row["source_uid"], pov_char, None
                )
                if canonical is None:
                    continue
                if literal_contains(canonical["body"] or "", query):
                    results.append(canonical["source_uid"])
                    if len(results) >= limit:
                        break
    finally:
        adapter.db.conn.set_progress_handler(None, 0)

    latency_ms = (time.perf_counter() - t0) * 1000.0
    found_uids = set(results)
    recall = len(found_uids & expected_uids) / len(expected_uids) if expected_uids else 1.0
    precision = (
        len(found_uids & expected_uids) / len(found_uids)
        if found_uids
        else (1.0 if not expected_uids else 0.0)
    )
    return SearchBenchRecord(
        lane="lane_b_short_cjk",
        variant=f"bounded_literal_cap_{max_scanned_rows}",
        search_path="fallback_literal_bounded",
        lang=lang,
        query=query,
        latency_ms=round(latency_ms, 4),
        sqlite_vm_steps=vm_steps,
        auth_checks=auth_checks,
        hits_count=len(found_uids),
        recall=round(recall, 4),
        precision=round(precision, 4),
        budget_capped=(scanned >= max_scanned_rows),
    )


def probe_lane_c_native_candidates() -> list[dict]:
    """Non-intrusive footprint/license audit for P2 native extensions (no core load)."""
    candidates = ("sqlite_vec", "lindera", "sqlean")
    report = []
    for mod_name in candidates:
        spec = importlib.util.find_spec(mod_name)
        if spec is None:
            report.append({"module": mod_name, "installed": False})
            continue
        dist_name = mod_name.replace("_", "-")
        try:
            meta = importlib.metadata.metadata(dist_name)
            license_str = meta.get("License") or meta.get("Classifier", "unknown")
            version = meta.get("Version", "unknown")
        except importlib.metadata.PackageNotFoundError:
            license_str = "unknown"
            version = "unknown"

        origin = Path(spec.origin) if spec.origin else None
        pkg_root = origin.parent if origin and origin.name == "__init__.py" else origin
        total_bytes = 0
        native_bins = []
        if pkg_root and pkg_root.exists():
            paths = pkg_root.rglob("*") if pkg_root.is_dir() else [pkg_root]
            for p in paths:
                if p.is_file():
                    total_bytes += p.stat().st_size
                    if p.suffix.lower() in (".dll", ".pyd", ".so", ".dylib"):
                        native_bins.append({"name": p.name, "bytes": p.stat().st_size})
        report.append(
            {
                "module": mod_name,
                "installed": True,
                "version": version,
                "license": license_str,
                "total_bytes": total_bytes,
                "native_binaries": native_bins,
            }
        )
    return report


def verify_fold_diacritics_guard() -> dict[str, bool]:
    """Verify AGENTS.md §4 comparison-only invariants."""
    return {
        "diacritics_folded": fold_diacritics("Café") == fold_diacritics("cafe"),
        "cyrillic_latin_not_transliterated": fold_diacritics("Артем") != fold_diacritics("Artem"),
        "cjk_unchanged": fold_diacritics("東京") == "東京",
    }
