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



def _build_synthetic_adapter(adapter: Adapter, *, documents: int = 32) -> dict[str, str]:
    """Create an isolated, authorized synthetic corpus for reproducible P2 measurements."""
    branch_uid = "p2-benchmark"
    adapter.ensure_branch(branch_uid, "p2-benchmark-story", "p2-benchmark-chat")
    project = adapter.create_writing_object(branch_uid, "project", "P2 benchmark")
    book = adapter.create_writing_object(
        branch_uid, "book", "Synthetic corpus", project["project_uid"])
    chapter = adapter.create_writing_object(
        branch_uid, "chapter", "Benchmark chapter", book["book_uid"])
    samples = [
        ("ru", "Воин поднял мечом рассёк туман и защитил древний город.", "мечом"),
        ("en", "The running warrior crossed the valley before sunrise.", "running"),
        ("de", "Der Läufer ging durch den dunklen Wald und fand den Weg.", "Läufer"),
        ("fr", "Le voyageur traversait la vallée près de la vieille cité.", "voyageur"),
        ("es", "El viajero encontró el camino hacia la ciudad antigua.", "viajero"),
        ("uk", "Людина побачила давній шлях і покликала людей додому.", "людина"),
        ("ja", "旅人は東京駅で古い手紙を見つけた。", "東京駅"),
        ("zh", "旅人来到北京车站，寻找一封古老的信。", "北京"),
        ("ko", "여행자는 서울역에서 오래된 편지를 발견했다.", "서울역"),
        ("ru", "Ян увидел башню над рекой и остановился.", "Ян"),
    ]
    source_uids: dict[str, str] = {}
    for index in range(max(documents, len(samples))):
        lang, body, token = samples[index % len(samples)]
        scene = adapter.create_writing_object(
            branch_uid, "scene", f"Scene {index + 1:03d}", chapter["chapter_uid"])
        draft = adapter.create_draft(
            branch_uid, "scene", scene["scene_uid"], body,
            adapter.get_state_version(branch_uid), source_type="manual")
        adapter.accept_draft(
            branch_uid, "scene", scene["scene_uid"], draft["draft_uid"],
            adapter.get_state_version(branch_uid))
        policy = adapter.inspect_source_policy(branch_uid, "scene_draft", draft["draft_uid"])
        adapter.set_source_policy(
            branch_uid, "scene_draft", draft["draft_uid"],
            visibility="character", epistemic_role="world_fact", known_by=[],
            actor="p2-benchmark", expected_revision=0,
            expected_source_hash=policy["source_hash"],
            reason="Synthetic benchmark fixture; no manuscript data.",
        )
        source_uids[f"{lang}:{index}"] = draft["draft_uid"]
    return source_uids


def run_benchmark(*, documents: int = 32) -> dict:
    """Run isolated Lane A/B comparisons against a real temporary Adapter database."""
    registry = {
        "default_scope_policy": "quarantine",
        "dynamic_path_rules": [],
        "fields": {"character.name": "mutable", "location.name": "mutable"},
    }
    with tempfile.TemporaryDirectory(prefix="nf-p2-benchmark-") as temp_dir:
        db_path = str(Path(temp_dir) / "p2-benchmark.sqlite")
        adapter = Adapter(db_path, registry)
        try:
            _build_synthetic_adapter(adapter, documents=documents)
            pov = "benchmark-protagonist"
            results: list[dict] = []

            lane_a_queries = (("ru", "меча"), ("en", "running"))
            for lang, query in lane_a_queries:
                expected = {
                    row["source_uid"] for row in adapter.db.query(
                        "SELECT d.draft_uid AS source_uid FROM writing_scene_drafts d "
                        "JOIN writing_source_policies p ON p.branch_uid=d.branch_uid "
                        "AND p.source_kind='scene_draft' AND p.source_uid=d.draft_uid "
                        "WHERE d.branch_uid='p2-benchmark' AND d.status='accepted' "
                        "AND p.visibility='character' AND p.epistemic_role='world_fact' "
                        "AND d.content LIKE ?",
                        ("%" + ("мечом" if lang == "ru" else "running") + "%",))
                }
                results.append(asdict(_measure_adapter_search(
                    adapter, lane="lane_a_morphology", variant="builtin_morphology",
                    search_path="fts5_morphology", branch_uid="p2-benchmark",
                    query=query, lang=lang, expected_uids=expected, pov_char=pov)))
                original_query_builder = getattr(adapter, "_fts_query", None)
                try:
                    adapter._fts_query = lambda raw, lang=None: _build_snowball_fts_query(raw, lang)
                    results.append(asdict(_measure_adapter_search(
                        adapter, lane="lane_a_morphology", variant="snowball_query_expansion",
                        search_path="fts5_snowball", branch_uid="p2-benchmark",
                        query=query, lang=lang, expected_uids=expected, pov_char=pov)))
                finally:
                    if original_query_builder is None:
                        delattr(adapter, "_fts_query")
                    else:
                        adapter._fts_query = original_query_builder

            lane_b_queries = (("ja", "京駅", "東京駅"), ("zh", "北京", "北京"), ("ru", "Ян", "Ян"))
            for lang, query, needle in lane_b_queries:
                expected = {
                    row["draft_uid"] for row in adapter.db.query(
                        "SELECT draft_uid FROM writing_scene_drafts "
                        "WHERE branch_uid='p2-benchmark' AND status='accepted' AND content LIKE ?",
                        ("%" + needle + "%",))
                }
                results.append(asdict(_measure_adapter_search(
                    adapter, lane="lane_b_short_cjk", variant="fts5_morphology",
                    search_path="fts5_morphology", branch_uid="p2-benchmark",
                    query=query, lang=lang, expected_uids=expected, pov_char=pov)))
                results.append(asdict(_measure_adapter_search(
                    adapter, lane="lane_b_short_cjk", variant="canonical_literal",
                    search_path="literal_canonical", branch_uid="p2-benchmark",
                    query=query, lang=lang, expected_uids=expected, pov_char=pov,
                    mode="literal")))
                results.append(asdict(run_bounded_literal_prototype(
                    adapter, branch_uid="p2-benchmark", query=query, lang=lang,
                    expected_uids=expected, pov_char=pov, max_scanned_rows=256)))

            return {
                "benchmark": "p2_morphology_and_short",
                "synthetic_only": True,
                "documents_requested": documents,
                "environment": {
                    "python": platform.python_version(),
                    "platform": platform.platform(),
                    "sqlite": sqlite3.sqlite_version,
                    "snowballstemmer_available": snowballstemmer is not None,
                },
                "diacritics_guards": verify_fold_diacritics_guard(),
                "lane_c_native_candidates": probe_lane_c_native_candidates(),
                "results": results,
            }
        finally:
            adapter.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents", type=int, default=32,
                        help="number of synthetic accepted scene drafts (minimum 10)")
    parser.add_argument("--output", type=Path,
                        help="optional JSON report path; stdout is always printed")
    args = parser.parse_args(argv)
    if args.documents < 10 or args.documents > 5000:
        parser.error("--documents must be between 10 and 5000")
    report = run_benchmark(documents=args.documents)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
