# Optional local hybrid retrieval and generation integration (experimental)

This runbook documents the optional local embedding/vector experiment and its synthetic benchmark. The current runtime also has an opt-in generation path through retrieval_orchestrator.py; it is disabled by default (project retrieval_mode defaults to off, and Auto remains lexical). Semantic/Hybrid modes load the local model only when explicitly selected.

Important current limitation: the generation path now performs a fresh canonical re-read of selected sources under one SQLite read snapshot, checks the captured branch state version, rechecks Ledger lifecycle/ACL, and rechecks writing-source policy/ACL plus active parent lifecycle/accepted pointer before prompt assembly. This is a newly implemented fence and remains PARTIAL until exact-HEAD CI and race tests verify all source kinds and concurrent mutation cases. The sidecar index stores hashes and vectors, not source text, and is never an authorization source.

## Installation

    python -m pip install -r requirements-retrieval.txt
    python scripts/download_retrieval_models.py
    python scripts/download_retrieval_models.py --fp32

The downloader resolves a Hub revision before fetching, pins the snapshot and records local SHA-256 hashes. Store models/ outside Git; never download automatically. Record Python, model2vec, SQLite and platform versions with benchmark results. Use synthetic or explicitly authorized Estaran data; do not send private manuscript data to external services. The models run locally.

## Evaluation gate

Compare FTS5, dense INT8, Shimmer, pairwise RRF and three-way RRF on the same corpus and query split. Include exact names, paraphrases, cross-language queries, no-answer, foreign branches, stale revisions and secret decoys. Record Recall@10, MRR, nDCG@10, latency, memory and rebuild cost. Separate warm and cold measurements. A tiny fixture is only a smoke test, not quality evidence.

## Authorization

The host must derive the allowed branch, lifecycle, revision and POV before per-channel top-K. Post-filtering global top-K is not equivalent. Revalidate under the current source snapshot before prompt assembly. RRF eligible IDs are defense in depth only. Do not expose raw candidate scores or hidden source IDs to ordinary users.

## Production gate

No automatic model activation, SQLite migration, vector extension or replacement of FTS5. An opt-in generation path exists and now includes a fresh canonical materialization fence under one storage snapshot. Keep it experimental until exact-HEAD CI, branch/source/policy/ACL/lifecycle race tests, representative measured retrieval improvement, zero ACL leakage, deterministic fallback and local model-quality acceptance pass. Optional FP32 is an accuracy reference, not the default.

## Offline benchmark API (PLAN3)

`novelforge_runtime.retrieval_benchmark.evaluate` accepts query relevance grades, explicit authorized IDs and rankings keyed by query ID. It computes macro Recall@K, MRR@K, nDCG@K and counts distinct unauthorized IDs across each complete returned ranking, including beyond K. Duplicate IDs are ignored after their first occurrence. No-answer queries score zero and remain in the denominator; report them separately in future production experiments. Relevance labels outside the authorized scope and mismatched query IDs are rejected.

The committed `benchmarks/retrieval/estaran_smoke.json` is entirely synthetic. It includes Russian/English paraphrase labels, no-answer, foreign branch and secret-decoy cases. Its baseline is a manually specified ranking for harness verification only, not measured FTS or model output. CI validates the harness without network or optional model dependencies.

Run `python -m unittest discover -s tests -p test_retrieval_benchmark.py`. A real benchmark must record model revisions and manifests, corpus snapshot, query split, scoped SQL, candidate K, hardware and latency. Leakage must be zero before promotion. The evaluator does not enforce ACL: authorization must be applied by each actual channel before its top-K and rechecked at materialization.

Run the offline CLI from the repository root: `python -m scripts.evaluate_retrieval benchmarks/retrieval/estaran_smoke.json --k 10`. Add `--output benchmarks/retrieval/results/smoke.json` only for disposable local results. Exit status is nonzero if any returned ID is unauthorized.

## Actual SQLite FTS5 smoke baseline

Run `python -m scripts.benchmark_retrieval_fts benchmarks/retrieval/estaran_corpus_smoke.json --k 10`. This builds an isolated in-memory FTS5 table from synthetic text and applies the authorized UID relation in the SQL query before ORDER/LIMIT. It does not access the project database or production ACL. Query terms are quoted after Unicode tokenization; FTS syntax is not accepted from input. Record SQLite version, build time and query time from the output; a five-query fixture is not a latency benchmark. The smoke corpus is deliberately tiny; use separate train/development/test splits for actual retrieval experiments.

`novelforge_runtime.retrieval_model_verify.verify_model(Path(...), expected_repo)` checks the local manifest inventory, SHA-256, revision shape, symlinks and required safetensors before model loading. It verifies consistency with the local manifest, not authenticity against a trusted external digest; retain the resolved Hub revision and trusted hashes separately for release use. The model weights are still optional and not part of CI.

## Offline four-channel comparison

```bash
python -m scripts.download_retrieval_models --output models
python -m scripts.benchmark_retrieval_models benchmarks/retrieval/estaran_corpus_smoke.json --models models --k 10 --output benchmarks/retrieval/results/estaran-smoke.json
```

The runner accepts synthetic corpora only, verifies both local manifests before loading, and compares scoped FTS, Blink cosine, Shimmer sparse dot product and RRF. Dense/sparse timing is joint. Zero sparse scores are excluded; dense ties are stable by UID. Model cards and upstream API: https://huggingface.co/minishlab/blink-multilingual-64M-int8 and https://huggingface.co/minishlab/shimmer-multilingual . Download uses a fresh destination; incomplete or stale directories must be moved aside and downloaded again. Checksums detect accidental changes, not malicious replacement of both manifest and weights. No production ACL or model-quality guarantee follows from this smoke test.

### Measurement provenance and scope

The benchmark now records Blink and Shimmer query timings separately, alongside FTS and RRF, and includes verified model revision IDs and the SHA-256 of the input corpus file. Build time for the two models remains combined. Timing is warm in-process per query after construction; use repeated runs and external RSS measurement before making performance decisions. The runner rejects unknown authorized document IDs and duplicate query IDs before loading weights. A zero dense query vector produces no dense candidates rather than arbitrary zero-score matches. Synthetic scope validation is not a substitute for production authorization or revision revalidation.

## Estaran acceptance v1

`benchmarks/retrieval/estaran_acceptance_v1.json` contains 10 synthetic documents and 12 manually authored queries: RU, UK, EN, JA, ZH, two cross-language cases, hard negative, foreign-branch decoy, secret/POV decoy, stale revision and no-answer case. Scope is an explicit benchmark oracle, not a production ACL implementation. Run the four-channel command against this file after downloading verified models. Reports now include nearest-rank p50/p95 and raw warm per-query timings; repeat on the same machine before comparing. Ground-truth grades are integers 1–5 and must be authorized. Empty-ground-truth queries contribute zero to recall/MRR/nDCG; inspect their returned rankings separately when evaluating abstention. Zero leakage is mandatory but does not establish production authorization correctness.

## Local benchmark run — 2026-12-30 (synthetic acceptance corpus)

Command:

    python scripts/benchmark_retrieval_models.py benchmarks/retrieval/estaran_acceptance_v1.json --k 10

Environment: Windows-11-10.0.26300-SP0, Python 3.14.11, SQLite 3.55.0, model2vec 0.13.0, scipy 1.18.1.
Corpus: `estaran_acceptance_v1.json` (11 documents, 12 queries, synthetic smoke fixture, SHA-256 `3ec29b14e29dd6ee729b45ce8e5d46d58700547580338274b09908869f718683`).
Model revisions: blink `6221f95907a4522e78e9e7663ec65bf86edcffa7`, shimmer `b55d696f4d6b8c6b4da8387d9c736b6426aa1aaa`.

| Channel | Recall@10 | MRR | nDCG@10 | Leakage |
| --- | ---: | ---: | ---: | ---: |
| FTS | 0.4583 | 0.4167 | 0.4208 | 0 |
| Blink | 0.8333 | 0.7917 | 0.8026 | 0 |
| Shimmer | 0.8333 | 0.7500 | 0.7718 | 0 |
| RRF | 0.8333 | 0.7500 | 0.7681 | 0 |

Latency summary (ms, 12 queries): FTS p50 0.064 / p95 0.383; Blink p50 0.042 / p95 25.36; Shimmer p50 0.351 / p95 9.72; RRF p50 0.008 / p95 0.022. Build: FTS 0.76 ms, models combined 6527 ms.

Limitation: this is a tiny synthetic smoke corpus; do not promote a ranker or change defaults from these numbers alone.

## Production vector channel (optional, local)

The semantic/hybrid retrieval channel is backed by:

- `novelforge_runtime/retrieval_vector_store.py`: `LocalEmbeddingProvider` (lazy, verified local `model2vec` model, default `models/blink-int8`, revision pinned by `verify_model`) and `VectorIndex` (rebuildable SQLite sidecar index, stores only normalized float32 vectors plus content/policy hashes, never source text).
- Sidecar location: `NOVELFORGE_VECTOR_INDEX` -> `NOVELFORGE_DATA_DIR/retrieval_vectors.sqlite` -> repo `data/retrieval_vectors.sqlite` -> `~/.novelforge/retrieval_vectors.sqlite`.
- Models directory: `NOVELFORGE_MODELS_DIR` -> `NOVELFORGE_DATA_DIR/models` -> repo `models/`.

Fail-closed contract:

- Candidate sources are collected only after ACL (`can_inject`/`can_narrate`) and current Source Policy (via `_authorized_writing_source`) pass in the current snapshot; the vector index is never an authorization provider.
- Stale guard: a row is usable only when its stored `content_hash` and `policy_digest` match the fresh authorized collection; `sync()` also prunes keys that are no longer authorized/indexable.
- Preview materializes bounded snippets through `retrieval_boundary.materialize_authorized`; generation does not trust those preview snippets and instead re-reads canonical source text inside its final SQLite snapshot after branch, lifecycle, accepted-pointer, Source Policy and ACL revalidation. The index holds no snippets.
- When the optional dependency/model/index is unavailable (`semantic`/`hybrid`), the response degrades explicitly (`degraded=true`, `degraded_reason="vector_store_unavailable"`, `effective_mode="lexical_degraded"`). `auto` remains lexical by default; vector retrieval is an explicit opt-in.

Memory context layers and writing retrieval lanes are distinct:

| Layer / lane | Context source | Retrieval behaviour |
| --- | --- | --- |
| L1 | `scene_state` working scene | Structured runtime state; never vectorized |
| L2 | POV-filtered event log | Structural; not a retrieval channel |
| L3 | INIT cards and non-knowledge Canon state | Deterministic structural selection; excluded from supplemental retrieval |
| L4 | Ledger secrets/knowledge/clues and character-belief/rumor records | Vector-indexed only after current ACL/POV checks |
| L5 | Accepted scene/chapter summary projections and legacy summaries | Deterministic summary context; not indexed by this vector retriever |
| W5 | Accepted scene/chapter/freeform prose and scene notes retrieved as supplemental writing context | FTS/vector retrieval after Source Policy; W5 is the low-priority writing retrieval lane, not memory layer L5 |

Ledger is not a sufficient classifier by itself: its record type and epistemic role decide L3 vs L4, matching ContextMixin. The retriever now requires those qualifiers; an unclassified ledger candidate is not admitted. Writing-source hits are labeled W5. This prevents Canon state from being relabeled as L4 knowledge and prevents accepted prose/notes from being mislabeled as L5 summaries.

## Extended benchmark run - 2026-12-30 (synthetic, 28 queries)

Command:

    python scripts/benchmark_retrieval_models.py benchmarks/retrieval/estaran_extended_v1.json --k 10

Corpus: `estaran_extended_v1.json` (23 documents, 28 queries across categories exact/paraphrase/cross_language/cjk_short/hard_negative/foreign_branch/stale_revision/secret_decoy/no_answer; SHA-256 `db12d1dce5721b039fded5d96b739ae5d50c2a2fa3e7d837c417703d55be13dd`).
Environment: Windows-11-10.0.26300-SP0, Python 3.14.11, SQLite 3.55.0.
Model revisions: blink `6221f95907a4522e78e9e7663ec65bf86edcffa7`, shimmer `b55d696f4d6b8c6b4da8387d9c736b6426aa1aaa`.

| Channel | Recall@10 | MRR | nDCG@10 | Leakage |
| --- | ---: | ---: | ---: | ---: |
| FTS | 0.4464 | 0.4821 | 0.4687 | 0 |
| Blink | 0.8571 | 0.8393 | 0.8440 | 0 |
| Shimmer | 0.8036 | 0.7679 | 0.7789 | 0 |
| RRF | 0.8571 | 0.8214 | 0.8276 | 0 |

Latency p50/p95 (ms, 28 queries): FTS 0.066/0.091; Blink 0.040/0.048; Shimmer 0.330/0.370; RRF 0.007/0.010. Build: FTS 0.70 ms, models combined 5456 ms.
Per-category metrics are emitted under `metrics_by_category` by both `scripts/benchmark_retrieval_models.py` and `scripts/evaluate_retrieval.py`.

Limitation: synthetic smoke-scale corpus; do not change defaults or promote a ranker from these numbers alone.


## P2 morphology and short-query benchmark

Run the isolated Adapter-backed synthetic benchmark from the repository root. For the Snowball comparison install the optional benchmark-only package (it is not a runtime dependency):

    python -m pip install snowballstemmer
    python scripts/benchmark_p2_morphology_and_short.py --documents 32
    python scripts/benchmark_p2_morphology_and_short.py --documents 256 --output benchmarks/retrieval/results/p2-morphology-local.json

The harness creates a temporary SQLite database and synthetic accepted scene drafts, classifies each source as a non-restricted world fact, and measures the real Adapter search paths. Lane A compares built-in morphology with optional Snowball query expansion for Russian and English. Lane B compares FTS morphology, canonical literal search and the bounded literal fallback for short/CJK queries. Lane C reports whether optional native candidates are installed and their local package footprint/license metadata. The report includes latency, SQLite VM steps, authorization checks, hit count, precision, recall, budget cap status, runtime versions and Unicode folding guards.

This is a reproducibility and regression benchmark, not a representative manuscript-quality or production-scale performance claim. The corpus is synthetic, repeated samples are needed for stable p50/p95, and native-candidate discovery is an environment probe only. Do not change production search defaults or add native dependencies based on this result alone. CI runs a 24-document smoke benchmark to validate the harness; local larger runs are the performance evidence.



## P2 morphology / short-query benchmark result — 2027-01-02 (user-local Windows report)

Source report: `p2_report_20270102_101808.json`; benchmark `p2_morphology_and_short`; synthetic-only; requested corpus size 32 documents. Environment: Windows 11 build 26300, Python 3.14.11, SQLite 3.55.0, optional `snowballstemmer` available. This is a local report supplied for this branch, not a CI run.

| Lane / case | Variant | Latency ms | VM steps | Auth checks | Hits | Recall | Precision |
|---|---|---:|---:|---:|---:|---:|---:|
| A RU `меча` | Built-in morphology | 23.1477 | 1,400 | 4 | 4 | 1.00 | 1.00 |
| A RU `меча` | Snowball expansion | 0.5157 | 1,600 | 4 | 4 | 1.00 | 1.00 |
| A EN `running` | Built-in morphology | 0.5059 | 1,500 | 4 | 4 | 1.00 | 1.00 |
| A EN `running` | Snowball expansion | 0.5037 | 1,500 | 4 | 4 | 1.00 | 1.00 |
| B JA `京駅` | FTS morphology | 0.4247 | 1,200 | 0 | 0 | 0.00 | 0.00 |
| B JA `京駅` | Canonical literal | 1.1511 | 1,900 | 32 | 3 | 1.00 | 1.00 |
| B JA `京駅` | Bounded literal cap 256 | 0.9272 | 1,800 | 32 | 3 | 1.00 | 1.00 |
| B ZH `北京` | FTS morphology | 0.1748 | 1,200 | 0 | 0 | 0.00 | 0.00 |
| B ZH `北京` | Canonical literal | 1.0755 | 2,100 | 32 | 3 | 1.00 | 1.00 |
| B ZH `北京` | Bounded literal cap 256 | 0.8732 | 1,800 | 32 | 3 | 1.00 | 1.00 |
| B RU `Ян` | FTS morphology | 0.3456 | 1,400 | 3 | 3 | 1.00 | 1.00 |
| B RU `Ян` | Canonical literal | 1.0619 | 2,000 | 32 | 3 | 1.00 | 1.00 |
| B RU `Ян` | Bounded literal cap 256 | 0.8559 | 1,700 | 32 | 3 | 1.00 | 1.00 |

### Interpretation and constraints

- Lane A: both paths reached 1.00 recall / precision on the two synthetic probes. The first built-in Russian morphology measurement (23.15 ms) is a visible outlier versus the 0.52 ms Snowball sample; this report has no repeated-run distribution, so do not infer a stable speedup or select Snowball as a production dependency.
- Lane B: FTS morphology missed the short Japanese and Chinese probes completely (0 hits); canonical literal and bounded literal returned all 3 expected hits for each (1.00 recall / precision). Russian short-name probe returned all 3 expected hits on all three paths.
- Bounded literal cap 256 was faster than canonical literal in these individual samples, but both performed 32 authorization checks. This is not enough to establish production p50/p95 or a safe global scan-cost threshold.
- No record reported `budget_capped=true`. The harness measured one run per case; no repeated p50/p95, memory, concurrent load, large-corpus scaling or representative manuscript distribution is present.
- Unicode guards passed: diacritics folded; Cyrillic/Latin not transliterated; CJK unchanged.
- Lane C is an environment probe only: `sqlite_vec` 0.1.9 is installed (291,185 package bytes; MIT / Apache-2.0; `vec0.dll` 289,280 bytes); `lindera` and `sqlean` are absent. No Lane C retrieval-quality or speed measurement was performed.
- Although 32 documents were requested, the JSON contains 13 measurement records (4 Lane A + 9 Lane B); Lane C contains package metadata, not query records.

**Decision:** keep current production search defaults and zero-dependency policy unchanged. Preserve the existing bounded literal fallback as a candidate for short/CJK queries, but require repeated p50/p95 runs, a broader multilingual corpus and explicit ACL/lifecycle/revision stress cases before changing thresholds or adopting native dependencies. This benchmark does **not** measure Hybrid Memory vector retrieval, RRF quality or final prompt materialization.

### Final materialization regression expansion — 2027-01-02

Added tests for clearing accepted pointers after preview for both chapter drafts and freeform drafts, plus a real second-SQLite-connection branch revision change between preview and final materialization. These tests assert fail-closed outcomes (`no_current_authorized_sources` or `stale_branch_revision`) and no prompt injection. They are committed but exact-HEAD CI has not yet completed. This does not replace the remaining source-specific concurrent policy/lifecycle stress matrix.
