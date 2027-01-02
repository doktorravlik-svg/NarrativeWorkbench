"""Compare JSON codecs on representative, synthetic NarrativeWorkbench payloads.

Run: python tools/benchmark_serializers.py --iterations 50 --repeat 5
Optional codecs: pip install -e ".[performance]"
This is an informational benchmark, not a CI performance gate. It never reads user data.
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import timeit


def build_workloads(scale: int) -> dict[str, object]:
    count = 240 * scale
    records = [
        {
            "record_uid": f"rec-{i:06d}",
            "branch_uid": f"branch-{i % 7}",
            "rec_type": ("character", "location", "secret", "knowledge")[i % 4],
            "field_path": ("location", "motivation", "status", "description")[i % 4],
            "was_value": "Неизвестно",
            "now_value": f"Состояние персонажа {i}: " + ("наблюдение и причинно-следственная связь. " * 5),
            "certainty": "confirmed" if i % 3 else "inferred",
            "assertion_status": "active",
            "known_by": ["char-1", "char-2"] if i % 4 == 2 else [],
            "links": [f"rec-{max(0, i - 1):06d}"] if i else [],
            "source_revision": 1 + i % 4,
        }
        for i in range(count)
    ]
    blocks = [
        {
            "layer": ("L1_WORKING", "L2_EVENT", "L3_CANON", "L4_KNOWLEDGE", "L5_SUMMARY")[i % 5],
            "source_uid": f"src-{i:06d}",
            "priority": 1 + i % 5,
            "text": f"Фрагмент сцены {i}. " + ("Контекст, мотивация, действие и последствия. " * 8),
            "metadata": {"branch_uid": f"branch-{i % 7}", "accepted": i % 2 == 0},
        }
        for i in range(count)
    ]
    return {
        "context_pack": {
            "branch_uid": "branch-main",
            "scene_uid": "scene-001",
            "budget": 24000,
            "blocks": blocks,
            "dropped": [{"source_uid": f"drop-{i}", "reason": "budget"} for i in range(30 * scale)],
        },
        "ledger_wal": {
            "txid": "tx-benchmark",
            "state": "prepared",
            "branch_uid": "branch-main",
            "pre_image": records[: count // 2],
            "staged": records[count // 2 :],
        },
        "api_response": {
            "ok": True,
            "adapter": "ready",
            "adapter_recovery": {"available": True, "ok": True, "unresolved_count": 0},
            "branches": [{"branch_uid": f"branch-{i}", "title": f"Ветка {i}"} for i in range(7)],
            "records": records,
        },
    }


def codecs():
    def std_encode(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    def std_decode(value):
        return json.loads(value.decode("utf-8"))

    yield "stdlib-json", std_encode, std_decode
    try:
        import orjson

        yield "orjson", orjson.dumps, orjson.loads
    except ImportError:
        pass
    try:
        import msgspec

        yield "msgspec-json", msgspec.json.encode, msgspec.json.decode
    except ImportError:
        pass


def measure(fn, iterations: int, repeats: int) -> float:
    fn()  # warm-up
    samples = timeit.repeat(fn, number=iterations, repeat=repeats)
    return statistics.median(samples) * 1000 / iterations


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=50)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--scale", type=int, default=1)
    args = parser.parse_args()
    if args.iterations < 1 or args.repeat < 1 or not 1 <= args.scale <= 20:
        parser.error("iterations/repeat must be positive and scale must be 1..20")

    available = list(codecs())
    workloads = build_workloads(args.scale)
    report = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "iterations": args.iterations,
        "repeat": args.repeat,
        "scale": args.scale,
        "synthetic_only": True,
        "results": {},
    }
    for workload_name, payload in workloads.items():
        expected = json.loads(json.dumps(payload, ensure_ascii=False))
        entries = {}
        for codec_name, encode, decode in available:
            encoded = encode(payload)
            decoded = decode(encoded)
            if decoded != expected:
                raise RuntimeError(f"{codec_name} round-trip mismatch for {workload_name}")
            entries[codec_name] = {
                "bytes": len(encoded),
                "encode_ms": round(measure(lambda: encode(payload), args.iterations, args.repeat), 4),
                "decode_ms": round(measure(lambda: decode(encoded), args.iterations, args.repeat), 4),
            }
        baseline = entries["stdlib-json"]
        for entry in entries.values():
            entry["encode_speedup_vs_stdlib"] = round(
                baseline["encode_ms"] / entry["encode_ms"], 3
            )
            entry["decode_speedup_vs_stdlib"] = round(
                baseline["decode_ms"] / entry["decode_ms"], 3
            )
        report["results"][workload_name] = entries

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
