"""Optional, deterministic runtime telemetry gate. No schema migration required.

This module deliberately does not dispatch tasks or execute database maintenance.
Callers must retain Adapter version fencing and authoritative queue semantics.
"""
from __future__ import annotations

import json
import math
import sqlite3
import threading
import zlib
from pathlib import Path
from contextlib import contextmanager, closing
from novelforge_maintenance import MaintenanceLease

META_OBSERVER_KEY = "observer_baseline"

LOOP_SAMPLE_MAX_BYTES = 8192
LOOP_MIN_SAMPLE_BYTES = 80
LOOP_COMPRESSED_RATIO = 0.22


def looks_like_generation_loop(output_text):
    """Detect highly compressible/repeated output without retaining raw prose."""
    if not isinstance(output_text, str) or not output_text:
        return False
    # Bound the actual UTF-8 byte buffer, not Python characters: CJK and
    # emoji can otherwise exceed the intended compression/memory budget.
    sample = output_text.encode("utf-8", errors="replace")[:LOOP_SAMPLE_MAX_BYTES]
    if len(sample) < LOOP_MIN_SAMPLE_BYTES:
        return False
    compressed_ratio = len(zlib.compress(sample, level=6)) / float(len(sample))
    words = sample.decode("utf-8", errors="ignore").split()
    repeated_words = (len(words) >= 32 and
                      len(set(words)) / float(len(words)) < 0.15)
    return compressed_ratio < LOOP_COMPRESSED_RATIO or repeated_words




class RuntimeObserverFacade:
    PERSIST_EVERY_N_UPDATES = 25
    BUNDLE_VERSION = 1

    def __init__(self, db_path, *, diagnostics_sink=None, now_fn=None, **_):
        self.db_path = Path(db_path)
        self._sink = diagnostics_sink
        self._lock = threading.RLock()
        self._updates = 0
        self._generation = 0
        self._unhealthy = 0
        self._healthy = 0
        self._provider_down = False
        self._fallback = False
        self._commit_ms = 0.0
        self.load_from_meta()

    @contextmanager
    def _connect(self):
        with MaintenanceLease(self.db_path):
            # The optional observer must never recreate a removed database. The
            # caller may have checked is_file() before waiting for the lease.
            uri = self.db_path.resolve().as_uri() + "?mode=rw"
            with closing(sqlite3.connect(uri, uri=True, timeout=2)) as conn:
                with conn:
                    yield conn

    def _emit(self, code):
        if self._sink is not None:
            try:
                self._sink({"event": "observer", "code": code})
            except Exception:
                pass

    def load_from_meta(self):
        with self._lock:
            try:
                if not self.db_path.is_file():
                    return False
                with self._connect() as conn:
                    row = conn.execute("SELECT value FROM meta WHERE key=?", (META_OBSERVER_KEY,)).fetchone()
                if not row:
                    return False
                bundle = json.loads(row[0])
                if (not isinstance(bundle, dict) or bundle.get("bundle_version") != self.BUNDLE_VERSION
                    or type(bundle.get("generation")) is not int or bundle["generation"] < 0
                    or type(bundle.get("unhealthy")) is not int or not 0 <= bundle["unhealthy"] <= 3
                    or type(bundle.get("healthy")) is not int or not 0 <= bundle["healthy"] <= 6
                    or type(bundle.get("fallback")) is not bool):
                    raise ValueError("invalid baseline")
                self._generation = bundle["generation"]
                self._unhealthy = bundle["unhealthy"]
                self._healthy = bundle["healthy"]
                self._fallback = bundle["fallback"]
                return True
            except (sqlite3.Error, ValueError, TypeError, OSError):
                self._emit("baseline_load_failed")
                return False

    def save_to_meta(self):
        with self._lock:
            if not self.db_path.is_file():
                return False
            generation = self._generation + 1
            payload = json.dumps({"bundle_version": self.BUNDLE_VERSION,
                                  "generation": generation, "unhealthy": self._unhealthy,
                                  "healthy": self._healthy, "fallback": self._fallback},
                                 separators=(",", ":"), allow_nan=False)
            try:
                with self._connect() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    row = conn.execute("SELECT value FROM meta WHERE key=?", (META_OBSERVER_KEY,)).fetchone()
                    if row:
                        current = json.loads(row[0])
                        if (not isinstance(current, dict) or current.get("bundle_version") != self.BUNDLE_VERSION
                            or type(current.get("generation")) is not int or current["generation"] != self._generation):
                            raise ValueError("stale or incompatible baseline")
                    elif self._generation != 0:
                        raise ValueError("baseline removed")
                    conn.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                                 (META_OBSERVER_KEY, payload))
                self._generation = generation
                self._updates = 0
                return True
            except (sqlite3.Error, ValueError, TypeError, OSError):
                self._emit("baseline_save_failed")
                return False

    def on_db_commit(self, duration_ms):
        if not math.isfinite(duration_ms) or duration_ms < 0:
            raise ValueError("duration must be finite and nonnegative")
        with self._lock:
            self._commit_ms = float(duration_ms)

    def on_task_enqueued(self):
        pass

    def on_model_or_provider_switched(self, **_):
        with self._lock:
            self._provider_down = False
            self._unhealthy = self._healthy = 0
            # Explicit model change does not certify health or clear fallback.

    def on_llm_task_finished(self, *, duration_ms, schema_valid, timed_out=False,
                             quarantined=False, provider_unreachable=False,
                             output_text=""):
        if not math.isfinite(duration_ms) or duration_ms < 0:
            raise ValueError("duration must be finite and nonnegative")
        # Bounded zlib compressibility + token diversity check. Only the
        # boolean signal is kept; raw prose never enters the observer baseline.
        repeated = looks_like_generation_loop(output_text)
        bad = not schema_valid or timed_out or quarantined or provider_unreachable or repeated
        with self._lock:
            previous_fallback = self._fallback
            self._provider_down = bool(provider_unreachable)
            if bad:
                self._unhealthy = min(3, self._unhealthy + 1)
                self._healthy = 0
                if self._unhealthy >= 3 or provider_unreachable:
                    self._fallback = True
            else:
                self._healthy = min(6, self._healthy + 1)
                self._unhealthy = 0
                if self._healthy >= 6:
                    self._fallback = False
            self._updates += 1
            # Persist transitions immediately: another process may be deciding
            # whether it is safe to enqueue a new provider-backed synopsis.
            if self._fallback != previous_fallback or self._updates >= self.PERSIST_EVERY_N_UPDATES:
                self.save_to_meta()
            return self.evaluate_and_act()

    def should_use_deterministic_rollup_fallback(self):
        with self._lock:
            return self._provider_down or self._fallback

    def evaluate_and_act(self, **_):
        with self._lock:
            return {"evaluated": True, "deterministic_fallback_active":
                    self.should_use_deterministic_rollup_fallback(),
                    "maintenance_executed": []}

    def close(self):
        return self.save_to_meta()
