"""Narrative/entity/graph analytics methods (extracted from analytics.py)."""
from .common import *
from .morphology import split_narrative_sentences, stem_narrative_token, tokenize_narrative


class AnalyticsNarrativeMixin:
    def get_entity_state_at_event(self, branch_uid, entity_id, max_seq,
                                  pov_char=None, participants=None):
        """Reconstruct latest field values for an entity up to a given event seq.

        When ``pov_char`` is given, secret/knowledge/clue fields the POV does not
        know are dropped (KnowledgeAccessController), so this is safe for agents.
        """
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if not isinstance(entity_id, str) or not entity_id.strip():
            raise StorageError("entity_id is required")
        if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
            raise StorageError("unknown branch")
        if isinstance(max_seq, bool) or not isinstance(max_seq, int) or max_seq < 0:
            raise StorageError("max_seq must be a non-negative integer")
        # Match the idempotency-key segment exactly. instr() is case-sensitive
        # and treats %, _ and backslashes literally (unlike SQL LIKE).
        rows = self.db.query(
            "SELECT l.rec_type,l.field_path,l.now_value,l.ref_event_uid,l.known_by,e.seq AS event_seq "
            "FROM ledger l JOIN events e ON e.event_uid=l.ref_event_uid "
            "WHERE l.branch_uid=? AND (l.entity_uid=? OR instr(l.idempotency_key, ':' || ? || '|')>0) "
            "AND e.seq<=? AND l.lifecycle_state='active' AND l.assertion_status='active' "
            "ORDER BY e.seq DESC,l.record_version DESC",
            (branch_uid, entity_id, entity_id, max_seq))
        state = {}
        for row in rows:
            if row["rec_type"] in ("secret", "knowledge", "clue") and not self._acl_allows_record(dict(row), pov_char, participants):
                continue
            key = (row["rec_type"], row["field_path"])
            if key not in state:
                state[key] = {"rec_type": row["rec_type"], "field": row["field_path"],
                              "value": row["now_value"], "at_seq": row["event_seq"]}
        return {"entity_id": entity_id, "max_seq": max_seq, "fields": list(state.values())}

    def audit_narrative_threads(self, branch_uid, max_seq=None, pov_char=None, participants=None):
        """Report unpaid Chekhov's guns: active promise/thread/seed with no dependents.

        When ``pov_char`` is given, ACL applies to any secret-classified rows.
        """
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
            raise StorageError("unknown branch")
        if max_seq is not None and (isinstance(max_seq, bool) or not isinstance(max_seq, int) or max_seq < 0):
            raise StorageError("max_seq must be a non-negative integer")
        params = [branch_uid]
        seq_filter = ""
        if max_seq is not None:
            seq_filter = " AND e.seq<=?"
            params.append(max_seq)
        rows = self.db.query(
            "SELECT l.record_uid,l.rec_type,l.field_path,l.now_value,l.known_by,e.seq AS seq, "
            "(SELECT COUNT(*) FROM record_deps d "
            "JOIN ledger child ON child.record_uid=d.child_record_uid "
            "WHERE d.parent_record_uid=l.record_uid AND child.branch_uid=l.branch_uid "
            "AND child.lifecycle_state='active' AND child.assertion_status='active') AS deps "
            "FROM ledger l JOIN events e ON e.event_uid=l.ref_event_uid "
            "WHERE l.branch_uid=? AND l.rec_type IN ('promise','thread','seed') "
            "AND l.lifecycle_state='active' AND l.assertion_status='active'" + seq_filter +
            " ORDER BY e.seq", tuple(params))
        unpaid = []
        for row in rows:
            if row["rec_type"] in ("secret", "knowledge", "clue") and not self._acl_allows_record(dict(row), pov_char, participants):
                continue
            if row["deps"] == 0:
                unpaid.append(dict(row))
        return {"branch_uid": branch_uid, "total": len(rows), "unpaid": unpaid}

    # Phase 8.3 Plot Grid: one read-only aggregate over existing projections
    # (hierarchy + accepted-text stats + Event Linking +
    # audit_narrative_threads). The Chekhov-gun tracker is deterministic:
    # an established event (``establishes_events``) or a planted/hinted
    # ``[TRACKER_UPDATE] type:foreshadowing`` record in accepted text whose
    # event/id is never required (``requires_events``) or paid off in a
    # LATER scene of the branch (book -> chapter -> scene order). No LLM,
    # no writes — badges/list only; ``parse_update_block`` values are read
    # straight from accepted Candidate text, never re-validated here.

    _FORESHADOW_PLANTED = ("planted", "hinted")
    _FORESHADOW_PAID = ("paid_off", "paid", "redeemed", "resolved")

    def _tracker_foreshadows(self, content):
        rows = []
        for m in re.finditer(r"\[TRACKER_UPDATE\](.*?)\[/TRACKER_UPDATE\]", content or "", re.DOTALL):
            try:
                records = parse_update_block(m.group(1))
            except Exception:
                continue
            for rec in records:
                rtype = str(rec.get("type") or "").strip().lower()
                status = str(rec.get("status") or "").strip().lower()
                if rtype not in ("foreshadowing", "foreshadow"):
                    continue
                rows.append({
                    "id": (rec.get("id") or rec.get("field") or "").strip(),
                    "status": status,
                    "ref": (rec.get("ref") or "").strip(),
                    "cause": (rec.get("cause") or "").strip(),
                })
        return rows

    def get_plot_grid(self, branch_uid):
        """Branch Plot Grid payload (read-only, Phase 8.3).

        Returns the branch manuscript axis (books/arcs/chapters/scenes in
        hierarchy order, tombstoned-in-branch scenes excluded), per-chapter
        accepted volume for the Story Shape sparkline (empty chapters keep
        an honest zero), every explicit Event Linking declaration, the
        unpaid promise/thread/seed audit, and deterministic hanging
        Chekhov guns (see class notes above). Never mutates anything.
        """
        if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
            raise StorageError("unknown branch")
        hierarchy = self.get_writing_hierarchy(branch_uid)
        books = hierarchy.get("books") or []
        arcs = hierarchy.get("arcs") or []
        chapters = hierarchy.get("chapters") or []
        scenes = hierarchy.get("scenes") or []
        arc_by_uid = {a.get("arc_uid"): a for a in arcs}
        book_by_uid = {b.get("book_uid"): b for b in books}
        chapter_by_uid = {c.get("chapter_uid"): c for c in chapters}

        stats = self.get_branch_manuscript_stats(branch_uid)
        stat_by_chapter = {c["chapter_uid"]: c for c in stats.get("chapters") or []}
        scene_by_chapter = {}
        for s in scenes:
            scene_by_chapter.setdefault(s.get("chapter_uid"), []).append(s)

        def _num(value):
            return value if isinstance(value, int) and not isinstance(value, bool) else 0

        book_shape = []
        for ch in chapters:
            st = stat_by_chapter.get(ch.get("chapter_uid")) or {}
            book_shape.append({
                "chapter_uid": ch.get("chapter_uid"),
                "chapter_title": ch.get("title") or "",
                "chapter_number": ch.get("chapter_number"),
                "book_uid": ch.get("book_uid"),
                "book_title": (book_by_uid.get(ch.get("book_uid")) or {}).get("title") or "",
                "arc_uid": ch.get("arc_uid"),
                "arc_title": (arc_by_uid.get(ch.get("arc_uid")) or {}).get("title") or "",
                "words": _num(st.get("words")),
                "sentences": _num(st.get("sentences")),
                "scene_count": len(scene_by_chapter.get(ch.get("chapter_uid"), [])),
                "accepted_scenes": _num(st.get("accepted_scenes")),
            })

        events = self.get_event_link_timeline(branch_uid)
        links = events.get("links") or []

        # Scene declaration order across the branch (book/chapter/scene),
        # the order Event Linking/dedup already projects in.
        ordered_scenes = []
        for ch in chapters:
            for s in scene_by_chapter.get(ch.get("chapter_uid"), []):
                ordered_scenes.append(s)
        declared = {}
        for idx, s in enumerate(ordered_scenes):
            declared[s.get("scene_uid")] = idx

        requires_at = {}
        for link in links:
            if link.get("link_type") == "requires_events" and link.get("event_id"):
                requires_at.setdefault(link["event_id"], []).append(
                    declared.get(link.get("scene_uid"), -1))

        hanging = []
        seen_established = set()
        for link in links:
            if link.get("link_type") != "establishes_events":
                continue
            event_id = link.get("event_id")
            scene_uid = link.get("scene_uid")
            if not event_id or not scene_uid or event_id in seen_established:
                continue
            seen_established.add(event_id)
            origin = declared.get(scene_uid, -1)
            if not any(pos > origin for pos in requires_at.get(event_id, [])):
                hanging.append({
                    "kind": "event",
                    "event_id": event_id,
                    "scene_uid": scene_uid,
                    "scene_title": link.get("scene_title") or "",
                    "chapter_uid": link.get("chapter_uid"),
                    "chapter_title": link.get("chapter_title") or "",
                    "detail": link.get("story_time") or "",
                })

        # Tracker guns: planted/hinted foreshadowing in ACCEPTED text with
        # no later paid_off record (same id) and no later requires_events
        # matching its ref/event id.
        paid_at = {}
        planted = []
        for idx, s in enumerate(ordered_scenes):
            content = self._accepted_draft(branch_uid, "scene", s.get("scene_uid")) or ""
            if "[TRACKER_UPDATE]" not in content:
                continue
            for rec in self._tracker_foreshadows(content):
                key = rec["id"] or rec["ref"]
                if not key:
                    continue
                if rec["status"] in self._FORESHADOW_PAID:
                    paid_at.setdefault(key, []).append(idx)
                elif rec["status"] in self._FORESHADOW_PLANTED:
                    planted.append((idx, key, rec, s))
        for idx, key, rec, scene in planted:
            if any(pos > idx for pos in paid_at.get(key, [])):
                continue
            ref = rec.get("ref") or ""
            if ref and any(pos > idx for pos in requires_at.get(ref, [])):
                continue
            ch = chapter_by_uid.get(scene.get("chapter_uid")) or {}
            hanging.append({
                "kind": "tracker",
                "event_id": key,
                "status": rec.get("status") or "",
                "scene_uid": scene.get("scene_uid"),
                "scene_title": scene.get("title") or "",
                "chapter_uid": scene.get("chapter_uid"),
                "chapter_title": ch.get("title") or "",
                "detail": rec.get("cause") or "",
            })
        hanging.sort(key=lambda g: (declared.get(g.get("scene_uid"), 1 << 30), g.get("event_id") or ""))

        threads = self.audit_narrative_threads(branch_uid)
        unpaid_threads = [{
            "record_uid": t.get("record_uid"),
            "rec_type": t.get("rec_type"),
            "field_path": t.get("field_path"),
            "now_value": t.get("now_value"),
        } for t in threads.get("unpaid") or []]

        characters = sorted({c for c in (
            [l.get("character_uid") for l in links] +
            [s.get("pov_uid") for s in ordered_scenes]
        ) if isinstance(c, str) and c.strip()})
        name_map = self._compile_name_map(branch_uid)
        character_labels = {uid: name_map.get(uid, uid) for uid in characters}
        return {
            "branch_uid": branch_uid,
            "scope": "explicit_declarations_and_accepted_text_only",
            "natural_language_inference": False,
            "read_only": True,
            "hierarchy": {
                "project": hierarchy.get("project"),
                "books": books, "arcs": arcs,
                "chapters": chapters, "scenes": scenes,
            },
            "book_shape": book_shape,
            "links": links,
            "link_count": events.get("link_count", len(links)),
            "metadata_issues": events.get("metadata_issues") or [],
            "hanging_guns": hanging,
            "unpaid_threads": unpaid_threads,
            "unpaid_thread_count": len(unpaid_threads),
            "characters": characters,
            "character_labels": character_labels,
        }

    def find_repeated_phrases(self, branch_uid, object_type, object_uid, min_stem_len=4, *,
                              audience="editor", pov_char=None):
        """Detect adjacent-sentence tautology via shared stems (line_editor aid)."""
        row = self._audience_accepted_draft(branch_uid, object_type, object_uid,
                                            audience, pov_char)
        content = (row["content"] if row else None) or ""
        sentences = split_narrative_sentences(content)
        stems = []
        for s in sentences:
            st = {stem_narrative_token(t) for t in tokenize_narrative(s)}
            st = {x for x in st if isinstance(x, str) and len(x) >= min_stem_len}
            stems.append(st)
        repeats = []
        for i in range(1, len(stems)):
            shared = stems[i] & stems[i - 1]
            if shared:
                repeats.append({"sentence_index": i, "shared_stems": sorted(shared),
                                "previous": sentences[i - 1], "current": sentences[i]})
        return {"branch_uid": branch_uid, "repeat_count": len(repeats), "repeats": repeats}

    # Phase 8.5 Knowledge Graph: deterministic, branch-scoped, read-only
    # projection of the Ledger knowledge edges. Nodes are characters (the
    # only entities that can know something); edges come from active
    # secret/knowledge/clue records and point from every ``known_by``
    # character to the record's owning character (parsed from the
    # idempotency key) when that owner is known. The three-axis ACL is
    # applied with ``can_inject``/``can_narrate`` when a ``pov_char`` is
    # given, mirroring get_entity_state_at_event(). No LLM, no writes.

    _KNOWLEDGE_TYPES = ("secret", "knowledge", "clue")

    def get_knowledge_graph(self, branch_uid, pov_char=None, participants=None, max_seq=None):
        """Character knowledge graph for the branch (read-only, Phase 8.5).

        Returns nodes (active character entities plus every character named
        by a surviving ``known_by`` edge) and deduplicated edges
        ``{from, to, rec_type, record_uid}``. Secrets the POV does not know
        are dropped entirely when ``pov_char`` is given (fail-closed), so a
        limited-POV viewer never sees the record, its owner, or its edges.
        """
        if not isinstance(branch_uid, str) or not branch_uid.strip():
            raise StorageError("branch_uid is required")
        if max_seq is not None and (isinstance(max_seq, bool) or not isinstance(max_seq, int) or max_seq < 0):
            raise StorageError("max_seq must be a non-negative integer or null")
        if not self.db.query("SELECT 1 FROM branches WHERE branch_uid=?", (branch_uid,)):
            raise StorageError("unknown branch " + branch_uid)
        names = self._compile_name_map(branch_uid)
        nodes = {}
        edges = {}

        def _ensure_node(entity_id):
            node = nodes.get(entity_id)
            if node is None:
                label = names.get(entity_id) or entity_id
                node = {
                    "id": entity_id,
                    "label": label,
                    "kind": "character",
                }
                nodes[entity_id] = node
            return node

        # Active character entities (names proven by ledger rows / init
        # cards / continuity index) always appear even without edges.
        for row in self.db.query(
                "SELECT l.entity_uid,l.idempotency_key FROM ledger l "
                "LEFT JOIN events e ON e.event_uid=l.ref_event_uid "
                "WHERE l.branch_uid=? AND l.rec_type='character' "
                "AND l.lifecycle_state='active' AND l.assertion_status='active' "
                "AND (? IS NULL OR e.seq<=?)",
                (branch_uid, max_seq, max_seq)):
            parsed = parse_ledger_entity_id(row["idempotency_key"])
            ident = parsed.strip() if parsed is not None else ""
            ident = ident or (row["entity_uid"] or "").strip()
            if ident:
                _ensure_node(ident)

        rows = self.db.query(
            "SELECT l.record_uid,l.rec_type,l.field_path,l.entity_uid,"
            "l.idempotency_key,l.known_by,l.now_value,l.ref_event_uid,"
            "e.actors AS event_actors FROM ledger l "
            "LEFT JOIN events e ON e.event_uid=l.ref_event_uid "
            "WHERE l.branch_uid=? AND l.rec_type IN ('secret','knowledge','clue') "
            "AND l.lifecycle_state='active' AND l.assertion_status='active' "
            "AND (? IS NULL OR e.seq<=?) "
            "ORDER BY l.record_version DESC", (branch_uid, max_seq, max_seq))
        for row in rows:
            rec = dict(row)
            if not self._acl_allows_record(rec, pov_char, participants):
                continue
            # Owner resolution: explicit entity_uid wins; otherwise the
            # record's authoring event actor (events.actors[0]) — the
            # idempotency key only carries the record id (vault_code),
            # which is not a character. Key parsing stays as last resort.
            owner = (row["entity_uid"] or "").strip()
            if not owner:
                actors = parse_known(row["event_actors"])
                if actors:
                    owner = actors[0].strip()
            if not owner:
                parsed = parse_ledger_entity_id(row["idempotency_key"])
                if parsed is not None:
                    owner = parsed.strip()
            knowers = parse_known(row["known_by"])
            for knower in knowers:
                if not knower or knower == owner:
                    continue
                _ensure_node(knower)
                if owner:
                    _ensure_node(owner)
                key = (knower, owner, row["rec_type"], row["record_uid"])
                if key not in edges:
                    edges[key] = {
                        "from": knower,
                        "to": owner,
                        "rec_type": row["rec_type"],
                        "record_uid": row["record_uid"],
                    }
            if owner:
                _ensure_node(owner)
        node_list = sorted(nodes.values(), key=lambda n: n["id"])
        edge_list = sorted(
            edges.values(),
            key=lambda e: (e["from"], e["to"], e["rec_type"], e["record_uid"] or ""))
        return {
            "branch_uid": branch_uid,
            "pov_char": pov_char,
            "scope": "active_ledger_knowledge_records_only",
            "read_only": True,
            "nodes": node_list,
            "node_count": len(node_list),
            "edges": edge_list,
            "edge_count": len(edge_list),
            "hidden_by_pov": pov_char is not None,
        }