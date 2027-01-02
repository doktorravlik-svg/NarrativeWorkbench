"""Shared synopsis preflight validation (Stage 2D-1: unified pin/quarantine path).

Both the standalone ST subprocess (`sillytavern-server-plugin/memory_inference.py`)
and the Adapter-side worker (`novelforge_adapter/chapter_synopsis_worker.py`)
must validate the same provider pin policy and manifest snapshot before any
model resources are spent.  This module is the single source of truth for those
checks so the two execution paths cannot silently diverge (plan 2D-1:
"не оставлять две расходящиеся реализации pin/quarantine").
"""
import hashlib
import json


class SynopsisProviderMismatch(ValueError):
    """Pinned provider identity cannot be reproduced (quarantine, not retry)."""


class SynopsisManifestMismatch(ValueError):
    """Task payload/manifest hash identity mismatch (quarantine, not retry)."""


def validate_synopsis_task_pin(task, config, fingerprint_fn):
    """Validate that a claimed synopsis task matches the pinned provider.

    ``task`` must carry the strict pin fields recorded at enqueue time:
    ``provider_id``, ``provider_type``, ``model_id``, ``config_fingerprint``,
    ``provider_config_version`` (must be 1) and ``pin_policy`` (must be
    "strict").  ``config`` is the freshly loaded provider profile and
    ``fingerprint_fn`` maps a config dict to its fingerprint string.

    Raises :class:`SynopsisProviderMismatch` on any divergence.  Both the
    worker and the subprocess call this *before* the LLM request, then quarantine
    (worker) or fail-closed (subprocess) on mismatch.
    """
    fields = ("provider_id", "provider_type", "model_id",
              "config_fingerprint", "provider_config_version", "pin_policy")
    for key in fields:
        value = task.get(key)
        if value is None or value == "":
            raise SynopsisProviderMismatch("legacy_task_provider_unpinned")
    if task["pin_policy"] != "strict":
        raise SynopsisProviderMismatch("unsupported_provider_pin_policy")
    if int(task["provider_config_version"]) != 1:
        raise SynopsisProviderMismatch("unsupported_provider_pin_policy")
    pin = (config.get("id"), config.get("type"), config.get("model"),
           fingerprint_fn(config))
    expected = (task["provider_id"], task["provider_type"],
                task["model_id"], task["config_fingerprint"])
    if pin != expected:
        raise SynopsisProviderMismatch("provider_pin_mismatch")


def validate_synopsis_manifest_digest(task, *, payload_key="input_payload"):
    """Validate the synopsis manifest hash and identity fields of a task.

    The manifest hash must match a canonical JSON encoding of the manifest,
    and the task must be a chapter-scene-summary rollup targeting a chapter
    with at least two scenes.  Raises
    :class:`SynopsisManifestMismatch` on any mismatch so callers quarantine
    the task instead of spending model tokens on a stale snapshot.
    """
    payload = task.get(payload_key)
    if not isinstance(payload, dict):
        raise SynopsisManifestMismatch("invalid_synopsis_payload")
    manifest = payload.get("manifest")
    source = payload.get("source_content")
    digest = payload.get("manifest_hash")
    if (not isinstance(manifest, dict) or not isinstance(source, str)
            or not source.strip()
            or payload.get("mode") != "scene_summary_rollup"
            or payload.get("model_call_required") is not True
            or payload.get("chapter_projection_created") is not False):
        raise SynopsisManifestMismatch("invalid_synopsis_payload")
    scenes = manifest.get("scenes")
    if (task.get("target_type") != "chapter"
            or task.get("target_uid") != manifest.get("chapter_uid")
            or task.get("branch_uid") != manifest.get("branch_uid")
            or not isinstance(scenes, list) or len(scenes) < 2
            or len(scenes) > 500):
        raise SynopsisManifestMismatch("invalid_synopsis_identity")
    manifest_bytes = json.dumps(
        manifest, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode("utf-8")
    if (not isinstance(digest, str)
            or hashlib.sha256(manifest_bytes).hexdigest() != digest
            or task.get("source_content_hash") != digest
            or int(task.get("source_state_version", -1))
            != int(manifest.get("source_state_version", -2))):
        raise SynopsisManifestMismatch("synopsis_manifest_hash_mismatch")
    expected_sections = ["## Scene %s" % item.get("scene_uid") for item in scenes]
    prior = -1
    for section in expected_sections:
        position = source.find(section)
        if position <= prior:
            raise SynopsisManifestMismatch("synopsis_source_order_mismatch")
        prior = position
    return {"manifest": manifest, "source": source, "digest": digest}