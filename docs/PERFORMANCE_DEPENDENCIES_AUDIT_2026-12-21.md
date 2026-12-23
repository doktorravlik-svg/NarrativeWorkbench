# Performance dependencies audit — 2026-12-21

## Decision

Keep the standard-library `json` as the mandatory compatibility baseline. Add an optional
`performance` extra for repeatable local comparisons, but do not switch production code
to a third-party codec until representative benchmarks on supported Windows/Python versions
show a material benefit and contract tests prove parity.

Install the optional comparison tools:

```powershell
python -m pip install "orjson>=3.11.8,<4" "msgspec>=0.22,<1"
python tools/benchmark_serializers.py --iterations 50 --repeat 5
```

The benchmark uses synthetic context-pack, Ledger WAL and API-response shapes only. It
reports encode/decode latency and output size, verifies round-trip equality, and does not
read a project database or manuscript. Run it on the actual target machine; timings from
CI/shared hosts are not a reliable acceptance threshold.

## Candidate assessment

| Library | Potential value | Recommendation |
|---|---|---|
| `orjson` | Fast JSON encode/decode; accepts bytes directly; CPython wheels include Windows and Python 3.14 support. | First candidate for API payloads and non-hash operational JSON after benchmark. |
| `msgspec` | Fast JSON/MessagePack plus typed decoding and validation. Can reduce allocations for stable schemas. | Benchmark as a comparator; consider typed DTOs only in new, stable API boundaries. Do not migrate existing Adapter dictionaries wholesale. |
| `rapidfuzz` | Fast fuzzy string matching. | Not justified by the current Adapter search implementation; reconsider only if profiling identifies Python fuzzy matching as a hotspot. |
| `cachetools` | Bounded TTL/LRU caches. | Do not add generic caching yet. Branch/state-version invalidation and canon freshness make incorrect cache keys a correctness risk. |
| `uvloop` | Alternative asyncio event loop. | Not applicable to the current threaded HTTP server; also not a Windows-first optimization. |
| `pyinstrument` | Low-overhead sampling profiler for locating slow Python call paths. | Useful as a developer-only tool after baseline `cProfile`; never a runtime dependency. |
| `zstandard` | Faster/higher-ratio compression for large archives. | Separate future benchmark only if backup/export size or time is a measured bottleneck. |
| `xxhash` | Very fast non-cryptographic hashes. | Never replace SHA-256 for content integrity, fingerprints, or idempotency contracts. |

## Safety and compatibility constraints

- Keep `novelforge_adapter.common.sha256()` on the existing canonical stdlib JSON encoding
  until a versioned hash migration is explicitly designed. Changing whitespace, float
  rendering, key ordering, or escaping can invalidate stored hashes and retry fingerprints.
- Do not change WAL payload encoding and recovery parsing in the same change as a codec
  experiment. Keep old persisted rows readable.
- API JSON can be evaluated separately, but preserve UTF-8, the current default conversion
  rules, error handling, and exact response semantics. `orjson.dumps` returns `bytes`.
- Preserve the standard-library-only test baseline and install optional codecs only in the
  performance extra. Absence of optional packages must never break startup.
- Do not optimize JSON before measuring database query count, SQL indexes, context assembly,
  provider latency, and repeated full-table reads. Those may dominate serialization.

## Current code observations

- Canonical hashing in `novelforge_adapter/common.py` uses sorted stdlib JSON; this is
  correctness-sensitive and is intentionally excluded from a transparent codec swap.
- Ledger WAL payloads are persisted as JSON text and read during recovery; compatibility
  with existing rows is mandatory.
- The standalone HTTP handler serializes API dictionaries in one central `_send()` path,
  making it a possible isolated experiment after the benchmark.
- Runtime diagnostics writes small bounded JSONL records; replacing its codec is unlikely
  to be a meaningful first optimization.
- `pyproject.toml` currently advertises package metadata at Adapter 0.1.18 while the
  working Adapter code is 0.1.20. Reconcile package metadata separately before a release.

## Acceptance gate for production adoption

1. Run the benchmark on Windows with the project's actual Python version and representative
   local hardware; record Python/package versions and results.
2. Require at least a 20% median improvement in a measured hot path, not merely a microbenchmark.
3. Verify JSON round-trip parity, Unicode, booleans/null, large integers, floats, deeply nested
   inputs, malformed UTF-8/JSON, and default-conversion behavior.
4. Verify canonical SHA-256 fixtures and historical WAL recovery remain byte/behavior stable.
5. Run full Adapter CI, Compatibility/Contract Smoke, Visual E2E, and KoboldCPP standalone /
   SillyTavern integration checks. Keep the optional dependency optional.
