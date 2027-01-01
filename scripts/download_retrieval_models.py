"""Explicitly download and checksum optional retrieval models; never run at startup."""
import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from novelforge_runtime.retrieval_model_verify import verify_model

MODELS = {
    "blink-int8": "minishlab/blink-multilingual-64M-int8",
    "shimmer": "minishlab/shimmer-multilingual",
    "blink-fp32": "minishlab/blink-multilingual-64M",
}


def default_models_dir() -> Path:
    """Resolve model storage consistently with Stage 2F data-dir rules."""
    env_models = os.environ.get("NOVELFORGE_MODELS_DIR", "").strip()
    if env_models:
        return Path(env_models).expanduser()
    env_data = os.environ.get("NOVELFORGE_DATA_DIR", "").strip()
    if env_data:
        return Path(env_data).expanduser() / "models"
    repo_root = Path(__file__).resolve().parent.parent
    if (repo_root / "pyproject.toml").is_file():
        return repo_root / "models"
    return Path.home() / ".novelforge" / "models"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify_existing(destination: Path, repo: str, expected_revision: str | None = None) -> dict | None:
    manifest_path = destination / "manifest.json"
    if not destination.exists() or not any(destination.iterdir()):
        return None
    if not manifest_path.is_file():
        raise RuntimeError(
            f"Nonempty destination {destination} without manifest.json; "
            "remove it manually or pass a clean --output directory"
        )
    existing = verify_model(destination, repo)
    if expected_revision is not None and existing.get("revision") != expected_revision:
        raise RuntimeError(
            f"Destination {destination} holds revision {existing.get('revision')}, "
            f"expected {expected_revision}; use a fresh output directory"
        )
    return existing


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download and verify optional offline retrieval models (Model2Vec)."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=default_models_dir(),
        help="Target directory for verified model folders (default: NOVELFORGE_MODELS_DIR / NOVELFORGE_DATA_DIR/models / ./models)",
    )
    parser.add_argument(
        "--fp32",
        action="store_true",
        help="Also download full-precision blink-fp32 (~256 MB)",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify already downloaded models offline without network access",
    )
    args = parser.parse_args()

    selected = {
        name: repo
        for name, repo in MODELS.items()
        if name != "blink-fp32" or args.fp32
    }

    if args.verify_only:
        for name, repo in selected.items():
            destination = args.output / name
            existing = _verify_existing(destination, repo)
            if existing is None:
                raise RuntimeError(f"Missing model directory for {repo}: {destination}")
            print(f"{repo}@{existing['revision']}: verified offline ({destination})")
        return 0

    try:
        from huggingface_hub import HfApi, snapshot_download
    except ImportError as exc:
        raise RuntimeError(
            "huggingface_hub is required only for explicit model download. "
            "Install it in your dev/tools environment: pip install huggingface_hub"
        ) from exc

    api = HfApi()
    args.output.mkdir(parents=True, exist_ok=True)

    for name, repo in selected.items():
        destination = args.output / name
        revision = api.model_info(repo, revision="main").sha
        if not revision:
            raise RuntimeError(f"Cannot resolve revision for {repo}")

        existing = _verify_existing(destination, repo, expected_revision=revision)
        if existing is not None:
            print(f"{repo}@{revision}: already verified ({destination})")
            continue

        # Download into a sibling staging dir so interrupted transfers never leave a broken destination
        staging_root = Path(tempfile.mkdtemp(prefix=f".tmp-{name}-", dir=str(args.output)))
        try:
            staging_model = staging_root / "model"
            staging_cache = staging_root / "hf_cache"
            path = Path(
                snapshot_download(
                    repo_id=repo,
                    revision=revision,
                    local_dir=staging_model,
                    cache_dir=staging_cache,
                    allow_patterns=["*.json", "*.safetensors", "*.txt", "*.md", "*.model"],
                )
            )
            cache_meta = path / ".cache"
            if cache_meta.exists():
                shutil.rmtree(cache_meta, ignore_errors=True)

            weights = list(path.rglob("*.safetensors"))
            if not weights:
                raise RuntimeError(f"No .safetensors weights found in {repo}@{revision}")

            files = [
                p
                for p in sorted(path.rglob("*"))
                if p.is_file() and p.name != "manifest.json"
            ]
            hashes = {p.relative_to(path).as_posix(): sha256(p) for p in files}
            total_bytes = sum(p.stat().st_size for p in files)

            manifest = {
                "repo": repo,
                "revision": revision,
                "total_bytes": total_bytes,
                "downloaded_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "sha256": hashes,
            }
            (path / "manifest.json").write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            verify_model(path, repo)

            if destination.exists():
                destination.rmdir()  # succeeds only if empty
            staging_model.rename(destination)
            print(f"{repo}@{revision}: {len(hashes)} files, {total_bytes} bytes -> {destination}")
        finally:
            shutil.rmtree(staging_root, ignore_errors=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
