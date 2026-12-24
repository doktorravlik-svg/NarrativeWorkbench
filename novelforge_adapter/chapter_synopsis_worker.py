"""Opt-in, transport-injected chapter synopsis worker. No background activation."""
from novelforge_runtime.providers import load_provider_config, provider_config_fingerprint

class SynopsisProviderMismatch(ValueError):
    """Pinned provider identity cannot be reproduced."""

class SynopsisLeaseLost(RuntimeError):
    """Worker must stop publishing or retrying under a lost lease."""

def run_chapter_synopsis(adapter, task, generate, config_loader=load_provider_config):
    """Process an already claimed synopsis. generate runs outside every DB transaction.

    generate(config, source_content, profile_id, profile_version, checkpoint)
    returns synopsis text. It must honor its own transport timeouts; checkpoint
    renews the lease and raises when it is lost. No raw exception is persisted.
    """
    uid, token = task["task_uid"], task["lease_token"]
    def checkpoint():
        if not adapter.heartbeat_memory_task(uid, token):
            raise SynopsisLeaseLost("synopsis lease lost")
    try:
        if task["task_type"] != adapter.MEMORY_TASK_CHAPTER_SYNOPSIS:
            raise SynopsisProviderMismatch("unsupported worker task")
        config = config_loader(selected=task["provider_id"])
        pin = (config["id"], config["type"], config["model"], provider_config_fingerprint(config))
        expected = (task["provider_id"], task["provider_type"], task["model_id"], task["config_fingerprint"])
        if task["provider_config_version"] != 1 or task["pin_policy"] != "strict" or pin != expected:
            raise SynopsisProviderMismatch("provider configuration changed")
    except (ValueError, KeyError, TypeError):
        if not adapter.quarantine_memory_task(uid, token, "provider pin mismatch or invalid configuration"):
            raise SynopsisLeaseLost("synopsis lease lost")
        return {"status": "quarantined", "task_uid": uid}
    checkpoint()
    try:
        text = generate(config, task["input_payload"]["source_content"],
                        task["profile_id"], task["profile_version"], checkpoint)
    except SynopsisLeaseLost:
        raise
    except Exception:
        if not adapter.retry_memory_task(uid, token, "provider generation failed"):
            raise SynopsisLeaseLost("synopsis lease lost")
        return {"status": "retry_wait", "task_uid": uid}
    checkpoint()
    return adapter.complete_memory_task(uid, token, {
        "synopsis_text": text, "source_manifest_hash": task["source_content_hash"],
        "generator_version": task["model_id"], "profile_version": task["profile_version"]})
