"""Verify downloaded model artifacts before loading; no network access."""
import hashlib
import json
from pathlib import Path, PurePosixPath


def verify_model(directory: Path, expected_repo: str) -> dict:
    directory = directory.resolve(strict=True)
    manifest_path = directory / "manifest.json"
    if manifest_path.is_symlink():
        raise ValueError("symlinked manifest")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("repo") != expected_repo:
        raise ValueError("unexpected model repository")
    revision = manifest.get("revision")
    hashes = manifest.get("sha256")
    if not isinstance(revision, str) or len(revision) != 40 or any(
            c not in "0123456789abcdef" for c in revision):
        raise ValueError("invalid immutable revision")
    if not isinstance(hashes, dict) or not hashes:
        raise ValueError("empty checksum manifest")
    actual = set()
    for p in directory.rglob("*"):
        if p.is_symlink():
            raise ValueError("symlinks not permitted")
        if p.is_file():
            name = p.relative_to(directory).as_posix()
            if name != "manifest.json" and ".cache" not in p.relative_to(directory).parts:
                actual.add(name)
    if actual != set(hashes):
        raise ValueError("artifact inventory mismatch")
    if not any(name.endswith(".safetensors") for name in actual):
        raise ValueError("missing safetensors")
    for name, expected in hashes.items():
        parts = PurePosixPath(name)
        if parts.is_absolute() or ".." in parts.parts or parts.as_posix() != name:
            raise ValueError("unsafe artifact path")
        if not isinstance(expected, str) or len(expected) != 64:
            raise ValueError("invalid checksum")
        h = hashlib.sha256()
        with (directory / name).open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                h.update(block)
        if h.hexdigest() != expected:
            raise ValueError("checksum mismatch: " + name)
    return {"repo": expected_repo, "revision": revision, "files": len(actual)}
