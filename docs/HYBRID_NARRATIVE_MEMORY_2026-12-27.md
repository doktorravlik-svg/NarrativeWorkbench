# Hybrid Narrative Memory retrieval — experimental design (2026-12-27)

Status note (2027-01-02): the original 2026-12-27 section below is retained as the historical design baseline, but its opening status is superseded. The current branch has an opt-in retrieval orchestrator, lexical/vector channels, local vector sidecar, RRF fusion, Source Policy/ACL checks, preview UI/settings and a generation integration path. Hybrid Memory remains PARTIAL / experimental because final prompt materialization still reuses preview snippets instead of re-reading canonical source content and revalidating current policy, ACL, lifecycle and branch revision in one final storage snapshot. See docs/HYBRID_RETRIEVAL_RUNBOOK.md and PLAN4.md for current evidence and gates.

## Architecture
SQLite remains authoritative. Resolve branch, lifecycle, revision and ACL eligibility before candidate retrieval and before per-channel LIMIT. FTS5 provides exact lexical retrieval; Blink multilingual 64M INT8 is a proposed dense channel; Shimmer multilingual is a proposed sparse channel. Fuse authorized candidates using deterministic RRF. Revalidate ACL and source revision before materializing context. Fail closed if authorization cannot be established.

## Projection requirements
Derived rows require branch/project scope, source UID, revision/hash, chunking version, model repository and pinned revision, encoding version and tombstone handling. Never share unscoped results across branches. Rebuild on model/chunking change. Atomic projection publication and invalidation must follow source lifecycle. Do not introduce DDL before reviewing existing FTS and projection infrastructure; prototype may use disposable benchmark storage.

## Evaluation gate
Compare FTS only, Blink only, Shimmer only, FTS+Blink, FTS+Shimmer, and all three. Measure Recall@10/20, MRR, nDCG, p50/p95 latency, RAM, index size, rebuild cost, ACL leakage (zero tolerated). Use Estaran and synthetic gold queries in RU, UK, EN, JA, ZH; include transliteration, invented names, paraphrases, cross-language queries, secret and tombstoned decoys. Do not train or tune on evaluation cases. Measure dense INT8 against FP32 on the same corpus. Sparse query encoding is not dense query embedding; storage and inverted index still require engineering.

## Integration gate
Optional provider-neutral retriever; default FTS-only fallback. No network downloads during normal offline operation; install models explicitly. Pin artifact revisions and verify hashes. No model or embedding dependency on generation startup. Do not send private prose to remote services. No main merge or schema bump until benchmark, ACL and migration gates pass.
