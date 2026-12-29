"""Explicitly download and checksum optional retrieval models; never run at startup."""
import argparse
import hashlib
import json
from pathlib import Path
from novelforge_runtime.retrieval_model_verify import verify_model

MODELS = {
    "blink-int8": "minishlab/blink-multilingual-64M-int8",
    "shimmer": "minishlab/shimmer-multilingual",
    "blink-fp32": "minishlab/blink-multilingual-64M",
}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("models"))
    parser.add_argument("--fp32", action="store_true")
    args = parser.parse_args()
    from huggingface_hub import HfApi, snapshot_download

    api = HfApi()
    args.output.mkdir(parents=True, exist_ok=True)
    for name, repo in MODELS.items():
        if name == "blink-fp32" and not args.fp32:
            continue
        revision = api.model_info(repo, revision="main").sha
        if not revision:
            raise RuntimeError(f"Cannot resolve revision for {repo}")
        destination = args.output / name
        if destination.exists() and any(destination.iterdir()):
            manifest_path = destination / "manifest.json"
            if manifest_path.is_file():
                existing = verify_model(destination, repo)
                if existing["revision"] == revision:
                    print(f"{repo}@{revision}: already verified")
                    continue
            raise RuntimeError(f"Nonempty destination {destination}; use a fresh output directory")
        path = Path(snapshot_download(
            repo_id=repo, revision=revision, local_dir=destination,
            allow_patterns=["*.json", "*.safetensors", "*.txt", "*.md", "*.model"],
        ))
        weights = list(path.rglob("*.safetensors"))
        if not weights:
            raise RuntimeError(f"No safetensors in {repo}")
        hashes = {
            p.relative_to(path).as_posix(): sha256(p)
            for p in sorted(path.rglob("*"))
            if p.is_file() and ".cache" not in p.relative_to(path).parts
            and p.name != "manifest.json"
        }
        manifest = {"repo": repo, "revision": revision, "sha256": hashes}
        (path / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        verify_model(path, repo)
        print(f"{repo}@{revision}: {len(hashes)} files")


if __name__ == "__main__":
    main()
