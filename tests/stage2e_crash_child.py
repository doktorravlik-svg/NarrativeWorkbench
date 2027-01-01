"""Child crash-injection script for Stage 2E extended matrix tests.

This script runs in a subprocess. Modes:
- set_source_policy: create a canonical scene draft, then call set_source_policy.
  The commit monkeypatch triggers os._exit(74) before the SQLite COMMIT.
- summary_taint: raise a Summary taint via _record_summary_taint_in_transaction
  and then call db.commit() (monkeypatched) to crash before the transaction commit.
- memory_task_retry: enqueue + claim a memory extraction task, then call
  retry_memory_task on its leased token.
- memory_task_complete: enqueue + claim a memory extraction task, then call
  complete_memory_task with an empty records result.

All memory modes and set_source_policy mode seed real fixtures (message, swipe,
revision, Candidate draft) so the adapter's provenance checks pass.
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from novelforge_adapter import Adapter

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"character.name": "mutable", "location.name": "mutable", "item.owner": "mutable"},
}

db_path, mode = sys.argv[1], sys.argv[2]

adapter = Adapter(db_path, REGISTRY)
adapter.ensure_branch("main", "story", "chat")


def make_crash():
    def crashing_commit():
        os._exit(74)
    return crashing_commit


def setup_scene_policy_source():
    """Create a project/book/chapter and a chapter draft, then return the draft uid."""
    p = adapter.create_writing_object("main", "project", "Story")
    b = adapter.create_writing_object("main", "book", "Book", p["project_uid"])
    c = adapter.create_writing_object("main", "chapter", "Chapter", b["book_uid"])
    version = adapter.get_state_version("main")
    draft = adapter.create_draft("main", "chapter", c["chapter_uid"], "Policy test", version)
    return draft["draft_uid"]


def setup_memory_task():
    """Seed message/swipe/revision and a Candidate draft, enqueue and claim a task."""
    version = adapter.get_state_version("main")
    adapter.db.exec(
        "INSERT INTO messages(message_uid,branch_uid,current_revision,current_swipe_uid,content_hash) "
        "VALUES('m1','main',1,'sw1',?)", ("a" * 64,))
    adapter.db.exec(
        "INSERT INTO message_revisions(message_uid,branch_uid,swipe_uid,revision,source_state_version,content_hash,parsed_payload,lifecycle_state,created_at) "
        "VALUES('m1','main','sw1',1,?,'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','{}','active',1)",
        (version,))
    adapter.db.exec(
        "INSERT INTO writing_freeform_documents(document_uid,story_uid,title,metadata,created_at,updated_at) "
        "VALUES('doc1','story','Doc','{}',1,1)")
    adapter.db.exec(
        "INSERT INTO writing_freeform_drafts "
        "(draft_uid,branch_uid,document_uid,version_no,content,content_hash,status,source_type,source_message_uid,source_swipe_uid,source_revision,created_at) "
        "VALUES('draft1','main','doc1',1,'Candidate text',?,'candidate','manual','m1','sw1',1,1)",
        (hashlib.sha256(b"Candidate text").hexdigest(),))
    queued = adapter.enqueue_memory_extraction(
        "main", "freeform", "doc1", "draft1", "m1", "sw1", 1,
        "a" * 64, version, profile_id="default", profile_version="1")
    claimed = adapter.claim_memory_task()
    if not claimed:
        raise SystemExit("failed to claim memory task")
    return claimed


if mode == "set_source_policy":
    draft_uid = setup_scene_policy_source()
    info = adapter.inspect_source_policy("main", "chapter_draft", draft_uid)
    if not info or not info.get("source_hash"):
        raise SystemExit("canonical source not found")
    adapter.db.commit = make_crash()
    adapter.set_source_policy(
        "main", "chapter_draft", draft_uid,
        visibility="character", epistemic_role="world_fact",
        known_by=["tester"], actor="tester",
        expected_revision=0, expected_source_hash=info["source_hash"],
        reason="crash test")
elif mode == "summary_taint":
    version = adapter.db.query(
        "SELECT state_version FROM branches WHERE branch_uid='main'")[0]["state_version"]
    now = version + 100
    src_hash = hashlib.sha256(b"test content").hexdigest()
    adapter.db.begin()
    adapter._record_summary_taint_in_transaction(
        "main", version, "src-uid", src_hash, "tester", "crash test", now)
    adapter.db.commit = make_crash()
    adapter.db.commit()
elif mode in ("memory_task_retry", "memory_task_complete"):
    task = setup_memory_task()
    adapter.db.commit = make_crash()
    if mode == "memory_task_retry":
        adapter.retry_memory_task(task["task_uid"], task["lease_token"], "transient")
    else:
        adapter.complete_memory_task(
            task["task_uid"], task["lease_token"],
            {"records": [], "rationale": "crash test"})
else:
    raise SystemExit("unknown crash mode")

# If we reach this point, no commit was attempted (or the operation completed
# without committing). The test expects rc 74; exiting 73 marks that no crash.
os._exit(73)
