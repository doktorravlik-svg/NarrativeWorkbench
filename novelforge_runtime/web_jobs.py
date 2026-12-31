"""Background job registry for the NovelForge web server.

Owns in-memory job state for agent-role, canon-extract and rewrite background
workers plus the generated-but-unsaved agent-report cache. State is process-local
and intentionally ephemeral (same as before extraction).
"""
from __future__ import annotations

import threading
from typing import Any


class WebJobs:
    """Mutable in-memory job/worker state used by web handlers and shutdown."""

    def __init__(self) -> None:
        self.agent_report_cache: dict[str, dict[str, Any]] = {}
        self.agent_report_cache_lock = threading.Lock()
        self.agent_role_jobs: dict[str, dict[str, Any]] = {}
        self.agent_role_threads: dict[str, threading.Thread] = {}
        self.agent_role_jobs_lock = threading.Lock()
        self.canon_extract_jobs: dict[str, dict[str, Any]] = {}
        self.canon_extract_threads: dict[str, threading.Thread] = {}
        self.canon_extract_jobs_lock = threading.Lock()
        self.rewrite_jobs: dict[str, dict[str, Any]] = {}
        self.rewrite_threads: dict[str, threading.Thread] = {}
        self.rewrite_jobs_lock = threading.Lock()

    def request_cancel_all(self, runtime: Any) -> None:
        """Best-effort cancellation of active background jobs (pre-shutdown)."""
        with self.agent_role_jobs_lock:
            active = [(uid, job) for uid, job in self.agent_role_jobs.items()
                      if job.get("state") not in ("completed", "failed", "cancelled")]
            for _uid, job in active:
                job["cancel_requested"] = True
                job["cancel_event"].set()
        for uid, _job in active:
            try:
                runtime.cancel_generation(uid)
            except Exception:
                pass
        with self.canon_extract_jobs_lock:
            canon_active = [(uid, job) for uid, job in self.canon_extract_jobs.items()
                            if job.get("state") not in ("completed", "failed", "cancelled")]
            for _uid, job in canon_active:
                job["cancel_requested"] = True
                job["cancel_event"].set()
        with self.rewrite_jobs_lock:
            rewrite_active = [(uid, job) for uid, job in self.rewrite_jobs.items()
                              if job.get("state") not in ("completed", "failed", "cancelled")]
            for _uid, job in rewrite_active:
                job["cancel_requested"] = True
                job["cancel_event"].set()

    def join_workers(self, timeout: float = 2.0) -> None:
        """Join known worker threads after server shutdown."""
        with self.rewrite_jobs_lock:
            rewrite_workers = list(self.rewrite_threads.values())
        for worker in rewrite_workers:
            if worker is not threading.current_thread():
                worker.join(timeout=timeout)
        with self.canon_extract_jobs_lock:
            canon_workers = list(self.canon_extract_threads.values())
        for worker in canon_workers:
            if worker is not threading.current_thread():
                worker.join(timeout=timeout)
        with self.agent_role_jobs_lock:
            workers = list(self.agent_role_threads.values())
        for worker in workers:
            if worker is not threading.current_thread():
                worker.join(timeout=timeout)
