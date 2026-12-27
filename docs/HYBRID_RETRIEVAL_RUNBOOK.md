# Optional hybrid retrieval experiment

This is an offline experiment, not a generation feature or authorization layer.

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

No automatic model activation, SQLite migration, vector extension, prompt injection or replacement of FTS5 in this package. Promote only after measured improvement, zero ACL leakage, deterministic fallback and CI. Optional FP32 is an accuracy reference, not the default.
