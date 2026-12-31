"""Chapter rollup/manifest build and validation (extracted from memory_queue.py)."""
from .common import *


class ChapterRollupSourcesPending(VersionConflict):
    """Expected readiness barrier; invalid targets and integrity errors stay distinct."""
    def __init__(self, reason, scene_uid=None):
        self.reason = reason
        self.scene_uid = scene_uid
        super().__init__(reason)


class MemoryQueueRollupMixin:
    def inspect_chapter_scene_summary_rollup(self, branch_uid, chapter_uid, expected_version,
                                             summary_kind="detailed"):
        """Read-only readiness result; never returns partial source text or enqueues work.

        Version conflicts unrelated to missing source material, invalid targets and
        integrity errors propagate rather than being mislabeled as waiting.
        """
        try:
            snapshot = self.build_chapter_scene_summary_rollup_manifest(
                branch_uid, chapter_uid, expected_version, summary_kind)
        except ChapterRollupSourcesPending as exc:
            return {"status": "waiting_for_sources", "reason": exc.reason,
                    "scene_uid": exc.scene_uid, "snapshot": None}
        return {"status": "ready", "reason": None, "scene_uid": None,
                "snapshot": snapshot}

    def build_chapter_scene_summary_rollup_manifest(self, branch_uid, chapter_uid, expected_version,
                                                    summary_kind="detailed"):
        """Build a rollup from one SQLite read snapshot.

        The source manifest spans hierarchy, accepted-Draft and Projection
        records. Read them under one transaction so a concurrent writer cannot
        produce a mixed-time manifest assembled from different lifecycle states.
        This remains a read-only snapshot builder, not a durable queue task.
        Multi-scene output is deterministic source assembly, not model inference.
        One-scene output reuses the existing projection without chapter writes.
        """
        self.db.begin_read_only()
        try:
            snapshot = self._build_chapter_scene_summary_rollup_manifest_snapshot(
                branch_uid, chapter_uid, expected_version, summary_kind)
            self.db.commit()
            return snapshot
        except Exception:
            self.db.rollback()
            raise

    def _build_chapter_scene_summary_rollup_manifest_snapshot(self, branch_uid, chapter_uid, expected_version,
                                                              summary_kind="detailed"):
        """Build a scene-summary rollup without inventing a chapter Draft/projection.

        Every visible scene must have a current accepted Draft and a ready
        Summary Projection sourced from that exact Draft. A one-scene chapter
        returns a reuse instruction and its existing projection; multi-scene
        chapters return deterministic, bounded context text. This helper does
        not enqueue inference, persist a chapter summary, or accept Canon.
        """
        if expected_version is None or self.get_state_version(branch_uid) != int(expected_version):
            raise VersionConflict("branch state changed before Chapter Summary rollup")
        if self._summary_taint_blocks(branch_uid, int(expected_version)):
            raise StorageError("Chapter Summary rollup is blocked by branch Summary taint")
        if summary_kind not in ("one_line", "detailed"):
            raise StorageError("summary_kind must be one_line or detailed")
        if not self._writing_object_belongs(branch_uid, "chapter", chapter_uid):
            raise StorageError("chapter does not belong to branch story")
        chapter_state = self.db.query(
            "SELECT lifecycle_state FROM writing_object_state "
            "WHERE branch_uid=? AND object_type='chapter' AND object_uid=?",
            (branch_uid, chapter_uid))
        if chapter_state and chapter_state[0]["lifecycle_state"] != "active":
            raise VersionConflict("Chapter Summary target is not active")
        scenes = self._chapter_summary_scene_rows(branch_uid,chapter_uid)
        entries = []
        sections = []
        for scene in scenes:
            if scene["lifecycle_state"] == "tombstoned":
                continue
            if scene["lifecycle_state"] != "active" or not scene["accepted_draft_uid"]:
                raise ChapterRollupSourcesPending("scene_not_accepted", scene["scene_uid"])
            draft_rows = self.db.query(
                "SELECT content,content_hash,status FROM writing_scene_drafts "
                "WHERE branch_uid=? AND scene_uid=? AND draft_uid=?",
                (branch_uid, scene["scene_uid"], scene["accepted_draft_uid"]))
            if not draft_rows or draft_rows[0]["status"] != "accepted":
                raise ChapterRollupSourcesPending("accepted_draft_not_ready", scene["scene_uid"])
            draft = draft_rows[0]
            draft_hash = hashlib.sha256(draft["content"].encode("utf-8")).hexdigest()
            if draft_hash != draft["content_hash"]:
                raise StorageError("Chapter Summary scene Draft content hash mismatch")
            if not self.summary_source_policy_allows_egress(
                    branch_uid, "scene", scene["accepted_draft_uid"]):
                raise StorageError("Chapter Summary rollup source is blocked by Source Policy")
            projections = self.db.query(
                "SELECT * FROM memory_summaries WHERE branch_uid=? AND target_type='scene' "
                "AND target_uid=? AND summary_kind=? AND status='ready' "
                "ORDER BY updated_at DESC,summary_uid DESC",
                (branch_uid, scene["scene_uid"], summary_kind))
            projection = next((dict(row) for row in projections
                if row["source_draft_uid"] == scene["accepted_draft_uid"]
                and row["source_content_hash"] == draft_hash), None)
            if projection is None:
                raise ChapterRollupSourcesPending("scene_summary_not_ready", scene["scene_uid"])
            summary_text = projection["summary_text"]
            if not isinstance(summary_text, str) or not summary_text.strip():
                raise StorageError("scene Summary Projection contains empty text")
            entries.append({
                "scene_uid": scene["scene_uid"],
                "order_index": int(scene["order_index"]),
                "draft_uid": scene["accepted_draft_uid"],
                "draft_hash": draft_hash,
                "summary_uid": projection["summary_uid"],
                "summary_hash": hashlib.sha256(summary_text.encode("utf-8")).hexdigest(),
                "summary_kind": summary_kind,
                "summary_source_draft_uid": projection["source_draft_uid"],
                "summary_source_content_hash": projection["source_content_hash"],
            })
            sections.append("## Scene %s\n%s" % (scene["scene_uid"], summary_text.strip()))
        if not entries:
            raise ChapterRollupSourcesPending("no_visible_scenes")
        manifest = {
            "manifest_version": 2,
            "policy": "scene_summary_rollup",
            "branch_uid": branch_uid,
            "chapter_uid": chapter_uid,
            "source_state_version": int(expected_version),
            "summary_kind": summary_kind,
            "scenes": entries,
        }
        manifest_hash = hashlib.sha256(self._memory_json_bytes(manifest)).hexdigest()
        source_content = sections[0].split("\n", 1)[1] if len(entries) == 1 else "\n\n".join(sections)
        snapshot = {
            "manifest": manifest,
            "manifest_hash": manifest_hash,
            "source_content": source_content,
            "mode": "reuse_scene_projection" if len(entries) == 1 else "scene_summary_rollup",
            "model_call_required": False,
            "chapter_projection_created": False,
        }
        encoded = self._memory_json_bytes(snapshot)
        if self._memory_json_depth(snapshot) > self.MEMORY_JSON_MAX_DEPTH or len(encoded) > self.MEMORY_INPUT_MAX_BYTES:
            raise StorageError("Chapter Summary rollup exceeds durable queue limits")
        return snapshot

    def validate_chapter_scene_summary_rollup_manifest(self, snapshot):
        """Rebuild and verify an ephemeral rollup snapshot against every live source.

        This is a completion-time validation primitive, not durable queue support:
        callers must still persist the manifest atomically with any future task.
        """
        required = {"manifest", "manifest_hash", "source_content", "mode",
                    "model_call_required", "chapter_projection_created"}
        if not isinstance(snapshot, dict) or set(snapshot) != required:
            raise StorageError("invalid Chapter Summary rollup snapshot envelope")
        manifest = snapshot.get("manifest")
        if not isinstance(manifest, dict) or manifest.get("manifest_version") != 2:
            raise StorageError("unsupported Chapter Summary rollup manifest version")
        if manifest.get("policy") != "scene_summary_rollup":
            raise StorageError("invalid Chapter Summary rollup policy")
        supplied_hash = snapshot.get("manifest_hash")
        actual_hash = hashlib.sha256(self._memory_json_bytes(manifest)).hexdigest()
        if not isinstance(supplied_hash, str) or supplied_hash != actual_hash:
            raise StorageError("Chapter Summary rollup manifest hash mismatch")
        if snapshot.get("model_call_required") is not False or snapshot.get("chapter_projection_created") is not False:
            raise StorageError("Chapter Summary rollup snapshot has unsupported side-effect flags")
        rebuilt = self.build_chapter_scene_summary_rollup_manifest(
            manifest.get("branch_uid"), manifest.get("chapter_uid"),
            manifest.get("source_state_version"), manifest.get("summary_kind"))
        if (rebuilt["manifest_hash"] != supplied_hash
                or rebuilt["manifest"] != manifest
                or rebuilt["source_content"] != snapshot.get("source_content")
                or rebuilt["mode"] != snapshot.get("mode")):
            raise VersionConflict("Chapter Summary rollup sources changed after manifest creation")
        return True

    def build_chapter_summary_manifest(self, branch_uid, chapter_uid, expected_version):
        """Build a deterministic snapshot of every currently visible accepted scene.

        This is the source contract for a future Chapter Summary aggregate task.
        It deliberately does not enqueue work or manufacture a chapter Draft.
        Callers must persist the returned manifest in the same transaction as
        any future queue insert, then revalidate it before projection writes.
        """
        if expected_version is None:
            raise VersionConflict("expected_version is mandatory")
        if self.get_state_version(branch_uid) != int(expected_version):
            raise VersionConflict("branch state changed before Chapter Summary manifest")
        if not self._writing_object_belongs(branch_uid, "chapter", chapter_uid):
            raise StorageError("chapter does not belong to branch story")
        chapter_state = self.db.query(
            "SELECT lifecycle_state FROM writing_object_state "
            "WHERE branch_uid=? AND object_type='chapter' AND object_uid=?",
            (branch_uid, chapter_uid))
        if chapter_state and chapter_state[0]["lifecycle_state"] != "active":
            raise VersionConflict("Chapter Summary target is not active")
        scenes = self._chapter_summary_scene_rows(branch_uid,chapter_uid)
        entries = []
        sections = []
        for scene in scenes:
            # A branch-tombstoned scene was merged away and is not part of the
            # visible manuscript aggregate. Missing state is not silently skipped.
            if scene["lifecycle_state"] == "tombstoned":
                continue
            if scene["lifecycle_state"] != "active" or not scene["accepted_draft_uid"]:
                raise VersionConflict(
                    "Chapter Summary requires an active accepted Draft for every visible scene")
            drafts = self.db.query(
                "SELECT content,content_hash,status FROM writing_scene_drafts "
                "WHERE branch_uid=? AND scene_uid=? AND draft_uid=?",
                (branch_uid, scene["scene_uid"], scene["accepted_draft_uid"]))
            if not drafts or drafts[0]["status"] != "accepted":
                raise VersionConflict("Chapter Summary scene pointer is not an accepted Draft")
            draft = drafts[0]
            actual_hash = hashlib.sha256(draft["content"].encode("utf-8")).hexdigest()
            if actual_hash != draft["content_hash"]:
                raise StorageError("Chapter Summary scene Draft content hash mismatch")
            entries.append({
                "scene_uid": scene["scene_uid"],
                "order_index": int(scene["order_index"]),
                "draft_uid": scene["accepted_draft_uid"],
                "content_hash": actual_hash,
            })
            sections.append("## Scene %s\n%s" % (scene["scene_uid"], draft["content"]))
        if not entries:
            raise VersionConflict("Chapter Summary requires at least one visible accepted scene")
        manifest = {
            "manifest_version": 1,
            "branch_uid": branch_uid,
            "chapter_uid": chapter_uid,
            "source_state_version": int(expected_version),
            "scenes": entries,
        }
        manifest_hash = hashlib.sha256(
            self._memory_json_bytes(manifest)).hexdigest()
        source_content = "\n\n".join(sections)
        snapshot = {
            "manifest": manifest,
            "manifest_hash": manifest_hash,
            "source_content": source_content,
        }
        encoded = self._memory_json_bytes(snapshot)
        if self._memory_json_depth(snapshot) > self.MEMORY_JSON_MAX_DEPTH or len(encoded) > self.MEMORY_INPUT_MAX_BYTES:
            raise StorageError("Chapter Summary aggregate exceeds durable queue limits")
        return snapshot

