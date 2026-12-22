#!/usr/bin/env python3
"""Load the deterministic Estaran reference fixture into a local NovelForge SQLite DB.

Usage:
  python tests/load_reference_project.py --db ./local_test_runs/estaran_reference.db --reset
  python tests/load_reference_project.py --db ./local_test_runs/estaran_reference.db --check-only
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from novelforge_adapter import Adapter

FIXTURE_PATH = ROOT / "tests" / "fixtures" / "novelforge_reference_project.json"
REGISTRY = {"default_scope_policy": "quarantine", "dynamic_path_rules": [],
            "fields": {"item.owner": "mutable"}}


def canonical_hash(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def load_fixture(db_path: Path, reset: bool = False, check_only: bool = False):
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    project = fixture["project"]
    if reset:
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(db_path) + suffix)
            if candidate.exists():
                candidate.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if check_only and not db_path.exists():
        raise SystemExit("Database does not exist: " + str(db_path))

    adapter = Adapter(str(db_path), REGISTRY)
    try:
        branch_uid = project["branch_uid"]
        if check_only:
            verify(adapter, fixture)
            return
        existing = adapter.db.query("SELECT branch_uid FROM branches WHERE branch_uid=?", (branch_uid,))
        if existing:
            raise SystemExit("Fixture branch already exists. Use --reset only on a disposable test DB.")
        adapter.ensure_branch(branch_uid, project["story_uid"], project["chat_uid"])

        for entity in fixture["entities"]:
            adapter.db.exec(
                "INSERT INTO entities(entity_uid,branch_uid,entity_type,normalized_name) VALUES(?,?,?,?)",
                (entity["entity_uid"], branch_uid, entity["entity_type"], entity["normalized_name"]))

        for card in fixture["lore_cards"]:
            payload = json.dumps(card["payload"], ensure_ascii=False, sort_keys=True)
            adapter.db.exec(
                "INSERT INTO init_cards(card_uid,branch_uid,card_type,entity_id,content_hash,payload,lifecycle_state) "
                "VALUES(?,?,?,?,?,?,'active')",
                (card["card_uid"], branch_uid, card["card_type"], card["entity_id"],
                 canonical_hash(card["payload"]), payload))

        for event in fixture["events"]:
            payload = dict(event)
            adapter.db.exec(
                "INSERT INTO events(event_uid,branch_uid,seq,when_day,when_clock,actors,action,outcome,consequence,"
                "priority,offscreen,channel,content_hash,lifecycle_state) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'active')",
                (event["event_uid"], branch_uid, event["seq"], event["when_day"], event["when_clock"],
                 json.dumps(event["actors"], ensure_ascii=False), event["action"], event["outcome"],
                 event["consequence"], event["priority"], int(event["offscreen"]), event["channel"],
                 canonical_hash(payload)))

        event_by_uid = {e["event_uid"]: e for e in fixture["events"]}
        entity_uids = {e["entity_uid"] for e in fixture["entities"]}
        for record in fixture["ledger"]:
            if record["entity_uid"] not in entity_uids or record["ref_event_uid"] not in event_by_uid:
                raise ValueError("Unresolved fixture reference in " + record["record_uid"])
            adapter.db.exec(
                "INSERT INTO ledger(record_uid,branch_uid,entity_uid,idempotency_key,rec_type,field_path,scope,"
                "ref_event_uid,was_value,now_value,cause,when_day,when_clock,certainty,assertion_status,"
                "lifecycle_state,known_by,links,source,reveal_condition,record_version,source_revision,content_hash) "
                "VALUES(?,?,?,?,?,?,?,?,NULL,?,?,?,?,?,'active','active',?,?,?,?,1,1,?)",
                (record["record_uid"], branch_uid, record["entity_uid"], record["idempotency_key"],
                 record["rec_type"], record["field_path"], record["scope"], record["ref_event_uid"],
                 record["now_value"], record["cause"], record["when_day"], None, record["certainty"],
                 json.dumps(record["known_by"]), json.dumps(record["links"]), record["source"],
                 record["reveal_condition"], canonical_hash(record)))

        for dep in fixture["record_dependencies"]:
            adapter.db.exec("INSERT INTO record_deps(parent_record_uid,child_record_uid) VALUES(?,?)",
                            (dep["parent_record_uid"], dep["child_record_uid"]))

        scene = fixture["scene"]
        adapter.db.exec(
            "INSERT INTO scene_state(scene_uid,branch_uid,region,location,when_day,weather,present,goal,unfinished,"
            "intents,hooks,payload,updated_at,lifecycle_state,content_hash) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'active',?)",
            (scene["scene_uid"], branch_uid, scene["region"], scene["location"], scene["when_day"],
             scene["weather"], json.dumps(scene["present"]), scene["goal"], json.dumps(scene["unfinished"]),
             json.dumps(scene["intents"]), json.dumps(scene["hooks"]),
             json.dumps(scene["payload"], ensure_ascii=False, sort_keys=True), 1, canonical_hash(scene)))
        adapter.db.exec("UPDATE branches SET state_version=1 WHERE branch_uid=?", (branch_uid,))
        verify(adapter, fixture)
        print("Loaded reference project:", project["title"])
        print("Database:", db_path.resolve())
        print("Branch:", branch_uid)
    finally:
        adapter.close()


def verify(adapter, fixture):
    branch_uid = fixture["project"]["branch_uid"]
    expected = fixture["expected"]["counts"]
    tables = {"entities": "entities", "lore_cards": "init_cards", "events": "events",
              "ledger": "ledger", "record_dependencies": "record_deps"}
    for key, table in tables.items():
        actual = adapter.db.query("SELECT COUNT(*) AS n FROM " + table +
                                  (" WHERE branch_uid=?" if table != "record_deps" else
                                   " WHERE parent_record_uid IN (SELECT record_uid FROM ledger WHERE branch_uid=?)"),
                                  (branch_uid,))[0]["n"]
        if actual != expected[key]:
            raise AssertionError("%s: expected %s, got %s" % (key, expected[key], actual))
    fk_errors = adapter.db.query("PRAGMA foreign_key_check")
    if fk_errors:
        raise AssertionError("Foreign-key check failed: " + repr([dict(x) for x in fk_errors]))
    event = adapter.db.query("SELECT actors FROM events WHERE branch_uid=? AND seq=3", (branch_uid,))[0]
    if json.loads(event["actors"]) != ["maelin"]:
        raise AssertionError("Event actor payload changed during fixture load")
    secret = adapter.db.query("SELECT known_by,now_value FROM ledger WHERE record_uid='rec-secret'")[0]
    if json.loads(secret["known_by"]) != ["maelin"]:
        raise AssertionError("Secret ACL fixture was changed")
    if fixture["expected"]["pov_visibility"]["lyra"]["secret_text_must_not_appear"] not in secret["now_value"]:
        raise AssertionError("Secret text sentinel is missing from the source fixture")
    print("Reference fixture verification: PASS")
    print("Counts:", json.dumps(expected, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "local_test_runs" / "estaran_reference.db")
    parser.add_argument("--reset", action="store_true", help="Delete this DB and its WAL/SHM files before loading.")
    parser.add_argument("--check-only", action="store_true", help="Verify an already-loaded fixture DB.")
    args = parser.parse_args()
    if args.reset and args.check_only:
        parser.error("--reset and --check-only cannot be combined")
    load_fixture(args.db, reset=args.reset, check_only=args.check_only)


if __name__ == "__main__":
    main()
