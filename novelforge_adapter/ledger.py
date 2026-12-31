"""LedgerMixin: extracted Adapter subsystem; behavior-preserving modularization."""
from .common import *
from .event_actor_resolutions import event_actor_source_digest

class LedgerMixin:
    def get_branch_snapshot(self, child_branch_uid):
        rows = self.db.query("SELECT * FROM branch_snapshots WHERE child_branch_uid=?",(child_branch_uid,))
        if not rows:
            return None
        row = dict(rows[0])
        if row["content_hash"] != sha256(json.loads(row["payload"])):
            raise StorageError("branch snapshot content hash mismatch")
        return row

    def get_state_version(self, branch_uid):
        rows = self.db.query("SELECT state_version FROM branches WHERE branch_uid=?", (branch_uid,))
        if not rows:
            raise StorageError("unknown branch " + branch_uid)
        return rows[0]["state_version"]


    def add_record_dependency(self, branch_uid, parent_record_uid, child_record_uid,
                              expected_version, reason="authoring dependency"):
        """Append a directed prerequisite -> dependent edge within one branch.

        Edges are append-only; exact retries are no-ops. Cycles and self-edges
        remain permitted because graph readers are cycle-safe and no product
        contract currently forbids them. The free-text ledger.links field is
        intentionally not interpreted as dependency data.
        """
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if not isinstance(parent_record_uid, str) or not parent_record_uid.strip():
            raise StorageError("parent_record_uid is required")
        if not isinstance(child_record_uid, str) or not child_record_uid.strip():
            raise StorageError("child_record_uid is required")
        if not isinstance(expected_version, int) or isinstance(expected_version, bool) or expected_version < 0:
            raise StorageError("expected_version must be a non-negative integer")
        reason = str(reason or "").strip()
        if not reason:
            raise StorageError("dependency reason is required")
        self.db.begin()
        try:
            branch = self.db.query("SELECT state_version FROM branches WHERE branch_uid=?", (branch_uid,))
            if not branch:
                raise StorageError("unknown branch " + branch_uid)
            current = branch[0]["state_version"]
            if current != expected_version:
                raise VersionConflict("expected %d, got %d" % (expected_version, current))
            endpoints = self.db.query(
                "SELECT record_uid,branch_uid,lifecycle_state FROM ledger WHERE record_uid IN (?,?)",
                (parent_record_uid, child_record_uid))
            by_uid = {row["record_uid"]: row for row in endpoints}
            if parent_record_uid not in by_uid or child_record_uid not in by_uid:
                raise StorageError("dependency endpoint does not exist")
            for uid in {parent_record_uid, child_record_uid}:
                row = by_uid[uid]
                if row["branch_uid"] != branch_uid:
                    raise StorageError("dependency endpoint belongs to another branch")
                if row["lifecycle_state"] != "active":
                    raise StorageError("dependency endpoint is not lifecycle-active")
            existing = self.db.query(
                "SELECT 1 FROM record_deps WHERE parent_record_uid=? AND child_record_uid=?",
                (parent_record_uid, child_record_uid))
            if existing:
                self.db.commit()
                return "noop"
            self.db.exec(
                "INSERT INTO record_deps(parent_record_uid,child_record_uid) VALUES (?,?)",
                (parent_record_uid, child_record_uid))
            resulting_version = expected_version + 1
            self.db.exec(
                "INSERT INTO record_dep_audit "
                "(audit_uid,branch_uid,parent_record_uid,child_record_uid,action,"
                "expected_version,resulting_version,reason,created_at) "
                "VALUES (?,?,?,?, 'insert',?,?,?,?)",
                ("depaudit-" + uuid.uuid4().hex, branch_uid, parent_record_uid,
                 child_record_uid, expected_version, resulting_version, reason, now_ts()))
            cur = self.db.exec(
                "UPDATE branches SET state_version=? WHERE branch_uid=? AND state_version=?",
                (resulting_version, branch_uid, expected_version))
            if cur.rowcount != 1:
                raise VersionConflict("branch version changed during dependency insert")
            self.db.commit()
            return "committed"
        except Exception:
            try:
                self.db.rollback()
            except sqlite3.Error:
                pass
            raise

    def preview_record_dependency_impact(self, branch_uid, record_uid,
                                          expected_version, limit=100):
        """Return a read-only, version-fenced view of prerequisites and dependents.

        Recursive CTEs use UNION over record_uid only, so cycles/self-edges
        terminate. Every traversed endpoint is filtered to active records in
        the requested branch. A before/after state_version fence rejects a
        preview if any branch mutation races the multi-query read.
        """
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if not isinstance(record_uid, str) or not record_uid.strip():
            raise StorageError("record_uid is required")
        if not isinstance(expected_version, int) or isinstance(expected_version, bool) or expected_version < 0:
            raise StorageError("expected_version must be a non-negative integer")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise StorageError("limit must be an integer between 1 and 500")

        current = self.get_state_version(branch_uid)
        if current != expected_version:
            raise VersionConflict("expected %d, got %d" % (expected_version, current))
        targets = self.db.query(
            "SELECT record_uid,rec_type,field_path,scope,cause,when_day,when_clock,"
            "certainty,assertion_status,lifecycle_state FROM ledger "
            "WHERE record_uid=? AND branch_uid=?",
            (record_uid, branch_uid))
        if not targets:
            raise NotFoundError("unknown Ledger record in branch")
        target = dict(targets[0])
        if target["lifecycle_state"] != "active":
            raise StorageError("dependency impact target is not lifecycle-active")

        columns = ("l.record_uid,l.rec_type,l.field_path,l.scope,l.cause,l.when_day,l.when_clock,"
                   "l.certainty,l.assertion_status,l.lifecycle_state")
        downstream_rows = self.db.query(
            "WITH RECURSIVE walk(record_uid) AS ("
            " SELECT rd.child_record_uid FROM record_deps rd "
            " JOIN ledger child ON child.record_uid=rd.child_record_uid "
            " WHERE rd.parent_record_uid=? AND child.branch_uid=? "
            " AND child.lifecycle_state='active'"
            " UNION "
            " SELECT rd.child_record_uid FROM record_deps rd "
            " JOIN walk w ON rd.parent_record_uid=w.record_uid "
            " JOIN ledger parent ON parent.record_uid=rd.parent_record_uid "
            " JOIN ledger child ON child.record_uid=rd.child_record_uid "
            " WHERE parent.branch_uid=? AND parent.lifecycle_state='active' "
            " AND child.branch_uid=? AND child.lifecycle_state='active'"
            ") SELECT " + columns + " FROM walk JOIN ledger l ON l.record_uid=walk.record_uid "
            "WHERE l.record_uid<>? ORDER BY l.record_uid LIMIT ?",
            (record_uid, branch_uid, branch_uid, branch_uid, record_uid, limit + 1))
        upstream_rows = self.db.query(
            "WITH RECURSIVE walk(record_uid) AS ("
            " SELECT rd.parent_record_uid FROM record_deps rd "
            " JOIN ledger parent ON parent.record_uid=rd.parent_record_uid "
            " WHERE rd.child_record_uid=? AND parent.branch_uid=? "
            " AND parent.lifecycle_state='active'"
            " UNION "
            " SELECT rd.parent_record_uid FROM record_deps rd "
            " JOIN walk w ON rd.child_record_uid=w.record_uid "
            " JOIN ledger child ON child.record_uid=rd.child_record_uid "
            " JOIN ledger parent ON parent.record_uid=rd.parent_record_uid "
            " WHERE child.branch_uid=? AND child.lifecycle_state='active' "
            " AND parent.branch_uid=? AND parent.lifecycle_state='active'"
            ") SELECT " + columns + " FROM walk JOIN ledger l ON l.record_uid=walk.record_uid "
            "WHERE l.record_uid<>? ORDER BY l.record_uid LIMIT ?",
            (record_uid, branch_uid, branch_uid, branch_uid, record_uid, limit + 1))

        # A version change between any of the SELECTs invalidates the whole
        # response. A write after this final check simply means this preview
        # is an older, explicitly labelled snapshot and must be refreshed.
        final_version = self.get_state_version(branch_uid)
        if final_version != expected_version:
            raise VersionConflict("branch changed while dependency impact was being read")

        downstream = [dict(row) for row in downstream_rows[:limit]]
        upstream = [dict(row) for row in upstream_rows[:limit]]
        return {
            "branch_uid": branch_uid,
            "record_uid": record_uid,
            "state_version": expected_version,
            "limit": limit,
            "target": target,
            "prerequisites": upstream,
            "affected_dependents": downstream,
            "truncated": {
                "prerequisites": len(upstream_rows) > limit,
                "affected_dependents": len(downstream_rows) > limit,
            },
            "read_only": True,
        }


    def preview_cross_domain_impact(self, branch_uid, record_uid,
                                    expected_version, limit=100):
        """Read-only graph projection pinned to one SQLite snapshot."""
        self.db.begin_read_only()
        try:
            result = self._preview_cross_domain_impact_snapshot(
                branch_uid, record_uid, expected_version, limit=limit)
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def _preview_cross_domain_impact_snapshot(self, branch_uid, record_uid,
                                              expected_version, limit=100):
        """Read-only, version-fenced impact projection across explicit Canon links.

        The graph is derived from existing rows only: record_deps, Ledger
        entity_uid/ref_event_uid references, Event actors, and matching INIT
        cards. It never interprets free-text ledger.links or invents edges.
        Actor names resolve only by exact entity UID or exact normalized name;
        ambiguous/unresolved names are reported, not guessed.
        """
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if not isinstance(record_uid, str) or not record_uid.strip():
            raise StorageError("record_uid is required")
        if not isinstance(expected_version, int) or isinstance(expected_version, bool) or expected_version < 0:
            raise StorageError("expected_version must be a non-negative integer")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise StorageError("limit must be an integer between 1 and 500")

        if self.get_state_version(branch_uid) != expected_version:
            raise VersionConflict("cross-domain impact preview is stale; refresh before reading")
        rows = self.db.query(
            "SELECT l.record_uid,l.branch_uid,l.rec_type,l.field_path,l.scope,"
            "l.entity_uid,l.ref_event_uid,l.assertion_status,l.lifecycle_state "
            "FROM ledger l WHERE l.record_uid=? AND l.branch_uid=?",
            (record_uid, branch_uid))
        if not rows:
            raise NotFoundError("unknown Ledger record in branch")
        target = dict(rows[0])
        if target["lifecycle_state"] != "active":
            raise StorageError("cross-domain impact target is not lifecycle-active")

        # Keep the existing directed dependency closure as a distinct layer.
        dependency = self.preview_record_dependency_impact(
            branch_uid, record_uid, expected_version, limit=limit)

        entity_nodes, event_nodes, canon_refs, stale_refs = [], [], [], []
        direct_records = {}
        indirect_records = {}
        resolved_actor_entities = {}

        # Derive safe IN-list sizes from this SQLite build's actual bind limit.
        # The fallback is SQLite's historical default (999), not a guessed modern cap.
        try:
            variable_limit = self.db.conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER)
        except (AttributeError, TypeError):
            variable_limit = 999
        variable_limit = int(variable_limit or 999)
        if variable_limit < 4:
            raise StorageError("SQLite host-parameter limit is too small for cross-domain graph queries")
        entity_actor_chunk = max(1, min(400, (variable_limit - 1) // 2))
        ledger_actor_chunk = max(1, min(400, variable_limit - 3))
        canon_actor_chunk = max(1, min(400, variable_limit - 2))
        indirect_truncated = False

        def add_record(bucket, row, via):
            uid = row["record_uid"]
            if uid == record_uid:
                return
            item = bucket.setdefault(uid, dict(row))
            item.setdefault("via", [])
            if via not in item["via"]:
                item["via"].append(via)

        def records_for_entity(entity_uid, via, bucket):
            found = self.db.query(
                "SELECT record_uid,rec_type,field_path,entity_uid,ref_event_uid,"
                "assertion_status,lifecycle_state FROM ledger "
                "WHERE branch_uid=? AND lifecycle_state='active' AND entity_uid=? "
                "AND record_uid<>? ORDER BY record_uid LIMIT ?",
                (branch_uid, entity_uid, record_uid, limit + 1))
            for row in found[:limit]:
                add_record(bucket, dict(row), via)
            return len(found) > limit

        entity_uid = target.get("entity_uid")
        if entity_uid:
            entity_rows = self.db.query(
                "SELECT entity_uid,branch_uid,entity_type,normalized_name FROM entities "
                "WHERE entity_uid=? AND branch_uid=?", (entity_uid, branch_uid))
            if entity_rows:
                entity = dict(entity_rows[0])
                entity["node_type"] = "entity"
                entity_nodes.append(entity)
                canon_refs.extend([dict(r) for r in self.db.query(
                    "SELECT card_uid,card_type,entity_id,lifecycle_state,source_state_version "
                    "FROM init_cards WHERE branch_uid=? AND lifecycle_state='active' "
                    "AND entity_id IN (?,?) ORDER BY card_uid LIMIT ?",
                    (branch_uid, entity_uid, entity["normalized_name"], limit + 1))[:limit]])
                records_for_entity(entity_uid, "shared_entity", direct_records)
            else:
                foreign = self.db.query(
                    "SELECT branch_uid,entity_type,normalized_name FROM entities WHERE entity_uid=?",
                    (entity_uid,))
                stale_refs.append({
                    "kind": "ledger_entity_ref", "uid": entity_uid,
                    "status": "cross_branch" if foreign else "unknown",
                    "actual_branch_uid": foreign[0]["branch_uid"] if foreign else None,
                })

        event_uid = target.get("ref_event_uid")
        actor_matches = []
        actor_truncated = False
        if event_uid:
            event_rows = self.db.query(
                "SELECT event_uid,branch_uid,seq,when_day,when_clock,actors,action,outcome,"
                "content_hash,lifecycle_state,source_state_version FROM events "
                "WHERE event_uid=? AND branch_uid=?", (event_uid, branch_uid))
            if event_rows and event_rows[0]["lifecycle_state"] == "active":
                event = dict(event_rows[0])
                event["node_type"] = "event"
                event.pop("actors", None)
                event.pop("outcome", None)
                event.pop("content_hash", None)
                event_nodes.append(event)
                found = self.db.query(
                    "SELECT record_uid,rec_type,field_path,entity_uid,ref_event_uid,"
                    "assertion_status,lifecycle_state FROM ledger "
                    "WHERE branch_uid=? AND lifecycle_state='active' AND ref_event_uid=? "
                    "AND record_uid<>? ORDER BY record_uid LIMIT ?",
                    (branch_uid, event_uid, record_uid, limit + 1))
                for row in found[:limit]:
                    add_record(direct_records, dict(row), "shared_event")
                raw_actors = event_rows[0]["actors"]
                try:
                    actors = json.loads(raw_actors) if raw_actors else []
                except (TypeError, ValueError):
                    actors = None
                if not isinstance(actors, list):
                    stale_refs.append({"kind": "event_actors", "uid": event_uid,
                                       "status": "malformed_or_unknown"})
                    actors = []
                actor_truncated = len(actors) > limit
                # Explicit author resolutions bound to this exact Event digest.
                # Stale decisions are reported, never silently applied. The
                # lookup stays lazy and constant-query: it only runs when at
                # least one actor is ambiguous/unresolved, never per actor.
                author_resolutions = None

                def author_resolution(actor):
                    nonlocal author_resolutions
                    if author_resolutions is None:
                        author_resolutions = {}
                        live_digest = event_actor_source_digest(dict(event_rows[0]))
                        for resolution in self.db.query(
                                "SELECT actor_ref,resolved_entity_uid,event_digest "
                                "FROM event_actor_resolutions "
                                "WHERE branch_uid=? AND event_uid=?", (branch_uid, event_uid)):
                            resolved_entity = None
                            if resolution["event_digest"] == live_digest:
                                entity_rows = self.db.query(
                                    "SELECT entity_uid,entity_type,normalized_name FROM entities "
                                    "WHERE branch_uid=? AND entity_uid=?",
                                    (branch_uid, resolution["resolved_entity_uid"]))
                                if entity_rows:
                                    resolved_entity = dict(entity_rows[0])
                            author_resolutions[resolution["actor_ref"]] = {
                                "stale": resolved_entity is None, "entity": resolved_entity}
                    return author_resolutions.get(actor)

                # Resolve actors in bounded batches. The former per-actor
                # Entity + Ledger + INIT queries made large cast events scale
                # as three SQL round-trips per actor.
                actor_values = actors[:limit]
                valid_actors = list(dict.fromkeys(
                    actor for actor in actor_values
                    if isinstance(actor, str) and actor.strip()))
                entity_matches = {}
                for offset in range(0, len(valid_actors), entity_actor_chunk):
                    batch = valid_actors[offset:offset + entity_actor_chunk]
                    marks = ",".join("?" for _ in batch)
                    found_entities = self.db.query(
                        "SELECT entity_uid,entity_type,normalized_name FROM entities "
                        "WHERE branch_uid=? AND (entity_uid IN (" + marks +
                        ") OR normalized_name IN (" + marks + ")) ORDER BY entity_uid",
                        (branch_uid, *batch, *batch))
                    for actor in batch:
                        entity_matches[actor] = {
                            row["entity_uid"]: dict(row) for row in found_entities
                            if row["entity_uid"] == actor or row["normalized_name"] == actor
                        }

                resolved_actor_entities = {}
                for actor in actor_values:
                    if not isinstance(actor, str) or not actor.strip():
                        actor_matches.append({"actor": actor, "status": "invalid"})
                        continue
                    unique = entity_matches.get(actor, {})
                    if len(unique) == 1:
                        resolved = next(iter(unique.values()))
                        resolved_actor_entities[resolved["entity_uid"]] = resolved
                        actor_matches.append({"actor": actor, "status": "resolved",
                                              "entity_uid": resolved["entity_uid"]})
                    else:
                        author = author_resolution(actor)
                        if author is not None and not author["stale"]:
                            resolved = dict(author["entity"], resolution="author_explicit")
                            resolved_actor_entities[resolved["entity_uid"]] = resolved
                            actor_matches.append({"actor": actor, "status": "resolved",
                                                  "entity_uid": resolved["entity_uid"],
                                                  "resolution_source": "author_explicit"})
                        else:
                            match = {"actor": actor,
                                     "status": "ambiguous" if unique else "unresolved"}
                            if author is not None and author["stale"]:
                                match["author_resolution_stale"] = True
                            actor_matches.append(match)

                actor_entity_ids = sorted(resolved_actor_entities)
                for offset in range(0, len(actor_entity_ids), ledger_actor_chunk):
                    batch = actor_entity_ids[offset:offset + ledger_actor_chunk]
                    marks = ",".join("?" for _ in batch)
                    remaining = max(0, limit + 1 - len(indirect_records))
                    if remaining == 0:
                        indirect_truncated = True
                        break
                    found_actor_records = self.db.query(
                        "SELECT record_uid,rec_type,field_path,entity_uid,ref_event_uid,"
                        "assertion_status,lifecycle_state FROM ledger "
                        "WHERE branch_uid=? AND lifecycle_state='active' "
                        "AND entity_uid IN (" + marks + ") AND record_uid<>? "
                        "ORDER BY record_uid LIMIT ?",
                        (branch_uid, *batch, record_uid, remaining))
                    for row in found_actor_records:
                        add_record(indirect_records, dict(row), "event_actor_entity")
                    if len(indirect_records) > limit:
                        indirect_truncated = True
                        break

                actor_entity_names = sorted({
                    row["normalized_name"] for row in resolved_actor_entities.values()
                    if row.get("normalized_name")
                })
                canon_entity_keys = actor_entity_ids + actor_entity_names
                for offset in range(0, len(canon_entity_keys), canon_actor_chunk):
                    batch = canon_entity_keys[offset:offset + canon_actor_chunk]
                    marks = ",".join("?" for _ in batch)
                    canon_refs.extend([dict(r) for r in self.db.query(
                        "SELECT card_uid,card_type,entity_id,lifecycle_state,source_state_version "
                        "FROM init_cards WHERE branch_uid=? AND lifecycle_state='active' "
                        "AND entity_id IN (" + marks + ") ORDER BY card_uid LIMIT ?",
                        (branch_uid, *batch, limit + 1))[:limit]])
            else:
                foreign = self.db.query(
                    "SELECT branch_uid,lifecycle_state FROM events WHERE event_uid=?", (event_uid,))
                stale_refs.append({
                    "kind": "ledger_event_ref", "uid": event_uid,
                    "status": ("cross_branch" if foreign and foreign[0]["branch_uid"] != branch_uid
                               else "inactive" if foreign else "unknown"),
                    "actual_branch_uid": foreign[0]["branch_uid"] if foreign else None,
                })

        # Include Actor entities as graph nodes, without implying that a prose
        # name match is certain unless it was an exact, unique normalized key.
        for uid, entity in resolved_actor_entities.items():
            if not any(x["entity_uid"] == uid for x in entity_nodes):
                node = dict(entity)
                node.update({"branch_uid": branch_uid, "node_type": "entity",
                             "resolution": entity.get("resolution", "exact_actor_match")})
                entity_nodes.append(node)

        # Deduplicate INIT cards reached through multiple explicit entity paths.
        canon_by_uid = {r["card_uid"]: r for r in canon_refs}
        direct_list = [direct_records[k] for k in sorted(direct_records)[:limit]]
        indirect_list = [indirect_records[k] for k in sorted(indirect_records)
                         if k not in direct_records][:limit]
        final_version = self.get_state_version(branch_uid)
        if final_version != expected_version:
            raise VersionConflict("branch changed while cross-domain impact was being read")

        return {
            "branch_uid": branch_uid,
            "record_uid": record_uid,
            "state_version": expected_version,
            "target": target,
            "nodes": {"entities": entity_nodes[:limit], "events": event_nodes[:limit],
                      "init_cards": list(canon_by_uid.values())[:limit]},
            "direct_cross_domain_records": direct_list,
            "indirect_cross_domain_records": indirect_list,
            "record_dependencies": {
                "prerequisites": dependency["prerequisites"],
                "affected_dependents": dependency["affected_dependents"],
                "truncated": dependency["truncated"],
            },
            "actor_resolution": actor_matches,
            "stale_or_unknown_references": stale_refs,
            "truncated": {
                "direct_cross_domain_records": len(direct_records) > limit,
                "indirect_cross_domain_records": indirect_truncated or len(indirect_records) > limit,
                "actor_resolution": actor_truncated,
                "nodes": (len(entity_nodes) > limit or len(event_nodes) > limit
                          or len(canon_by_uid) > limit),
            },
            "read_only": True,
            "graph_contract": "explicit-refs-only; no ledger.links inference",
        }

    # ---------- WAL ----------
    def _wal(self, txid, state, branch_uid, payload):
        seq = len(self.db.query("SELECT seq FROM wal WHERE txid=?", (txid,))) + 1
        self.db.exec("INSERT INTO wal (txid, seq, state, branch_uid, payload, created_at) VALUES (?,?,?,?,?,?)",
                     (txid, seq, state, branch_uid, json.dumps(payload, ensure_ascii=False), now_ts()))

    def _tx_last_state(self, txid):
        rows = self.db.query("SELECT state FROM wal WHERE txid=? ORDER BY seq DESC LIMIT 1", (txid,))
        return rows[0]["state"] if rows else None

    def _tx_payload(self, txid):
        rows = self.db.query("SELECT payload FROM wal WHERE txid=? ORDER BY seq DESC", (txid,))
        fallback = {}
        has_fallback = False
        for row in rows:
            try:
                payload = json.loads(row["payload"]) if row["payload"] else {}
            except (TypeError, ValueError) as exc:
                raise StorageError("malformed WAL JSON payload for transaction " + str(txid)) from exc
            if not isinstance(payload, dict):
                raise StorageError("WAL payload must be a JSON object for transaction " + str(txid))
            if not has_fallback:
                fallback = payload
                has_fallback = True
            if payload.get("staged") or payload.get("pre_image"):
                return payload
        return fallback

    # ---------- EventManager ----------
    def ingest_events(self, branch_uid, events, message_uid, swipe_uid=None,
                      source_revision=None, source_state_version=None):
        """Persist events with message/swipe/revision provenance.
        Branch-global seq remains unique in this release; a conflicting alternate
        event is rejected rather than overwriting an earlier event."""
        mapping = {}
        if message_uid is not None:
            self.db.exec("INSERT OR IGNORE INTO messages (message_uid, branch_uid, current_revision) VALUES (?,?,1)",
                         (message_uid, branch_uid))
        for ev in events:
            seq = ev["seq"]
            h = sha256(ev)
            dup = self.db.query("SELECT event_uid,content_hash,source_message_uid,source_swipe_uid,"
                                "source_revision FROM events WHERE branch_uid=? AND seq=?", (branch_uid, seq))
            if dup:
                old = dup[0]
                same_source = (old["source_message_uid"] == message_uid
                               and old["source_swipe_uid"] == swipe_uid
                               and old["source_revision"] == source_revision)
                if same_source and old["content_hash"] == h:
                    mapping[seq] = old["event_uid"]
                    continue
                raise StorageError("duplicate seq %d in branch %s (different source or payload)" % (seq, branch_uid))
            event_uid = "evt-" + uuid.uuid4().hex[:12]
            self.db.exec(
                "INSERT INTO events (event_uid, branch_uid, seq, when_day, when_clock, actors, action, "
                "outcome, consequence, priority, offscreen, channel, source_message_uid, source_swipe_uid, "
                "source_revision, source_state_version, content_hash, lifecycle_state) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'active')",
                (event_uid, branch_uid, seq, _day(ev["when"]), _clock(ev["when"]),
                 dump_known(parse_known(ev["actors"])), ev["action"], ev["outcome"], ev["consequence"], ev["priority"],
                 1 if ev.get("offscreen") else 0, ev.get("channel"), message_uid, swipe_uid,
                 source_revision, source_state_version, h))
            mapping[seq] = event_uid
        return mapping

    def resolve_ref(self, branch_uid, ref):
        rows = self.db.query("SELECT event_uid FROM events WHERE branch_uid=? AND seq=?", (branch_uid, int(ref[1:])))
        return rows[0]["event_uid"] if rows else None

    # ---------- soft entity name → technical uid resolution ----------
    def _entity_ids_by_type(self, branch_uid, rec_type):
        """Existing technical ids for one rec_type, parsed from ledger idempotency_keys."""
        rows = self.db.query(
            "SELECT idempotency_key FROM ledger WHERE branch_uid=? AND rec_type=? AND lifecycle_state='active'",
            (branch_uid, rec_type))
        ids = set()
        for row in rows:
            parts = row["idempotency_key"].split("|")
            if len(parts) >= 2 and ":" in parts[1]:
                ids.add(parts[1].split(":", 1)[1])
        return ids

    def _resolve_entity_id(self, branch_uid, rec_type, raw_id, type_ids_cache=None):
        """Softly resolve a human-readable entity name to its technical uid.

        Character ids are resolved through ``story_aliases()`` (ledger
        idempotency keys, rec_type='character'). Location ids are resolved
        through the init_cards location registry (card_type='location').

        Returns (resolved_id, resolved). ``resolved`` is True only when exactly
        one unambiguous match was found and the id was substituted; otherwise
        ``raw_id`` is returned untouched (no silent substitution on ambiguous
        or empty matches — the block stays quarantine-compatible).
        """
        raw_id = str(raw_id or "").strip()
        if not raw_id:
            return (raw_id, False)
        rec_type = (rec_type or "").strip()
        # Already a technical uid? Exact match against stored ids for this type.
        if type_ids_cache is None:
            existing = self._entity_ids_by_type(branch_uid, rec_type)
        else:
            if rec_type not in type_ids_cache:
                type_ids_cache[rec_type] = self._entity_ids_by_type(branch_uid, rec_type)
            existing = type_ids_cache[rec_type]
        if raw_id in existing:
            return (raw_id, True)
        matches = []
        if rec_type == "character":
            story_aliases = getattr(self, "story_aliases", None)
            if story_aliases is not None:
                try:
                    matches = list(story_aliases(branch_uid, raw_id) or [])
                except Exception:
                    matches = []
        elif rec_type == "location":
            rows = self.db.query(
                "SELECT entity_id FROM init_cards WHERE branch_uid=? AND card_type='location' "
                "AND lifecycle_state='active'", (branch_uid,))
            q = raw_id.casefold()
            for lr in rows:
                eid = (lr["entity_id"] or "").strip()
                if not eid:
                    continue
                ef = eid.casefold()
                if ef == q:
                    if eid not in matches:
                        matches.append(eid)
        if len(matches) == 1:
            return (matches[0], True)
        # Zero or multiple matches → ambiguous, leave raw_id untouched.
        return (raw_id, False)

    # ---------- staging (валидация + дедупликация, вне транзакции) ----------
    def _stage(self, branch_uid, records, message_uid, swipe_uid, user_correction=False,
               source_revision=1, source_state_version=None):
        staged = {}
        # Snapshot existing entity IDs once per type for this staging pass.
        # Do not share across calls or mutate it from uncommitted proposals.
        type_ids_cache = {}
        for rec in records:
            verdict, detail = self.validator.validate_update(rec, user_correction)
            if verdict != "accept":
                self.db.exec("INSERT INTO quarantine (reason,payload,created_at) VALUES (?,?,?)",
                             (verdict + ": " + detail, json.dumps(rec, ensure_ascii=False), now_ts()))
                continue
            event_uid = self.resolve_ref(branch_uid, rec["ref"])
            if event_uid is None:
                self.db.exec("INSERT INTO quarantine (reason,payload,created_at) VALUES ('unresolved_ref',?,?)",
                             (json.dumps(rec, ensure_ascii=False), now_ts()))
                continue
            # Soft name→uid resolution for character/location ids. Ambiguous or
            # empty matches leave raw_id untouched (no silent substitution).
            rec_id, _resolved = self._resolve_entity_id(branch_uid, rec.get("type", ""), rec.get("id", ""), type_ids_cache=type_ids_cache)
            key_parts = [branch_uid, rec["type"] + ":" + rec_id, rec["field"], rec["ref"], swipe_uid or ""]
            if source_revision != 1:
                key_parts.append("r%d" % source_revision)
            key = "|".join(key_parts)
            h = sha256(rec)
            existing = self.db.query("SELECT record_uid, content_hash, record_version FROM ledger WHERE branch_uid=? AND idempotency_key=?",
                                     (branch_uid, key))
            if existing and existing[0]["content_hash"] == h:
                continue
            # Контентная дедупликация: тот же факт с тем же содержимым уже существует
            # под тем же swipe того же сообщения (regenerate с идентичным выводом) -> noop.
            # Дедуп ограничен тем же swipe_uid: одинаковый факт под ДРУГИМ swipe должен
            # создать свою запись, иначе при переключении свайпа факт исчезнет из канона.
            base = "|".join([branch_uid, rec["type"] + ":" + rec_id, rec["field"], rec["ref"]])
            swipe_prefix = base + "|" + (swipe_uid or "")
            # Do not use LIKE here: swipe UIDs may contain "_" or "%", which
            # would turn an exact same-swipe dedupe into a cross-swipe match.
            dup = self.db.query(
                "SELECT record_uid FROM ledger WHERE branch_uid=? "
                "AND substr(idempotency_key,1,length(?))=? "
                "AND (length(idempotency_key)=length(?) "
                "OR substr(idempotency_key,length(?)+1,1)='|') "
                "AND content_hash=? AND source_message_uid IS ?",
                (branch_uid, swipe_prefix, swipe_prefix, swipe_prefix, swipe_prefix, h, message_uid))
            if dup:
                continue
            staged[key] = {
                "record_uid": existing[0]["record_uid"] if existing else "rec-" + uuid.uuid4().hex[:12],
                "idempotency_key": key, "rec_type": rec["type"], "field_path": rec["field"], "scope": rec["scope"],
                "ref_event_uid": event_uid, "was_value": rec["was"], "now_value": rec["now"],
                "cause": rec["cause"], "when_day": _day(rec["when"]), "when_clock": _clock(rec["when"]),
                "certainty": rec["certainty"], "assertion_status": rec["status"],
                "known_by": dump_known(parse_known(rec.get("known_by"))) if rec["type"] in ("secret","knowledge","clue") else (rec.get("known_by") or ""),
                "links": dump_known(parse_known(rec.get("links"))),
                "source": rec.get("source",""), "reveal_condition": rec.get("reveal_condition",""),
                "visibility": rec.get("visibility", "character"),
                "epistemic_role": rec.get("epistemic_role", "unspecified"),
                "source_message_uid": message_uid, "source_swipe_uid": swipe_uid,
                "source_revision": source_revision, "source_state_version": source_state_version,
                "content_hash": h,
            }
        return staged

    # ---------- commit (атомарный, optimistic locking, read-back) ----------
    def commit(self, branch_uid, records, message_uid, swipe_uid, expected_version,
               user_correction=False, source_revision=None, _finalize=None):
        if branch_uid is None:
            for r in records:
                self.db.exec("INSERT INTO quarantine (reason,payload,created_at) VALUES ('unknown_branch',?,?)",
                             (json.dumps(r, ensure_ascii=False), now_ts()))
            return "quarantined"
        if expected_version is None:
            raise VersionConflict("expected_version is mandatory")

        # Resolve the message revision before staging; never stamp every update as revision 1.
        if source_revision is None:
            rows = self.db.query("SELECT current_revision FROM messages WHERE message_uid=?", (message_uid,)) if message_uid else []
            source_revision = rows[0]["current_revision"] if rows else 1
        if not isinstance(source_revision, int) or source_revision < 1:
            raise StorageError("source_revision must be a positive integer")
        txid = str(uuid.uuid4())

        # --- begin atomic commit ---
        self.db.begin()
        try:
            current = self.get_state_version(branch_uid)
            if current != expected_version:
                self.db.rollback()
                raise VersionConflict("expected %d, got %d" % (expected_version, current))
            # Stage inside the transaction so quarantine writes and dedupe reads are atomic.
            staged = self._stage(branch_uid, records, message_uid, swipe_uid, user_correction,
                                 source_revision, expected_version)

            if not staged:
                # Internal finalizers (e.g. Canon Proposal state transition) must
                # share this transaction even when the Ledger payload is idempotent.
                if _finalize is not None:
                    _finalize()
                    cur = self.db.exec(
                        "UPDATE branches SET state_version=state_version+1 "
                        "WHERE branch_uid=? AND state_version=?",
                        (branch_uid, expected_version))
                    if cur.rowcount != 1:
                        raise VersionConflict("version bump failed while finalizing idempotent Ledger commit")
                self.db.commit()
                return "noop"

            if message_uid is not None:
                self.db.exec("INSERT OR IGNORE INTO messages (message_uid, branch_uid, current_revision) VALUES (?,?,1)",
                             (message_uid, branch_uid))
                msg = self.db.query("SELECT branch_uid,current_revision FROM messages WHERE message_uid=?",
                                    (message_uid,))
                if not msg or msg[0]["branch_uid"] != branch_uid:
                    self.db.rollback()
                    raise StorageError("message_uid belongs to another branch")
                if source_revision < msg[0]["current_revision"]:
                    self.db.rollback()
                    raise VersionConflict("stale message revision %d < current %d" %
                                           (source_revision, msg[0]["current_revision"]))
                self.db.exec("UPDATE messages SET current_revision=?,current_swipe_uid=? "
                             "WHERE message_uid=?",
                             (max(source_revision, msg[0]["current_revision"]), swipe_uid, message_uid))

            pre_image = {}
            for key in staged:
                rows = self.db.query("SELECT * FROM ledger WHERE branch_uid=? AND idempotency_key=?", (branch_uid, key))
                pre_image[key] = dict(rows[0]) if rows else None

            payload = {"pre_image": pre_image, "staged": staged, "expected_version": expected_version}
            self._wal(txid, "prepared", branch_uid, payload)
            self._apply_staged(branch_uid, staged)
            self._wal(txid, "applied", branch_uid, payload)

            # read-back
            ok = self._verify_staged(branch_uid, staged)
            if not ok:
                self._rollback(pre_image)
                self._wal(txid, "rolled_back", branch_uid, {"pre_image": pre_image})
                self.db.commit()
                return "rolled_back"
            self._wal(txid, "verified", branch_uid, payload)

            # Finalize caller-owned state before the single branch-version
            # increment. Any failure still rolls back the staged Ledger rows.
            if _finalize is not None:
                _finalize()

            cur = self.db.exec("UPDATE branches SET state_version = state_version + 1 WHERE branch_uid=? AND state_version=?",
                               (branch_uid, expected_version))
            if cur.rowcount != 1:
                self._rollback(pre_image)
                self._wal(txid, "rolled_back", branch_uid, {"pre_image": pre_image})
                self.db.commit()
                raise VersionConflict("version bump failed (rowcount=%d)" % cur.rowcount)

            self._wal(txid, "committed", branch_uid, {"pre_image": pre_image})
            self.db.commit()
            return "committed"
        except VersionConflict:
            try: self.db.rollback()
            except sqlite3.Error: pass
            raise
        except StorageError:
            try: self.db.rollback()
            except sqlite3.Error: pass
            raise
        except Exception:
            try: self.db.rollback()
            except sqlite3.Error: pass
            raise

    def _apply_staged(self, branch_uid, staged):
        for key, rec in staged.items():
            # UPSERT: сохраняем record_uid, увеличиваем record_version при конфликте.
            self.db.exec(
                "INSERT INTO ledger (record_uid, branch_uid, idempotency_key, rec_type, field_path, scope, "
                "ref_event_uid, was_value, now_value, cause, when_day, when_clock, certainty, assertion_status, lifecycle_state, "
                "known_by, links, source, reveal_condition, visibility, epistemic_role, record_version, source_message_uid, source_swipe_uid, "
                "source_revision, source_state_version, content_hash) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'active', ?,?,?,?,?,?,1,?,?,?,?,?) "
                "ON CONFLICT(branch_uid, idempotency_key) DO UPDATE SET "
                "rec_type=excluded.rec_type, field_path=excluded.field_path, scope=excluded.scope, "
                "ref_event_uid=excluded.ref_event_uid, was_value=excluded.was_value, now_value=excluded.now_value, "
                "cause=excluded.cause, when_day=excluded.when_day, when_clock=excluded.when_clock, "
                "certainty=excluded.certainty, assertion_status=excluded.assertion_status, "
                "lifecycle_state='active', known_by=excluded.known_by, links=excluded.links, source=excluded.source, "
                "reveal_condition=excluded.reveal_condition, visibility=excluded.visibility, epistemic_role=excluded.epistemic_role, record_version=ledger.record_version+1, "
                "source_message_uid=excluded.source_message_uid, source_swipe_uid=excluded.source_swipe_uid, "
                "source_revision=excluded.source_revision, source_state_version=excluded.source_state_version, "
                "content_hash=excluded.content_hash",
                (rec["record_uid"], branch_uid, key, rec["rec_type"], rec["field_path"], rec["scope"],
                 rec["ref_event_uid"], rec["was_value"], rec["now_value"], rec["cause"],
                 rec.get("when_day"), rec.get("when_clock"), rec["certainty"],
                 rec["assertion_status"], rec["known_by"], rec.get("links") or "", rec["source"], rec["reveal_condition"],
                 rec.get("visibility", "character"), rec.get("epistemic_role", "unspecified"), rec["source_message_uid"], rec["source_swipe_uid"], rec["source_revision"],
                 rec.get("source_state_version"), rec["content_hash"]))

    def _verify_staged(self, branch_uid, staged):
        for key, rec in staged.items():
            rows = self.db.query("SELECT record_uid, content_hash, source_message_uid, source_swipe_uid, "
                                 "source_revision, source_state_version, visibility, epistemic_role FROM ledger "
                                 "WHERE branch_uid=? AND idempotency_key=?",
                                 (branch_uid, key))
            if len(rows) != 1:
                return False
            if rows[0]["content_hash"] != rec["content_hash"]:
                return False
            if rows[0]["record_uid"] != rec["record_uid"]:
                return False
            for field in ("source_message_uid","source_swipe_uid","source_revision","source_state_version",
                          "visibility","epistemic_role"):
                default = "character" if field == "visibility" else (
                    "unspecified" if field == "epistemic_role" else None)
                if rows[0][field] != rec.get(field, default):
                    return False
        return True

    def _rollback(self, pre_image):
        # Полное восстановление pre-image: UPDATE существующих (по branch_uid+key),
        # INSERT отсутствующих, DELETE новых. Ловим реальные sqlite3.Error.
        # Бросает StorageError, если полное восстановление невозможно после всех попыток.
        cols = ["record_uid","branch_uid","entity_uid","idempotency_key","rec_type","field_path",
                "scope","ref_event_uid","was_value","now_value","cause","when_day","when_clock",
                "certainty","assertion_status","lifecycle_state","known_by","links","source",
                "reveal_condition","visibility","epistemic_role","record_version","source_message_uid","source_swipe_uid",
                "source_revision","source_state_version","content_hash"]
        set_cols = [c for c in cols if c != "idempotency_key"]
        set_clause = ", ".join("%s=?" % c for c in set_cols)
        insert_cols = ", ".join(cols)
        insert_ph = ", ".join("?" for _ in cols)
        last_err = None
        for attempt in range(ROLLBACK_MAX_RETRIES):
            try:
                for key, prev in pre_image.items():
                    # branch_uid: из pre-image, иначе из ключа (branch_uid|type:id|field|ref|swipe).
                    branch = prev.get("branch_uid") if prev else key.split("|", 1)[0]
                    if prev is None:
                        self.db.exec("DELETE FROM ledger WHERE idempotency_key=? AND branch_uid=?",
                                     (key, branch))
                    else:
                        defaults = {"visibility": "character", "epistemic_role": "unspecified"}
                        vals = [prev.get(c, defaults.get(c)) for c in set_cols]
                        cur = self.db.exec(
                            "UPDATE ledger SET " + set_clause +
                            " WHERE idempotency_key=? AND branch_uid=?",
                            vals + [key, branch])
                        if cur.rowcount == 0:
                            # Строка отсутствует (была удалена) — восстанавливаем INSERT.
                            self.db.exec(
                                "INSERT INTO ledger (" + insert_cols + ") VALUES (" + insert_ph + ")",
                                [prev.get(c, defaults.get(c)) for c in cols])
                return
            except sqlite3.Error as e:
                last_err = e
                continue
        raise StorageError("rollback failed after %d attempts: %s" % (ROLLBACK_MAX_RETRIES, last_err))

    def get_recovery_status(self, limit=20):
        """Return bounded, payload-free status for unresolved Ledger WAL transactions."""
        try:
            limit = max(1, min(int(limit), 100))
        except (TypeError, ValueError):
            limit = 20
        txids = self.db.query(
            "SELECT txid, MAX(seq) AS last_seq FROM wal GROUP BY txid "
            "ORDER BY MAX(created_at) DESC")
        counts = {}
        manual = []
        unresolved = []
        for item in txids:
            txid = item["txid"]
            rows = self.db.query(
                "SELECT state, branch_uid, created_at, payload FROM wal "
                "WHERE txid=? AND seq=? LIMIT 1", (txid, item["last_seq"]))
            if not rows:
                continue
            row = rows[0]
            state = row["state"]
            counts[state] = counts.get(state, 0) + 1
            if state in ("committed", "rolled_back"):
                continue
            payload = {}
            malformed_payload = False
            try:
                decoded = json.loads(row["payload"] or "{}")
                if isinstance(decoded, dict):
                    payload = decoded
                else:
                    malformed_payload = True
            except (TypeError, ValueError):
                malformed_payload = True
            reason = str(payload.get("reason", ""))[:160]
            if malformed_payload and not reason:
                reason = "malformed WAL payload"
            entry = {
                "txid": str(txid)[:128],
                "state": state,
                "branch_uid": row["branch_uid"],
                "created_at": row["created_at"],
                "reason": reason,
            }
            unresolved.append(entry)
            if state == "needs_manual":
                manual.append(entry)
        return {
            "ok": not manual and not unresolved,
            "counts": counts,
            "unresolved_count": len(unresolved),
            "needs_manual_count": len(manual),
            "needs_manual": manual[:limit],
            "unresolved": unresolved[:limit],
            "truncated": len(unresolved) > limit,
        }

    # ---------- восстановление при запуске ----------
    def _recover_on_startup(self):
        txids = self.db.query("SELECT DISTINCT txid FROM wal WHERE state NOT IN ('committed','rolled_back')")
        for row in txids:
            txid = row["txid"]
            # Serialize recovery with writers and re-read after acquiring the
            # lock. The initial scan is only a hint, never authority to replay.
            self.db.begin()
            try:
                last = self._tx_last_state(txid)
                if last in ("committed", "rolled_back", "needs_manual"):
                    self.db.commit()
                    continue
                entries = self.db.query("SELECT * FROM wal WHERE txid=? ORDER BY seq", (txid,))
                branch = entries[0]["branch_uid"] if entries else None
                try:
                    payload = self._tx_payload(txid)
                    staged = payload.get("staged", {})
                    pre_image = payload.get("pre_image", {})
                    expected = payload.get("expected_version")
                    if not isinstance(staged, dict) or not isinstance(pre_image, dict):
                        raise StorageError("WAL staged/pre_image fields must be JSON objects")
                    required_staged = ("record_uid", "content_hash", "source_message_uid",
                                       "source_swipe_uid", "source_revision", "source_state_version")
                    if any(not isinstance(key, str) or not key or
                           not isinstance(rec, dict) or
                           any(field not in rec for field in required_staged)
                           for key, rec in staged.items()):
                        raise StorageError("malformed staged WAL record")
                    if any(not isinstance(key, str) or not key or
                           (prev is not None and not isinstance(prev, dict))
                           for key, prev in pre_image.items()):
                        raise StorageError("malformed WAL pre-image record")
                    if any(isinstance(prev, dict) and
                           (prev.get("branch_uid") != branch or
                            prev.get("idempotency_key") != key)
                           for key, prev in pre_image.items()):
                        raise StorageError("WAL pre-image identity mismatch")
                    if staged and set(staged) != set(pre_image):
                        raise StorageError("WAL staged/pre-image coverage mismatch")
                    if not branch or self.get_state_version(branch) is None:
                        raise StorageError("WAL recovery branch is missing")
                    if expected is not None and (isinstance(expected, bool) or not isinstance(expected, int)):
                        raise StorageError("WAL expected_version must be an integer")
                except (StorageError, AttributeError, TypeError, ValueError):
                    self._wal(txid, "needs_manual", branch,
                              {"reason": "malformed WAL payload"})
                    self.db.commit()
                    continue

                if last == "prepared":
                    current = self.get_state_version(branch) if branch else None
                    if ((expected is None and pre_image) or
                            (expected is not None and current != expected)):
                        self._wal(txid, "needs_manual", branch,
                                  {"reason": "prepared recovery version mismatch",
                                   "cur": current, "expected": expected})
                        self.db.commit()
                        continue
                    try:
                        self._rollback(pre_image)
                        self._wal(txid, "rolled_back", branch, {"pre_image": pre_image})
                    except StorageError:
                        self._wal(txid, "needs_manual", branch,
                                  {"pre_image": pre_image, "reason": "rollback failed"})
                    # Every terminal recovery record must be committed before
                    # leaving this iteration; otherwise the next BEGIN nests.
                    self.db.commit()
                    continue

                if last in ("applied", "verified"):
                    # Never replay or restore an old pre-image over a newer branch.
                    current = self.get_state_version(branch)
                    if expected is None or current != expected:
                        self._wal(txid, "needs_manual", branch,
                                  {"reason": "recovery version mismatch",
                                   "cur": current, "expected": expected})
                        self.db.commit()
                        continue
                    all_present = bool(staged) and self._verify_staged(branch, staged)
                    if all_present:
                        # данные записаны; версия могла не успеть обновиться
                        cur = self.get_state_version(branch) if branch else None
                        if expected is not None and cur == expected:
                            self.db.exec("UPDATE branches SET state_version = state_version + 1 WHERE branch_uid=? AND state_version=?",
                                         (branch, expected))
                            self._wal(txid, "committed", branch, {"pre_image": pre_image})
                        else:
                            # Версия уже изменена другой транзакцией — не помечаем committed,
                            # иначе последующие транзакции увидят устаревшую версию.
                            self._wal(txid, "needs_manual", branch,
                                      {"pre_image": pre_image, "reason": "version mismatch", "cur": cur, "expected": expected})
                    else:
                        try:
                            self._rollback(pre_image)
                            self._wal(txid, "rolled_back", branch, {"pre_image": pre_image})
                        except StorageError:
                            self._wal(txid, "needs_manual", branch,
                                      {"pre_image": pre_image, "reason": "rollback failed"})

                self.db.commit()
            except Exception:
                self.db.rollback()
                raise

    # ---------- lifecycle (transactional across every source projection) ----------


    def _author_only_purge_blockers(self, record, record_uid):
        """Structured blockers for an author-only Ledger purge (no record content)."""
        blockers = []
        if record["visibility"] != "author_only" and record["epistemic_role"] != "author_knowledge":
            blockers.append({"code": "not_author_only", "count": 1})
        deps = self.db.query(
            "SELECT 1 FROM record_deps WHERE parent_record_uid=? OR child_record_uid=?",
            (record_uid,record_uid))
        audits = self.db.query(
            "SELECT 1 FROM record_dep_audit WHERE parent_record_uid=? OR child_record_uid=?",
            (record_uid,record_uid))
        if deps:
            blockers.append({"code": "record_dependencies", "count": len(deps)})
        if audits:
            blockers.append({"code": "record_dependency_audit", "count": len(audits)})
        return blockers

    def list_ledger_records(self, branch_uid, lifecycle_state="active", limit=200):
        """Read-only list of Ledger rows for policy inspection/editing."""
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if lifecycle_state not in ("active", "tombstoned", "superseded", "retracted"):
            raise StorageError("lifecycle_state must be active, tombstoned, superseded or retracted")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1 or limit > 1000:
            raise StorageError("limit must be an integer between 1 and 1000")
        if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
            raise NotFoundError("unknown branch " + str(branch_uid))
        rows = self.db.query(
            "SELECT l.record_uid,l.idempotency_key,l.rec_type,l.field_path,l.scope,"
            "l.ref_event_uid,e.seq AS ref_seq,l.was_value,l.now_value,l.cause,"
            "l.when_day,l.when_clock,l.certainty,l.assertion_status,l.lifecycle_state,"
            "l.known_by,l.links,l.source,l.reveal_condition,l.visibility,l.epistemic_role,"
            "l.record_version,l.source_message_uid,l.source_swipe_uid,l.source_revision,"
            "l.source_state_version,l.content_hash "
            "FROM ledger l LEFT JOIN events e ON e.event_uid=l.ref_event_uid "
            "WHERE l.branch_uid=? AND l.lifecycle_state=? "
            "ORDER BY l.rec_type,l.field_path,l.record_version DESC,l.record_uid LIMIT ?",
            (branch_uid, lifecycle_state, limit))
        out = []
        for row in rows:
            item = dict(row)
            key = item.get("idempotency_key") or ""
            parts = key.split("|")
            entity_id = ""
            if len(parts) >= 2 and ":" in parts[1]:
                entity_id = parts[1].split(":", 1)[1]
            item["entity_id"] = entity_id
            item["id"] = entity_id
            item["type"] = item.get("rec_type")
            item["field"] = item.get("field_path")
            item["ref"] = "E%d" % item["ref_seq"] if item.get("ref_seq") is not None else None
            when_day = item.get("when_day")
            when_clock = item.get("when_clock")
            if when_day is not None and when_clock:
                item["when"] = "Day %s, %s" % (when_day, when_clock)
            elif when_day is not None:
                item["when"] = "Day %s" % when_day
            elif when_clock:
                item["when"] = str(when_clock)
            else:
                item["when"] = ""
            item["was"] = item.get("was_value")
            item["now"] = item.get("now_value")
            item["status"] = item.get("assertion_status")
            item["known_by"] = parse_known(item.get("known_by"))
            out.append(item)
        return out

    def preview_author_only_ledger_purge(self, branch_uid, record_uid):
        """Read-only purge eligibility with structured blockers (never record content)."""
        if (not isinstance(branch_uid,str) or not branch_uid.strip()
                or not isinstance(record_uid,str) or not record_uid.strip()):
            raise StorageError("branch_uid and record_uid are required")
        with self.db.read_snapshot():
            branch = self.db.query("SELECT state_version FROM branches WHERE branch_uid=?", (branch_uid,))
            if not branch:
                raise NotFoundError("unknown branch " + str(branch_uid))
            rows = self.db.query(
                "SELECT record_uid,record_version,visibility,epistemic_role,content_hash "
                "FROM ledger WHERE branch_uid=? AND record_uid=?", (branch_uid,record_uid))
            if len(rows) != 1:
                raise NotFoundError("author-only Ledger record not found in branch")
            record = dict(rows[0])
            blockers = self._author_only_purge_blockers(record, record_uid)
            taint = self._summary_taint_state(branch_uid)
            return {"branch_uid":branch_uid,"record_uid":record_uid,
                    "state_version":int(branch[0]["state_version"]),
                    "record_version":int(record["record_version"]),
                    "visibility":record["visibility"],
                    "epistemic_role":record["epistemic_role"],
                    "content_hash":record["content_hash"],
                    "eligible":not blockers,"blockers":blockers,
                    "summary_taint":{"active":bool(taint["active"]),
                                     "generation":int(taint["generation"])}}

    def purge_author_only_ledger_record(self, branch_uid, record_uid, expected_version,
                                        expected_record_version, actor, reason, now=None):
        """Physically purge one author-only Ledger row and taint every branch Summary atomically."""
        if type(expected_version) is not int or expected_version < 0:
            raise StorageError("expected_version must be a nonnegative integer")
        if type(expected_record_version) is not int or expected_record_version < 1:
            raise StorageError("expected_record_version must be a positive integer")
        actor, reason = str(actor or "").strip(), str(reason or "").strip()
        if not actor or not reason:
            raise StorageError("purge actor and reason are required")
        if not isinstance(branch_uid,str) or not branch_uid.strip() or not isinstance(record_uid,str) or not record_uid.strip():
            raise StorageError("branch_uid and record_uid are required")
        now = now_ts() if now is None else int(now)
        self.db.begin()
        try:
            if self.get_state_version(branch_uid) != expected_version:
                raise VersionConflict("branch state changed before author-only purge")
            rows = self.db.query("SELECT * FROM ledger WHERE branch_uid=? AND record_uid=?",
                                 (branch_uid,record_uid))
            if len(rows) != 1:
                raise StorageError("author-only Ledger record not found in branch")
            record = dict(rows[0])
            if record["visibility"] != "author_only" and record["epistemic_role"] != "author_knowledge":
                raise StorageError("physical purge is restricted to author-only Ledger records")
            if int(record["record_version"]) != expected_record_version:
                raise VersionConflict("Ledger record version changed before purge")
            blockers = self._author_only_purge_blockers(record, record_uid)
            if blockers:
                raise LedgerPurgeBlocked(blockers)
            cur = self.db.exec(
                "DELETE FROM ledger WHERE branch_uid=? AND record_uid=? AND record_version=?",
                (branch_uid,record_uid,expected_record_version))
            if cur.rowcount != 1:
                raise VersionConflict("Ledger record changed during physical purge")
            taint = self._record_summary_taint_in_transaction(
                branch_uid,expected_version,record_uid,str(record.get("content_hash") or ""),
                actor,reason,now)
            self.db.commit()
            return {"deleted":True,"record_uid":record_uid,"branch_uid":branch_uid,
                    "summary_taint":taint,"state_version":taint["taint_state_version"]}
        except Exception:
            self.db.rollback()
            raise
