"""Opt-in, transport-injected chapter synopsis worker. No background activation."""
import hashlib
import time
from novelforge_runtime.providers import load_provider_config, provider_config_fingerprint

class SynopsisProviderMismatch(ValueError):
    """Pinned provider identity cannot be reproduced."""

class SynopsisLeaseLost(RuntimeError):
    """Worker must stop publishing or retrying under a lost lease."""

def run_chapter_synopsis(adapter, task, generate, config_loader=load_provider_config, *, observer=None):
    """Optional telemetry wrapper; observer failure cannot change durable task outcome."""
    started = time.monotonic()
    output = None
    generation_error = None

    def measured(*args):
        nonlocal output, generation_error
        try:
            output = generate(*args)
            return output
        except Exception as exc:
            generation_error = exc
            raise

    def report(**kwargs):
        if observer is None:
            return
        try:
            observer.on_llm_task_finished(
                duration_ms=(time.monotonic() - started) * 1000, **kwargs)
        except Exception:
            # Telemetry is never authoritative for lease or completion.
            return

    try:
        result = _run_chapter_synopsis(adapter, task, measured, config_loader)
    except SynopsisLeaseLost:
        raise
    except TimeoutError:
        report(schema_valid=False, timed_out=True)
        raise
    except ConnectionError:
        report(schema_valid=False, provider_unreachable=True)
        raise
    if generation_error is not None:
        report(schema_valid=False,
               timed_out=isinstance(generation_error, TimeoutError),
               provider_unreachable=isinstance(generation_error, ConnectionError))
    elif isinstance(result, dict) and result.get("status") == "completed":
        report(schema_valid=True, output_text=output if isinstance(output, str) else "")
    elif isinstance(result, dict) and result.get("status") == "quarantined" and output is not None:
        report(schema_valid=False, quarantined=True)
    return result


def _run_chapter_synopsis(adapter, task, generate, config_loader):

    """Process an already claimed synopsis. generate runs outside every DB transaction.

    generate(config, source_content, profile_id, profile_version, checkpoint)
    returns synopsis text. It must honor its own transport timeouts; checkpoint
    renews the lease and raises when it is lost. No raw exception is persisted.
    """
    uid, token = task["task_uid"], task["lease_token"]
    def checkpoint():
        if not adapter.heartbeat_memory_task(uid, token):
            raise SynopsisLeaseLost("synopsis lease lost")
    # Validate the exact claimed snapshot before spending model resources.
    # Completion still revalidates under its own write transaction.
    try:
        raw = adapter._memory_json_bytes(task["input_payload"])
        if (len(raw) > adapter.MEMORY_INPUT_MAX_BYTES
                or hashlib.sha256(raw).hexdigest() != task["input_hash"]):
            raise SynopsisProviderMismatch("invalid input snapshot")
    except (KeyError, TypeError, ValueError):
        if not adapter.quarantine_memory_task(uid, token, "invalid synopsis input snapshot"):
            raise SynopsisLeaseLost("synopsis lease lost")
        return {"status": "quarantined", "task_uid": uid}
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
    except OSError:
        if not adapter.retry_memory_task(uid, token, "provider configuration temporarily unavailable"):
            raise SynopsisLeaseLost("synopsis lease lost")
        return {"status": "retry_wait", "task_uid": uid}
    checkpoint()
    if not adapter._chapter_synopsis_source_is_current(task):
        adapter.cancel_stale_memory_tasks(task["branch_uid"])
        raise SynopsisLeaseLost("synopsis source is no longer current")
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
