#!/usr/bin/env python3
"""Provision a real Adapter branch/mapping + policy registry for the live ST smoke.

CI/operator tooling only: the live SillyTavern runtime smoke uses this to exercise
the production `/world-info/authorize` route against the real Adapter worker.
"""
import json
import os
import sys
from pathlib import Path


def main(argv):
    if len(argv) != 9:
        raise SystemExit(
            "usage: st_world_info_live_fixture.py <db> <field_registry> <policy_registry> "
            "<branch_uid> <avatar> <pov_uid> <book_name> <allowed_uid> <allowed_content>")
    (db_path, field_registry, policy_registry, branch_uid, avatar, pov_uid,
     book_name, allowed_uid, allowed_content) = argv
    repo_root = Path(__file__).resolve().parents[1]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    os.environ["NOVELFORGE_WORLD_INFO_POLICY_REGISTRY_PATH"] = policy_registry
    from novelforge_adapter import Adapter
    from novelforge_adapter.world_info import world_info_source_digest

    registry = json.loads(Path(field_registry).read_text(encoding="utf-8"))
    adapter = Adapter(db_path, registry)
    try:
        rows = adapter.db.query(
            "SELECT project_uid FROM writing_projects WHERE story_uid="
            "(SELECT story_uid FROM branches WHERE branch_uid=?)", (branch_uid,))
        if not rows:
            adapter.create_writing_object(branch_uid, "project", "Live WI Project")
        version = adapter.get_state_version(branch_uid)
        adapter.set_world_info_pov_mapping(
            branch_uid, avatar, pov_uid, expected_version=version,
            expected_revision=0, reason="live smoke mapping", actor="live-smoke")
    finally:
        adapter.close()

    uid = int(allowed_uid) if allowed_uid.isdigit() else allowed_uid
    policy = {
        "branch_uid": branch_uid, "book": book_name, "source_uid": uid,
        "source_hash": world_info_source_digest({"uid": uid, "content": allowed_content}),
        "host_revision": 1, "policy_revision": 1, "visibility": "character",
        "epistemic_role": "world_fact", "known_by": [],
    }
    serialized = json.dumps({"version": 1, "policies": [policy]}, ensure_ascii=False)
    target = Path(policy_registry)
    temporary = target.with_name(target.name + ".provision." + str(os.getpid()) + ".tmp")
    temporary.write_text(serialized, encoding="utf-8")
    os.replace(temporary, target)
    print(json.dumps({"provisioned": True}))


if __name__ == "__main__":
    main(sys.argv[1:])
