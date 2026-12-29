"""Additive immutable Chapter Rollup archive. No worker dispatch."""
from .common import StorageError, VersionConflict, now_ts
import hashlib
import json
import uuid

class ChapterRollupArchiveMixin:
    def _mig_0128(self):
        statements = [
            """CREATE TABLE chapter_rollup_projections (
                projection_uid TEXT PRIMARY KEY,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                chapter_uid TEXT NOT NULL REFERENCES writing_chapters(chapter_uid) ON DELETE RESTRICT,
                summary_kind TEXT NOT NULL CHECK(summary_kind IN ('one_line','detailed')),
                source_state_version INTEGER NOT NULL CHECK(source_state_version>=0),
                manifest_hash TEXT NOT NULL CHECK(length(manifest_hash)=64),
                manifest_json TEXT NOT NULL CHECK(json_valid(manifest_json)),
                source_content TEXT NOT NULL CHECK(length(trim(source_content))>0),
                created_at INTEGER NOT NULL,
                UNIQUE(branch_uid,chapter_uid,summary_kind,manifest_hash))""",
            """CREATE TABLE chapter_rollup_sources (
                projection_uid TEXT NOT NULL REFERENCES chapter_rollup_projections(projection_uid) ON DELETE RESTRICT,
                position INTEGER NOT NULL CHECK(position>=0),
                scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
                order_index INTEGER NOT NULL,
                draft_uid TEXT NOT NULL REFERENCES writing_scene_drafts(draft_uid) ON DELETE RESTRICT,
                draft_hash TEXT NOT NULL CHECK(length(draft_hash)=64),
                summary_uid TEXT NOT NULL REFERENCES memory_summaries(summary_uid) ON DELETE RESTRICT,
                summary_hash TEXT NOT NULL CHECK(length(summary_hash)=64),
                PRIMARY KEY(projection_uid,position), UNIQUE(projection_uid,scene_uid))""",
            "CREATE INDEX idx_rollup_lookup ON chapter_rollup_projections(branch_uid,chapter_uid,summary_kind,manifest_hash)",
        ]
        for sql in statements:
            self.db.exec(sql)
        for table in ("chapter_rollup_projections","chapter_rollup_sources"):
            for action in ("UPDATE","DELETE"):
                self.db.exec("CREATE TRIGGER "+table+"_no_"+action.lower()+" BEFORE "+action+
                    " ON "+table+" BEGIN SELECT RAISE(ABORT,'Chapter rollup archive is immutable'); END")

    def _verify_rollup_archive(self):
        expected = {
            "chapter_rollup_projections": {"projection_uid","branch_uid","chapter_uid","summary_kind","source_state_version","manifest_hash","manifest_json","source_content","created_at"},
            "chapter_rollup_sources": {"projection_uid","position","scene_uid","order_index","draft_uid","draft_hash","summary_uid","summary_hash"},
        }
        for table, columns in expected.items():
            actual = {r["name"] for r in self.db.query("PRAGMA table_info("+table+")")}
            if actual != columns:
                raise StorageError("invalid rollup archive columns: "+table)
        # Pin SQLite affinity, declared nullability and primary-key order.
        layouts = {
            "chapter_rollup_projections": [
                ("projection_uid","TEXT",0,1),("branch_uid","TEXT",1,0),
                ("chapter_uid","TEXT",1,0),("summary_kind","TEXT",1,0),
                ("source_state_version","INTEGER",1,0),("manifest_hash","TEXT",1,0),
                ("manifest_json","TEXT",1,0),("source_content","TEXT",1,0),
                ("created_at","INTEGER",1,0)],
            "chapter_rollup_sources": [
                ("projection_uid","TEXT",1,1),("position","INTEGER",1,2),
                ("scene_uid","TEXT",1,0),("order_index","INTEGER",1,0),
                ("draft_uid","TEXT",1,0),("draft_hash","TEXT",1,0),
                ("summary_uid","TEXT",1,0),("summary_hash","TEXT",1,0)],
        }
        for table, layout in layouts.items():
            rows = self.db.query("PRAGMA table_info("+table+")")
            actual = [(r["name"],r["type"],r["notnull"],r["pk"]) for r in rows]
            if actual != layout:
                raise StorageError("invalid rollup archive column layout: "+table)
        for name in ("idx_rollup_lookup","chapter_rollup_projections_no_update","chapter_rollup_projections_no_delete","chapter_rollup_sources_no_update","chapter_rollup_sources_no_delete"):
            if not self.db.query("SELECT name FROM sqlite_master WHERE name=?", (name,)):
                raise StorageError("missing rollup archive object: "+name)

        foreign_keys = {
            "chapter_rollup_projections": {
                ("branch_uid","branches","branch_uid"),
                ("chapter_uid","writing_chapters","chapter_uid")},
            "chapter_rollup_sources": {
                ("projection_uid","chapter_rollup_projections","projection_uid"),
                ("scene_uid","writing_scenes","scene_uid"),
                ("draft_uid","writing_scene_drafts","draft_uid"),
                ("summary_uid","memory_summaries","summary_uid")},
        }
        for table, required in foreign_keys.items():
            rows = self.db.query("PRAGMA foreign_key_list("+table+")")
            actual = {(r["from"],r["table"],r["to"]) for r in rows
                      if r["on_delete"] == "RESTRICT" and r["on_update"] == "NO ACTION"}
            if actual != required or len(rows) != len(required):
                raise StorageError("invalid rollup archive foreign keys: "+table)

        def index_columns(name):
            return tuple(r["name"] for r in self.db.query("PRAGMA index_info("+name+")"))

        unique = {
            "chapter_rollup_projections": {("projection_uid",),
                ("branch_uid","chapter_uid","summary_kind","manifest_hash")},
            "chapter_rollup_sources": {("projection_uid","position"),
                ("projection_uid","scene_uid")},
        }
        for table, required in unique.items():
            rows = self.db.query("PRAGMA index_list("+table+")")
            actual = {index_columns(r["name"]) for r in rows if r["unique"] and not r["partial"]}
            if actual != required:
                raise StorageError("invalid rollup archive uniqueness: "+table)
        lookup = self.db.query("PRAGMA index_list(chapter_rollup_projections)")
        if not any(r["name"] == "idx_rollup_lookup" and not r["unique"] and not r["partial"]
                   for r in lookup) or index_columns("idx_rollup_lookup") != (
                       "branch_uid","chapter_uid","summary_kind","manifest_hash"):
            raise StorageError("invalid rollup lookup index")

        # Object names alone do not prove append-only semantics. Compare the
        # complete trigger body and event against the migration's canonical DDL.
        for table in expected:
            for action in ("UPDATE","DELETE"):
                name = table+"_no_"+action.lower()
                rows = self.db.query("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=? AND tbl_name=?",
                                     (name,table))
                canonical = ("CREATE TRIGGER "+name+" BEFORE "+action+" ON "+table+
                    " BEGIN SELECT RAISE(ABORT,'Chapter rollup archive is immutable'); END")
                if len(rows) != 1 or " ".join(rows[0]["sql"].split()) != " ".join(canonical.split()):
                    raise StorageError("invalid rollup archive trigger: "+name)

    def _rollup_live(self, branch_uid, chapter_uid, expected_version, summary_kind):
        return self._build_chapter_scene_summary_rollup_manifest_snapshot(
            branch_uid,chapter_uid,expected_version,summary_kind)

    def _rollup_archive_row(self, snapshot):
        m = snapshot["manifest"]
        rows = self.db.query("SELECT * FROM chapter_rollup_projections WHERE branch_uid=? AND chapter_uid=? AND summary_kind=? AND manifest_hash=?",
            (m["branch_uid"],m["chapter_uid"],m["summary_kind"],snapshot["manifest_hash"]))
        if not rows:
            return None
        row = dict(rows[0])
        sources = [dict(r) for r in self.db.query("SELECT * FROM chapter_rollup_sources WHERE projection_uid=? ORDER BY position",(row["projection_uid"],))]
        expected = [(i,s["scene_uid"],s["order_index"],s["draft_uid"],s["draft_hash"],s["summary_uid"],s["summary_hash"]) for i,s in enumerate(m["scenes"])]
        actual = [(s["position"],s["scene_uid"],s["order_index"],s["draft_uid"],s["draft_hash"],s["summary_uid"],s["summary_hash"]) for s in sources]
        if (row["branch_uid"] != m["branch_uid"] or row["chapter_uid"] != m["chapter_uid"]
            or row["summary_kind"] != m["summary_kind"] or row["source_state_version"] != m["source_state_version"]
            or row["manifest_hash"] != snapshot["manifest_hash"]
            or hashlib.sha256(self._memory_json_bytes(m)).hexdigest() != snapshot["manifest_hash"]
            or row["manifest_json"] != self._memory_json_bytes(m).decode("utf-8")
            or row["source_content"] != snapshot["source_content"] or actual != expected):
            raise StorageError("rollup archive integrity mismatch")
        return row

    def _rollup_archive_equivalent(self, snapshot):
        """Reuse verified immutable output when only the branch audit version changed.

        The live builder has already fenced expected_version. Historical provenance
        remains untouched; every scene identity, order and content hash must match.
        """
        exact = self._rollup_archive_row(snapshot)
        if exact:
            return exact
        live = snapshot["manifest"]
        live_identity = {k: v for k, v in live.items() if k != "source_state_version"}
        candidates = self.db.query(
            "SELECT p.manifest_json FROM chapter_rollup_projections p "
            "JOIN chapter_rollup_sources s ON s.projection_uid=p.projection_uid AND s.position=0 "
            "WHERE p.branch_uid=? AND p.chapter_uid=? AND p.summary_kind=? "
            "AND s.scene_uid=? AND s.order_index=? AND s.draft_uid=? AND s.draft_hash=? "
            "AND s.summary_uid=? AND s.summary_hash=? "
            "ORDER BY p.created_at,p.projection_uid",
            (live["branch_uid"], live["chapter_uid"], live["summary_kind"],
             live["scenes"][0]["scene_uid"], live["scenes"][0]["order_index"],
             live["scenes"][0]["draft_uid"], live["scenes"][0]["draft_hash"],
             live["scenes"][0]["summary_uid"], live["scenes"][0]["summary_hash"]))
        for candidate in candidates:
            try:
                archived = json.loads(candidate["manifest_json"])
                if not isinstance(archived, dict):
                    raise ValueError("manifest must be an object")
                archived_version = archived.get("source_state_version")
                if type(archived_version) is not int or archived_version < 0:
                    raise ValueError("invalid historical source state version")
                # Validate persisted bytes even when the candidate is from a future
                # branch version. Skipping first would hide archive corruption.
                if self._memory_json_bytes(archived).decode("utf-8") != candidate["manifest_json"]:
                    raise ValueError("noncanonical manifest")
                if archived_version > live["source_state_version"]:
                    continue
                taint_state = self._summary_taint_state(live["branch_uid"])
                if archived_version < int(taint_state["taint_state_version"]):
                    continue
                if {k: v for k, v in archived.items() if k != "source_state_version"} != live_identity:
                    continue
                historical = dict(snapshot)
                historical["manifest"] = archived
                historical["manifest_hash"] = hashlib.sha256(self._memory_json_bytes(archived)).hexdigest()
                row = self._rollup_archive_row(historical)
                if row is None:
                    raise StorageError("historical rollup disappeared during verification")
                return row
            except (TypeError, ValueError, KeyError) as exc:
                raise StorageError("invalid historical rollup manifest") from exc
        return None

    def _persist_chapter_scene_summary_rollup_in_transaction(self, branch_uid, chapter_uid, expected_version,
                                                               summary_kind="detailed", expected_manifest_hash=None):
        """Caller owns BEGIN IMMEDIATE; rebuild, verify and persist without committing.

        This boundary allows a future fenced task completion to share the exact
        transaction. Never call provider code or commit from this helper.
        """
        snapshot = self._rollup_live(branch_uid,chapter_uid,expected_version,summary_kind)
        if expected_manifest_hash is not None and snapshot["manifest_hash"] != expected_manifest_hash:
            raise VersionConflict("rollup manifest changed")
        if snapshot["mode"] == "reuse_scene_projection":
            return {"status":"reused_scene","snapshot":snapshot}
        row = self._rollup_archive_equivalent(snapshot)
        if row:
            return {"status":"reused","projection":row}
        m = snapshot["manifest"]
        uid = str(uuid.uuid4())
        self.db.exec("INSERT INTO chapter_rollup_projections VALUES(?,?,?,?,?,?,?,?,?)",
            (uid,branch_uid,chapter_uid,summary_kind,expected_version,snapshot["manifest_hash"],
             self._memory_json_bytes(m).decode("utf-8"),snapshot["source_content"],now_ts()))
        for i,s in enumerate(m["scenes"]):
            self.db.exec("INSERT INTO chapter_rollup_sources VALUES(?,?,?,?,?,?,?,?)",
                (uid,i,s["scene_uid"],s["order_index"],s["draft_uid"],s["draft_hash"],s["summary_uid"],s["summary_hash"]))
        row = self._rollup_archive_row(snapshot)
        return {"status":"created","projection":row}

    def _schedule_chapter_rollup_in_transaction(self, branch_uid, chapter_uid, expected_version, summary_kind="detailed"):
        """Publish deterministic work only when all current sources are ready.
        
        Caller owns the write transaction. Missing source material is a normal
        waiting state; version, integrity and storage errors must still abort it.
        """
        from .memory_queue import ChapterRollupSourcesPending
        try:
            result = self._persist_chapter_scene_summary_rollup_in_transaction(
                branch_uid, chapter_uid, expected_version, summary_kind)
        except ChapterRollupSourcesPending as exc:
            return {"status": "waiting_for_sources", "reason": exc.reason,
                    "scene_uid": exc.scene_uid}
        return result

    @staticmethod
    def _validate_rollup_expected_version(expected_version):
        """Reject coercible values and booleans before opening a transaction."""
        if type(expected_version) is not int or expected_version < 0:
            raise ValueError("expected_version must be a nonnegative integer")

    def reconcile_chapter_scene_summary_rollup(self, branch_uid, chapter_uid,
                                                expected_version, summary_kind="detailed"):
        """Explicitly reconcile current sources; no provider or background worker."""
        self._validate_rollup_expected_version(expected_version)
        self.db.begin()
        try:
            result = self._schedule_chapter_rollup_in_transaction(
                branch_uid, chapter_uid, expected_version, summary_kind)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def reconcile_chapter_scene_summary_rollups(self, branch_uid, chapter_uid, expected_version):
        """Atomically reconcile both deterministic projections under one version fence.

        Missing sources are returned per kind. Integrity/version failures roll back
        every archive insert; no provider, queue dispatch or version bump occurs.
        """
        self._validate_rollup_expected_version(expected_version)
        self.db.begin()
        try:
            results = {}
            for kind in ("one_line", "detailed"):
                results[kind] = self._schedule_chapter_rollup_in_transaction(
                    branch_uid, chapter_uid, expected_version, kind)
            self.db.commit()
            return results
        except Exception:
            self.db.rollback()
            raise

    def persist_chapter_scene_summary_rollup(self, branch_uid, chapter_uid, expected_version,
                                              summary_kind="detailed", expected_manifest_hash=None):
        self.db.begin()
        try:
            result = self._persist_chapter_scene_summary_rollup_in_transaction(
                branch_uid, chapter_uid, expected_version, summary_kind, expected_manifest_hash)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def get_current_chapter_scene_summary_rollup(self, branch_uid, chapter_uid, expected_version, summary_kind="detailed"):
        self.db.begin_read_only()
        try:
            snapshot = self._rollup_live(branch_uid,chapter_uid,expected_version,summary_kind)
            if snapshot["mode"] == "reuse_scene_projection":
                result = {"status":"reused_scene","snapshot":snapshot}
            else:
                row = self._rollup_archive_equivalent(snapshot)
                result = {"status":"current" if row else "missing","projection":row}
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise
