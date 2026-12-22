"""Provider-neutral, one-task memory extraction subprocess.

This process performs inference only. It never opens SQLite or writes Canon;
the parent SillyTavern plugin owns leases/heartbeats and the JSONL Adapter worker
owns atomic completion into pending Canon Proposals.
"""
import json
import os
import sys

from novelforge_runtime.canon_extract import CANON_EXTRACTOR_INSTRUCTION, _extract_json_array
from novelforge_runtime.providers import create_provider, load_provider_config


MAX_INPUT_CHARS = 200_000
MAX_RECORDS = 100
MAX_OUTPUT_CHARS = 128 * 1024


def extract(task, client_factory=None):
    if not isinstance(task, dict) or task.get("task_type") != "extract_proposals_from_candidate":
        raise ValueError("unsupported_task_type")
    payload = task.get("input_payload")
    if not isinstance(payload, dict):
        raise ValueError("invalid_task_payload")
    text = payload.get("candidate_content")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_INPUT_CHARS:
        raise ValueError("invalid_candidate_text")
    target_type = payload.get("target_type")
    target_uid = payload.get("target_uid")
    draft_uid = payload.get("draft_uid")
    if target_type not in ("freeform", "scene", "chapter") or not all(
            isinstance(value, str) and value for value in (target_uid, draft_uid)):
        raise ValueError("invalid_candidate_identity")

    config = load_provider_config()
    client = (client_factory or create_provider)(config)
    system = CANON_EXTRACTOR_INSTRUCTION + (
        "\nThis is asynchronous extraction from an immutable Candidate snapshot. "
        "Return ONLY a JSON array, with at most 100 records. Do not claim approval "
        "or acceptance. Use only facts explicitly established by the Candidate."
    )
    user = (
        "Extract durable facts from this Candidate. "
        "(target_type=%s; target_uid=%s; draft_uid=%s).\n"
        "<candidate_text>\n%s\n</candidate_text>"
        % (target_type, target_uid, draft_uid, text)
    )
    # A deliberately conservative profile. Provider-specific sampling rules,
    # credentials and transport remain in the shared provider factory/client.
    raw = client.chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        model=config["model"],
        profile={"temperature": 0.2, "max_tokens": 4096},
        stream=False,
        request_uid="nf-memory-" + str(task.get("task_uid", "")),
    )
    if not isinstance(raw, str) or len(raw) > MAX_OUTPUT_CHARS:
        raise ValueError("invalid_or_oversized_model_response")
    records = _extract_json_array(raw)
    if records is None or len(records) > MAX_RECORDS:
        raise ValueError("model_response_not_valid_json_record_array")
    if any(not isinstance(record, dict) for record in records):
        raise ValueError("model_response_contains_non_object_record")
    return {
        "records": records,
        "rationale": "Extracted from immutable Candidate by the configured local/provider model.",
    }


def main():
    try:
        line = sys.stdin.readline(MAX_INPUT_CHARS * 2 + 1024)
        if not line or len(line) >= MAX_INPUT_CHARS * 2 + 1024:
            raise ValueError("invalid_task_envelope")
        request = json.loads(line)
        result = extract(request.get("task"))
        encoded = json.dumps({"ok": True, "result": result}, ensure_ascii=False, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > MAX_OUTPUT_CHARS:
            raise ValueError("extraction_result_exceeds_output_limit")
        sys.stdout.write(encoded + "\n")
        sys.stdout.flush()
    except (ValueError, TypeError, KeyError) as exc:
        code = str(exc)[:120] or "invalid_extraction_input"
        sys.stdout.write(json.dumps({"ok": False, "permanent": True, "error_code": code}) + "\n")
        sys.stdout.flush()
        raise SystemExit(2)
    except Exception as exc:
        # Do not echo provider messages, response bodies, endpoints or secrets.
        sys.stdout.write(json.dumps({"ok": False, "permanent": False,
                                     "error_code": "provider_" + type(exc).__name__}) + "\n")
        sys.stdout.flush()
        raise SystemExit(1)


if __name__ == "__main__":
    main()
