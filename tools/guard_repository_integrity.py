#!/usr/bin/env python3
"""Fail CI when a commit or PR removes a substantial part of the repository.

This is a guardrail, not a replacement for Git history/backups or branch rules.
For pull requests, the workflow supplies the PR base SHA so the complete PR
tree is checked. For push events, the default comparison is against the first
parent of the target commit.
"""
from __future__ import annotations

import os
import subprocess
import sys

CRITICAL_PATHS = (
    "novelforge_adapter/__init__.py",
    "novelforge_runtime/runtime.py",
    "novelforge_runtime/web/index.html",
    "PLAN2.md",
    "PLAN3.md",
    "Plan.md",
    "README.md",
    ".github/workflows/adapter-tests.yml",
)
MINIMUM_TRACKED_FILES = 100
MINIMUM_DELETIONS_TO_CHECK = 20
MAX_DELETION_FRACTION = 0.05


def deletion_limit(parent_file_count: int) -> int:
    """Allow small cleanup, but stop broad deletion commits."""
    return max(MINIMUM_DELETIONS_TO_CHECK, int(parent_file_count * MAX_DELETION_FRACTION))


def evaluate_tree(paths: set[str], parent_file_count: int, deleted_paths: set[str]) -> list[str]:
    errors: list[str] = []
    missing = sorted(set(CRITICAL_PATHS) - paths)
    if missing:
        errors.append("missing critical paths: " + ", ".join(missing))
    if len(paths) < MINIMUM_TRACKED_FILES:
        errors.append(
            f"repository tree contains {len(paths)} tracked files; "
            f"minimum is {MINIMUM_TRACKED_FILES}"
        )
    limit = deletion_limit(parent_file_count)
    if len(deleted_paths) > limit:
        errors.append(
            f"commit deletes {len(deleted_paths)} files; budget is {limit} "
            f"(base tree: {parent_file_count})"
        )
    critical_deleted = sorted(set(CRITICAL_PATHS) & deleted_paths)
    if critical_deleted:
        errors.append("commit deletes critical paths: " + ", ".join(critical_deleted))
    return errors


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args])


def nul_paths(data: bytes) -> set[str]:
    return {item.decode("utf-8", "surrogateescape") for item in data.split(b"\\0") if item}


def main() -> int:
    target_ref = os.environ.get("REPOSITORY_GUARD_COMMIT", "HEAD")
    base_ref = os.environ.get("REPOSITORY_GUARD_BASE") or f"{target_ref}^"
    try:
        target = git("rev-parse", "--verify", target_ref).decode().strip()
        base = git("rev-parse", "--verify", base_ref).decode().strip()
    except subprocess.CalledProcessError:
        print(
            "ERROR: repository guard target/base is unavailable; "
            "fetch full history and verify workflow refs.",
            file=sys.stderr,
        )
        return 2

    current_paths = nul_paths(git("ls-tree", "-r", "-z", "--name-only", target))
    base_paths = nul_paths(git("ls-tree", "-r", "-z", "--name-only", base))
    deleted = base_paths - current_paths
    errors = evaluate_tree(current_paths, len(base_paths), deleted)
    if errors:
        print("REPOSITORY INTEGRITY GUARD: BLOCKED", file=sys.stderr)
        for error in errors:
            print(f" - {error}", file=sys.stderr)
        print(f"target: {target}", file=sys.stderr)
        print(f"base: {base}", file=sys.stderr)
        return 1
    print(
        "Repository integrity OK: "
        f"{len(current_paths)} tracked files; "
        f"{len(deleted)} deletions (budget {deletion_limit(len(base_paths))})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
