"""Process-crash and cross-connection optimistic-write regressions for Ledger storage.

These tests deliberately terminate a child interpreter. They validate SQLite's
transaction boundary and the Adapter's startup handling of a durable prepared
WAL record; they never touch a user's project database.
"""
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from novelforge_adapter import Adapter
from novelforge_adapter.common import VersionConflict

REGISTRY = {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"character.name": "mutable", "location.name": "mutable", "item.owner": "mutable"},
}

_CRASH_SCRIPT = r"""
import os
import sys
import time
from novelforge_adapter import Adapter

db_path, mode = sys.argv[1], sys.argv[2]
adapter = Adapter(db_path, {
    "default_scope_policy": "quarantine",
    "dynamic_path_rules": [],
    "fields": {"character.name": "mutable", "location.name": "mutable", "item.owner": "mutable"},
})
if mode == "uncommitted":
    adapter.db.begin()
    adapter.db.exec(
        "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
        ("crash-uncommitted", 1, "prepared", "main", "{}", time.time()))
elif mode == "durable-prepared":
    adapter.db.exec(
        "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
        ("crash-prepared", 1, "prepared", "main",
         '{"pre_image":{},"staged":{},"expected_version":0}', time.time()))
elif mode.startswith("commit-after-"):
    target_state = mode[len("commit-after-"):]
    original_wal = adapter._wal

    def crash_after_wal(txid, state, branch_uid, payload):
        original_wal(txid, state, branch_uid, payload)
        if state == target_state:
            os._exit(74)

    adapter._wal = crash_after_wal
    record = {
        "type": "item", "id": "crash-key", "field": "owner", "scope": "mutable",
        "ref": "E0001", "was": "none", "now": "a", "cause": "crash test",
        "when": "Day 1, 10:00", "certainty": "confirmed", "status": "active"
    }
    adapter.commit("main", [record], "crash-message", "swipe-a",
                   expected_version=0, source_revision=1)
else:
    raise SystemExit("unknown crash mode")
os._exit(73)
"""


class LedgerCrashRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db_path = str(Path(self.tmp.name) / "crash.db")
        adapter = Adapter(self.db_path, REGISTRY)
        adapter.ensure_branch("main", "story", "chat")
        adapter.close()

    def _crash_child(self, mode):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        result = subprocess.run(
            [sys.executable, "-c", _CRASH_SCRIPT, self.db_path, mode],
            cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 73, result.stdout + result.stderr)

    def test_process_exit_before_sqlite_commit_leaves_no_partial_wal(self):
        self._crash_child("uncommitted")
        adapter = Adapter(self.db_path, REGISTRY)
        try:
            rows = adapter.db.query("SELECT * FROM wal WHERE txid='crash-uncommitted'")
            self.assertEqual(rows, [])
            self.assertTrue(adapter.get_recovery_status()["ok"])
        finally:
            adapter.close()

    def test_crash_at_each_ledger_wal_boundary_rolls_back_the_entire_commit(self):
        for state in ("prepared", "applied", "verified", "committed"):
            with self.subTest(wal_state=state):
                path = str(Path(self.tmp.name) / ("boundary-" + state + ".db"))
                seed = Adapter(path, REGISTRY)
                seed.ensure_branch("main", "story", "chat")
                seed.ingest_events("main", [{
                    "seq": 1, "when": "Day 1, 10:00", "actors": "a",
                    "action": "arrived", "outcome": "met",
                    "consequence": "new lead", "priority": "P2"
                }], "seed-message")
                seed.close()

                env = os.environ.copy()
                env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
                result = subprocess.run(
                    [sys.executable, "-c", _CRASH_SCRIPT, path,
                     "commit-after-" + state],
                    cwd=str(ROOT), env=env, capture_output=True,
                    text=True, timeout=20)
                self.assertEqual(result.returncode, 74, result.stdout + result.stderr)

                recovered = Adapter(path, REGISTRY)
                try:
                    self.assertEqual(recovered.get_state_version("main"), 0)
                    self.assertEqual(recovered.db.query(
                        "SELECT * FROM ledger WHERE branch_uid='main'"), [])
                    self.assertEqual(recovered.db.query(
                        "SELECT * FROM wal"), [])
                    self.assertEqual(recovered.db.query(
                        "SELECT * FROM messages WHERE message_uid='crash-message'"), [])
                    self.assertTrue(recovered.get_recovery_status()["ok"])
                finally:
                    recovered.close()

    def test_malformed_or_non_object_wal_payload_is_quarantined_for_manual_recovery(self):
        for suffix, raw_payload in (("invalid-json", "{not-json"),
                                    ("json-array", "[]"),
                                    ("invalid-pre-image", '{"pre_image": []}')):
            with self.subTest(payload=suffix):
                path = str(Path(self.tmp.name) / (suffix + ".db"))
                seed = Adapter(path, REGISTRY)
                seed.ensure_branch("main", "story", "chat")
                seed.db.exec(
                    "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) "
                    "VALUES (?,?,?,?,?,?)",
                    ("bad-" + suffix, 1, "prepared", "main", raw_payload, 100))
                seed.close()

                recovered = Adapter(path, REGISTRY)
                try:
                    rows = recovered.db.query(
                        "SELECT state FROM wal WHERE txid=? ORDER BY seq",
                        ("bad-" + suffix,))
                    self.assertEqual([row["state"] for row in rows],
                                     ["prepared", "needs_manual"])
                    status = recovered.get_recovery_status()
                    self.assertFalse(status["ok"])
                    self.assertEqual(status["needs_manual_count"], 1)
                    self.assertEqual(status["needs_manual"][0]["reason"],
                                     "malformed WAL payload")
                finally:
                    recovered.close()

    def test_durable_prepared_wal_is_recovered_after_process_exit(self):
        self._crash_child("durable-prepared")
        adapter = Adapter(self.db_path, REGISTRY)
        try:
            rows = adapter.db.query(
                "SELECT state FROM wal WHERE txid='crash-prepared' ORDER BY seq")
            self.assertEqual([row["state"] for row in rows], ["prepared", "rolled_back"])
            self.assertTrue(adapter.get_recovery_status()["ok"])
            # Reopening a second time must be idempotent.
        finally:
            adapter.close()
        reopened = Adapter(self.db_path, REGISTRY)
        try:
            rows = reopened.db.query(
                "SELECT state FROM wal WHERE txid='crash-prepared' ORDER BY seq")
            self.assertEqual([row["state"] for row in rows], ["prepared", "rolled_back"])
            self.assertTrue(reopened.get_recovery_status()["ok"])
        finally:
            reopened.close()


class BranchVersionConcurrencyTests(unittest.TestCase):
    def test_public_ledger_commit_race_has_one_winner_and_one_canon_write(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = str(Path(tmp.name) / "ledger-race.db")
        first = Adapter(path, REGISTRY)
        first.ensure_branch("main", "story", "chat")
        first.ingest_events("main", [{
            "seq": 1, "when": "Day 1, 10:00", "actors": "a",
            "action": "arrived", "outcome": "met", "consequence": "new lead",
            "priority": "P2"
        }], "seed-message")
        second = Adapter(path, REGISTRY)
        self.addCleanup(first.close)
        self.addCleanup(second.close)

        expected = first.get_state_version("main")
        self.assertEqual(second.get_state_version("main"), expected)
        records = [{
            "type": "item", "id": "sw", "field": "owner", "scope": "mutable",
            "ref": "E0001", "was": "a", "now": "b", "cause": "concurrent test",
            "when": "Day 1, 10:00", "certainty": "confirmed", "status": "active",
        }]
        barrier = threading.Barrier(2)
        outcomes = []
        errors = []
        lock = threading.Lock()

        def writer(adapter, message_uid, swipe_uid):
            try:
                barrier.wait(timeout=5)
                result = adapter.commit(
                    "main", records, message_uid, swipe_uid, expected_version=expected)
                outcome = result
            except VersionConflict:
                outcome = "conflict"
            except Exception as exc:
                with lock:
                    errors.append(repr(exc))
                return
            with lock:
                outcomes.append(outcome)

        threads = [
            threading.Thread(target=writer, args=(first, "message-a", "swipe-a")),
            threading.Thread(target=writer, args=(second, "message-b", "swipe-b")),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=15)
            self.assertFalse(thread.is_alive(), "Ledger writer thread did not finish")

        self.assertEqual(errors, [])
        self.assertCountEqual(outcomes, ["committed", "conflict"])
        self.assertEqual(first.get_state_version("main"), expected + 1)
        rows = first.db.query("SELECT * FROM ledger WHERE branch_uid='main'")
        self.assertEqual(len(rows), 1)
        self.assertIn(rows[0]["source_message_uid"], ("message-a", "message-b"))

    def test_two_connections_with_same_expected_version_have_one_winner(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = str(Path(tmp.name) / "concurrent.db")
        first = Adapter(path, REGISTRY)
        first.ensure_branch("main", "story", "chat")
        second = Adapter(path, REGISTRY)
        self.addCleanup(first.close)
        self.addCleanup(second.close)

        expected = first.get_state_version("main")
        self.assertEqual(second.get_state_version("main"), expected)
        barrier = threading.Barrier(2)
        outcomes = []
        outcomes_lock = threading.Lock()

        def writer(adapter):
            barrier.wait(timeout=5)
            adapter.db.begin()
            try:
                cur = adapter.db.exec(
                    "UPDATE branches SET state_version=state_version+1 "
                    "WHERE branch_uid=? AND state_version=?",
                    ("main", expected))
                if cur.rowcount == 1:
                    adapter.db.commit()
                    result = "committed"
                else:
                    adapter.db.rollback()
                    result = "conflict"
            except Exception:
                try:
                    adapter.db.rollback()
                except Exception:
                    pass
                raise
            with outcomes_lock:
                outcomes.append(result)

        threads = [
            threading.Thread(target=writer, args=(first,)),
            threading.Thread(target=writer, args=(second,)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
            self.assertFalse(thread.is_alive(), "writer thread did not finish")

        self.assertCountEqual(outcomes, ["committed", "conflict"])
        self.assertEqual(first.get_state_version("main"), expected + 1)


    def _recovery_fixture_path(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = str(Path(tmp.name) / "recovery.db")
        seed = Adapter(path, REGISTRY)
        try:
            seed.ensure_branch("main", "story", "chat")
        finally:
            seed.close()
        return path

    def test_orphan_branch_and_invalid_version_are_quarantined_idempotently(self):
        db_path = self._recovery_fixture_path()
        cases = [("orphan", "missing", '{"pre_image":{},"staged":{},"expected_version":0}'),
                 ("bool-version", "main", '{"pre_image":{},"staged":{},"expected_version":true}'),
                 ("text-version", "main", '{"pre_image":{},"staged":{},"expected_version":"0"}')]
        seed = Adapter(db_path, REGISTRY)
        try:
            for txid, branch, payload in cases:
                seed.db.exec("INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
                             (txid, 1, "prepared", branch, payload, 100))
        finally:
            seed.close()
        for _ in range(2):
            recovered = Adapter(db_path, REGISTRY)
            try:
                for txid, _, _ in cases:
                    rows = recovered.db.query("SELECT state FROM wal WHERE txid=? ORDER BY seq", (txid,))
                    self.assertEqual([r["state"] for r in rows], ["prepared", "needs_manual"])
                self.assertEqual(recovered.get_state_version("main"), 0)
                self.assertEqual(recovered.db.query("PRAGMA integrity_check")[0][0], "ok")
                self.assertEqual(recovered.db.query("PRAGMA foreign_key_check"), [])
            finally:
                recovered.close()

    def test_nonempty_staged_replay_and_hash_mismatch(self):
        import json
        for state in ("applied", "verified"):
            for mismatch in (False, True):
                with self.subTest(state=state, mismatch=mismatch):
                    tmp = tempfile.TemporaryDirectory()
                    self.addCleanup(tmp.cleanup)
                    path = str(Path(tmp.name) / "replay.db")
                    seed = Adapter(path, REGISTRY)
                    seed.ensure_branch("main", "story", "chat")
                    seed.ingest_events("main", [{
                        "seq": 1, "when": "Day 1, 10:00", "actors": "a",
                        "action": "arrived", "outcome": "met",
                        "consequence": "lead", "priority": "P2"
                    }], "seed")
                    records = [{
                        "type": "item", "id": "crash-key", "field": "owner",
                        "scope": "mutable", "ref": "E0001", "was": "none",
                        "now": "a", "cause": "recovery", "when": "Day 1, 10:00",
                        "certainty": "confirmed", "status": "active"
                    }]
                    staged = seed._stage("main", records, "seed", "swipe",
                                         source_revision=1, source_state_version=0)
                    key = next(iter(staged))
                    seed._apply_staged("main", staged)
                    if mismatch:
                        staged[key]["content_hash"] = "mismatch"
                    seed.db.exec(
                        "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
                        ("replay", 1, state, "main", json.dumps({
                            "pre_image": {key: None}, "staged": staged,
                            "expected_version": 0
                        }), 100))
                    seed.close()
                    for _ in range(2):
                        recovered = Adapter(path, REGISTRY)
                        try:
                            states = recovered.db.query(
                                "SELECT state FROM wal WHERE txid='replay' ORDER BY seq")
                            self.assertEqual([r["state"] for r in states],
                                             [state, "rolled_back" if mismatch else "committed"])
                            self.assertEqual(recovered.get_state_version("main"),
                                             0 if mismatch else 1)
                            self.assertEqual(len(recovered.db.query("SELECT * FROM ledger")),
                                             0 if mismatch else 1)
                            self.assertEqual(recovered.db.query("PRAGMA foreign_key_check"), [])
                        finally:
                            recovered.close()

    def test_process_exit_after_durable_multi_record_apply_replays_once(self):
        path = self._recovery_fixture_path()
        seed = Adapter(path, REGISTRY)
        try:
            seed.ensure_branch("main", "story", "chat")
            seed.ingest_events("main", [{
                "seq": 1, "when": "Day 1, 10:00", "actors": "a",
                "action": "arrived", "outcome": "met",
                "consequence": "lead", "priority": "P2"
            }], "seed")
        finally:
            seed.close()
        script = r"""
import json, os, sys
from novelforge_adapter import Adapter
registry = {"default_scope_policy":"quarantine","dynamic_path_rules":[],
            "fields":{"item.owner":"mutable"}}
a = Adapter(sys.argv[1], registry)
records = [{"type":"item","id":name,"field":"owner","scope":"mutable",
            "ref":"E0001","was":"none","now":"a","cause":"recovery",
            "when":"Day 1, 10:00","certainty":"confirmed","status":"active"}
           for name in ("first", "second")]
staged = a._stage("main", records, "seed", "swipe", source_revision=1,
                  source_state_version=0)
assert len(staged) == 2
a._apply_staged("main", staged)
a.db.exec("INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
          ("multi-crash", 1, "applied", "main",
           json.dumps({"pre_image":{key:None for key in staged},"staged":staged,
                       "expected_version":0}), 100))
os._exit(23)
"""
        result = subprocess.run([sys.executable, "-c", script, path],
                                cwd=str(ROOT), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 23, result.stdout + result.stderr)
        for _ in range(2):
            recovered = Adapter(path, REGISTRY)
            try:
                states = recovered.db.query(
                    "SELECT state FROM wal WHERE txid=? ORDER BY seq", ("multi-crash",))
                self.assertEqual([r["state"] for r in states], ["applied", "committed"])
                self.assertEqual(len(recovered.db.query("SELECT * FROM ledger")), 2)
                self.assertEqual(recovered.get_state_version("main"), 1)
                self.assertEqual(recovered.db.query("PRAGMA integrity_check")[0][0], "ok")
                self.assertEqual(recovered.db.query("PRAGMA foreign_key_check"), [])
            finally:
                recovered.close()

    def test_applied_version_mismatch_preserves_newer_nonempty_ledger(self):
        import json
        for state in ("applied", "verified"):
            with self.subTest(state=state):
                path = self._recovery_fixture_path()
                seed = Adapter(path, REGISTRY)
                seed.ingest_events("main", [{
                    "seq": 1, "when": "Day 1, 10:00", "actors": "a",
                    "action": "arrived", "outcome": "met",
                    "consequence": "lead", "priority": "P2"
                }], "seed")
                record = {"type": "item", "id": "crash-key", "field": "owner",
                          "scope": "mutable", "ref": "E0001", "was": "none",
                          "now": "newer", "cause": "test", "when": "Day 1, 10:00",
                          "certainty": "confirmed", "status": "active"}
                staged = seed._stage("main", [record], "seed", "swipe",
                                     source_revision=1, source_state_version=0)
                key = next(iter(staged))
                seed._apply_staged("main", staged)
                before = [dict(r) for r in seed.db.query("SELECT * FROM ledger")]
                seed.db.exec("UPDATE branches SET state_version=1 WHERE branch_uid='main'")
                seed.db.exec("INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
                             ("stale", 1, state, "main", json.dumps({
                                 "pre_image": {key: None}, "staged": staged,
                                 "expected_version": 0}), 100))
                seed.close()
                for _ in range(2):
                    recovered = Adapter(path, REGISTRY)
                    try:
                        self.assertEqual([dict(r) for r in recovered.db.query("SELECT * FROM ledger")], before)
                        self.assertEqual(recovered.get_state_version("main"), 1)
                        rows = recovered.db.query("SELECT state FROM wal WHERE txid='stale' ORDER BY seq")
                        self.assertEqual([r["state"] for r in rows], [state, "needs_manual"])
                        self.assertEqual(recovered.db.query("PRAGMA integrity_check")[0][0], "ok")
                    finally:
                        recovered.close()

    def test_two_recovery_processes_serialize_terminal_transition(self):
        path = self._recovery_fixture_path()
        seed = Adapter(path, REGISTRY)
        try:
            seed.db.exec(
                "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
                ("race-recovery", 1, "prepared", "main",
                 '{"pre_image":{},"staged":{},"expected_version":0}', 100))
        finally:
            seed.close()
        gate = str(Path(path).parent / "gate")
        script = """
import os, sys, time
from novelforge_adapter import Adapter
while not os.path.exists(sys.argv[2]):
    time.sleep(.01)
a = Adapter(sys.argv[1], {'default_scope_policy':'quarantine','dynamic_path_rules':[],'fields':{}})
assert a.get_recovery_status()['ok']
a.close()
"""
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        children = [subprocess.Popen([sys.executable, "-c", script, path, gate],
                    cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True) for _ in range(2)]
        try:
            Path(gate).touch()
            for child in children:
                out, err = child.communicate(timeout=20)
                self.assertEqual(child.returncode, 0, out + err)
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                    child.wait()
        recovered = Adapter(path, REGISTRY)
        try:
            rows = recovered.db.query("SELECT state FROM wal WHERE txid=? ORDER BY seq", ("race-recovery",))
            self.assertEqual([r["state"] for r in rows], ["prepared", "rolled_back"])
            self.assertEqual(recovered.get_state_version("main"), 0)
            self.assertEqual(recovered.db.query("PRAGMA integrity_check")[0][0], "ok")
        finally:
            recovered.close()

    def test_prepared_version_mismatch_does_not_rollback_newer_state(self):
        path = self._recovery_fixture_path()
        seed = Adapter(path, REGISTRY)
        try:
            seed.db.exec("UPDATE branches SET state_version=1 WHERE branch_uid='main'")
            seed.db.exec(
                "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
                ("stale", 1, "prepared", "main",
                 '{"pre_image":{},"staged":{},"expected_version":0}', 100))
        finally:
            seed.close()
        for _ in range(2):
            recovered = Adapter(path, REGISTRY)
            try:
                rows = recovered.db.query("SELECT state,payload FROM wal WHERE txid=? ORDER BY seq", ("stale",))
                self.assertEqual([r["state"] for r in rows], ["prepared", "needs_manual"])
                self.assertIn("version mismatch", rows[-1]["payload"])
                self.assertEqual(recovered.get_state_version("main"), 1)
            finally:
                recovered.close()

    def test_malformed_nested_recovery_records_are_quarantined(self):
        import json
        path = self._recovery_fixture_path()
        seed = Adapter(path, REGISTRY)
        cases = {
            "staged-null": {"staged": {"main|key": None}},
            "staged-missing-fields": {"staged": {"main|key": {}}},
            "incomplete-coverage": {"staged": {"main|key": {
                "record_uid": "r", "content_hash": "h", "source_message_uid": "m",
                "source_swipe_uid": "s", "source_revision": 1, "source_state_version": 0
            }}},
            "wrong-preimage-branch": {"pre_image": {"main|key": {
                "branch_uid": "other", "idempotency_key": "main|key"
            }}},
            "preimage-array": {"pre_image": {"main|key": []}},
        }
        try:
            for txid, payload in cases.items():
                payload.setdefault("expected_version", 0)
                seed.db.exec(
                    "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
                    (txid, 1, "applied", "main", json.dumps(payload), 100))
        finally:
            seed.close()
        for _ in range(2):
            recovered = Adapter(path, REGISTRY)
            try:
                for txid in cases:
                    rows = recovered.db.query("SELECT state FROM wal WHERE txid=? ORDER BY seq", (txid,))
                    self.assertEqual([row["state"] for row in rows], ["applied", "needs_manual"])
                self.assertEqual(recovered.get_state_version("main"), 0)
                self.assertEqual(recovered.db.query("SELECT * FROM ledger"), [])
                self.assertEqual(recovered.db.query("PRAGMA foreign_key_check"), [])
            finally:
                recovered.close()

    def test_durable_applied_and_verified_empty_stage_recover_idempotently(self):
        db_path = self._recovery_fixture_path()
        seed = Adapter(db_path, REGISTRY)
        try:
            for state in ("applied", "verified"):
                txid = "durable-" + state
                seed.db.exec("INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
                             (txid, 1, state, "main",
                              '{"pre_image":{},"staged":{},"expected_version":0}', 100))
        finally:
            seed.close()
        for _ in range(2):
            recovered = Adapter(db_path, REGISTRY)
            try:
                for state in ("applied", "verified"):
                    rows = recovered.db.query("SELECT state FROM wal WHERE txid=? ORDER BY seq",
                                              ("durable-" + state,))
                    self.assertEqual([r["state"] for r in rows], [state, "rolled_back"])
                self.assertEqual(recovered.get_state_version("main"), 0)
                self.assertEqual(recovered.db.query("PRAGMA integrity_check")[0][0], "ok")
            finally:
                recovered.close()

    def test_prepared_missing_version_with_nonempty_preimage_never_restores(self):
        import json
        path = self._recovery_fixture_path()
        seed = Adapter(path, REGISTRY)
        try:
            seed.db.exec("UPDATE branches SET state_version=1 WHERE branch_uid='main'")
            seed.db.exec(
                "INSERT INTO wal (txid,seq,state,branch_uid,payload,created_at) VALUES (?,?,?,?,?,?)",
                ("missing-fence", 1, "prepared", "main",
                 json.dumps({"pre_image": {"main|old": None}, "staged": {}}), 100))
        finally:
            seed.close()
        for _ in range(2):
            recovered = Adapter(path, REGISTRY)
            try:
                rows = recovered.db.query(
                    "SELECT state,payload FROM wal WHERE txid=? ORDER BY seq", ("missing-fence",))
                self.assertEqual([r["state"] for r in rows], ["prepared", "needs_manual"])
                self.assertIn("version mismatch", rows[-1]["payload"])
                self.assertEqual(recovered.get_state_version("main"), 1)
                self.assertEqual(recovered.db.query("PRAGMA integrity_check")[0][0], "ok")
            finally:
                recovered.close()

if __name__ == "__main__":
    unittest.main()
