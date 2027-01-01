"""Ledger dependency/cross-domain impact preview methods (extracted from ledger.py)."""
from .common import *
from .event_actor_resolutions import event_actor_source_digest


class LedgerImpactPreviewMixin:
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

