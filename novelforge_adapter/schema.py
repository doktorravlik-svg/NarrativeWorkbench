"""SchemaMixin: extracted Adapter subsystem; behavior-preserving modularization."""
from .common import *

from .chapter_rollup_archive import ChapterRollupArchiveMixin

class SchemaMixin(ChapterRollupArchiveMixin):
    @staticmethod
    def _bootstrap_sql():
        """Return the canonical fresh-install SQL script, or raise StorageError.

        The SQL lives inside the installed package (novelforge_adapter/sql/)
        so a wheel install outside the source checkout is fully functional.
        A missing bootstrap file is a hard failure: never silently create a
        degenerate `meta`-only database and rely on migrations to finish it.
        """
        import importlib.resources
        try:
            resource = importlib.resources.files("novelforge_adapter").joinpath(
                "sql/novelforge_adapter.sql")
            if resource.is_file():
                return resource.read_text(encoding="utf-8")
        except (ModuleNotFoundError, FileNotFoundError, OSError):
            pass
        # Development fallback: the source-tree copy at the repo root.
        repo_copy = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "novelforge_adapter.sql")
        if os.path.exists(repo_copy):
            with open(repo_copy, encoding="utf-8") as fh:
                return fh.read()
        raise StorageError(
            "novelforge_adapter.sql bootstrap is missing from the installed "
            "package; refusing to create an incomplete database")

    def _ensure_schema(self):
        existing_tables = {r["name"] for r in self.db.query(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if not existing_tables:
            # Fresh install only. Existing databases must be changed exclusively by
            # explicit schema work; historical migrations are squashed into bootstrap.
            self.db.script(self._bootstrap_sql())
        # 1. Version gate first: reject old/foreign DBs before any runtime mutations.
        self._migrate(write_version=True)
        # 2. Ensure optional trigram FTS5 matches this SQLite build before verification.
        self._ensure_trigram_search()
        # 3. Full fail-closed structural & policy invariants on every startup.
        self._verify_structure()
        self._verify_rollup_archive()
        self._verify_source_policy_registry()
        self._verify_summary_taint_schema()
        self.db.exec("INSERT OR REPLACE INTO meta VALUES ('core_compat', ?)", (CORE_COMPAT,))
    @staticmethod
    def _ver_tuple(v):
        if not v:
            return ()
        parts = []
        for x in str(v).split("."):
            try:
                parts.append(int(x))
            except ValueError:
                parts.append(0)
        return tuple(parts)

    def _migrate(self, *, write_version=False, dry_run=False):
        """Strict 0.2.11 version gate (historical migrations squashed).

        Only fresh 0.2.11 databases are supported. Any missing/older/newer
        schema_version is rejected fail-closed so callers recreate the DB.
        write_version/dry_run are accepted for backward-compatible call sites.
        """
        rows = self.db.query("SELECT value FROM meta WHERE key='schema_version'")
        prev = rows[0]["value"] if rows else None
        if prev != SCHEMA_VERSION:
            raise StorageError(
                "unsupported schema version %r; expected %s (fresh install required)"
                % (prev, SCHEMA_VERSION))
        return False
    def _ensure_trigram_search(self):
        """Ensure optional FTS5 trigram index matches this SQLite build (idempotent).

        FTS5 trigram is an optimization, not a hard runtime dependency. SQLite
        builds without the tokenizer keep the established unicode61 index and
        record that capability explicitly. The derived table is created only when
        trigram is available; existing valid indexes are not rebuilt on every
        startup (triggers keep them in sync; _verify_trigram_search_index() is the
        fail-closed parity gate). A transition to an available trigram tokenizer
        backfills once so the verifier sees a complete index.
        """
        self.db.exec("SAVEPOINT nf_fts_trigram_probe")
        try:
            self.db.exec(
                "CREATE VIRTUAL TABLE temp.nf_fts5_trigram_probe "
                "USING fts5(value, tokenize='trigram')")
            self.db.exec("DROP TABLE temp.nf_fts5_trigram_probe")
            self.db.exec("RELEASE SAVEPOINT nf_fts_trigram_probe")
        except Exception as exc:
            message = str(exc).lower()
            self.db.exec("ROLLBACK TO SAVEPOINT nf_fts_trigram_probe")
            self.db.exec("RELEASE SAVEPOINT nf_fts_trigram_probe")
            if "no such tokenizer: trigram" not in message and "tokenizer" not in message:
                raise
            for kind in ("scene_draft", "chapter_draft", "freeform_draft", "scene_note", "ledger"):
                for suffix in ("_insert", "_update", "_delete"):
                    self.db.exec("DROP TRIGGER IF EXISTS trg_fts_trigram_" + kind + suffix)
            self.db.exec("DROP TABLE IF EXISTS fts_narrative_trigram")
            self.db.exec(
                "INSERT INTO meta(key,value) VALUES('search_trigram_mode','unicode61_fallback') "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value")
            return

        mode_rows = self.db.query("SELECT value FROM meta WHERE key='search_trigram_mode'")
        mode = mode_rows[0]["value"] if mode_rows else None
        has_table = bool(self.db.query(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='fts_narrative_trigram'"))
        # Backfill only when initializing/transitioning; normal startups keep the
        # existing index (triggers + verifier own steady-state correctness).
        needs_backfill = (not has_table) or (mode != "trigram")

        self.db.exec(
            "CREATE VIRTUAL TABLE IF NOT EXISTS fts_narrative_trigram USING fts5("
            "branch_uid UNINDEXED, source_kind UNINDEXED, source_uid UNINDEXED, "
            "parent_uid UNINDEXED, title, body, tokenize='trigram')")
        sources = (
            ("scene_draft", "writing_scene_drafts", "draft_uid", "scene_uid", "''", "content",
             "NEW.status='accepted'", "branch_uid,draft_uid,status,content,scene_uid"),
            ("chapter_draft", "writing_chapter_drafts", "draft_uid", "chapter_uid", "''", "content",
             "NEW.status='accepted'", "branch_uid,draft_uid,status,content,chapter_uid"),
            ("freeform_draft", "writing_freeform_drafts", "draft_uid", "document_uid", "''", "content",
             "NEW.status='accepted'", "branch_uid,draft_uid,status,content,document_uid"),
            ("scene_note", "writing_scene_notes", "note_uid", "scene_uid", "note_type", "content",
             "NEW.lifecycle_state='active'", "branch_uid,note_uid,lifecycle_state,content,note_type,scene_uid"),
            ("ledger", "ledger", "record_uid", "rec_type", "field_path", "now_value",
             "NEW.lifecycle_state='active' AND NEW.assertion_status='active'",
             "branch_uid,record_uid,lifecycle_state,assertion_status,now_value,rec_type,field_path"),
        )
        for kind, table, uid_col, parent_col, title_expr, body_expr, predicate, update_cols in sources:
            prefix = "trg_fts_trigram_" + kind
            title_expr = title_expr if title_expr == "''" else "NEW." + title_expr
            body_expr = "NEW." + body_expr
            for suffix in ("_insert", "_update", "_delete"):
                self.db.exec("DROP TRIGGER IF EXISTS " + prefix + suffix)
            insert_sql = (
                "CREATE TRIGGER IF NOT EXISTS " + prefix + "_insert "
                "AFTER INSERT ON " + table + " WHEN " + predicate + " BEGIN "
                "INSERT INTO fts_narrative_trigram(branch_uid,source_kind,source_uid,parent_uid,title,body) "
                "VALUES(NEW.branch_uid,'" + kind + "',NEW." + uid_col + ",NEW." + parent_col + ","
                + title_expr + "," + body_expr + "); END")
            update_sql = (
                "CREATE TRIGGER IF NOT EXISTS " + prefix + "_update "
                "AFTER UPDATE OF " + update_cols + " ON " + table + " BEGIN "
                "DELETE FROM fts_narrative_trigram WHERE branch_uid=OLD.branch_uid AND source_kind='" + kind + "' AND source_uid=OLD." + uid_col + "; "
                "INSERT INTO fts_narrative_trigram(branch_uid,source_kind,source_uid,parent_uid,title,body) "
                "SELECT NEW.branch_uid,'" + kind + "',NEW." + uid_col + ",NEW." + parent_col + ","
                + title_expr + "," + body_expr + " WHERE " + predicate + "; END")
            delete_sql = (
                "CREATE TRIGGER IF NOT EXISTS " + prefix + "_delete "
                "AFTER DELETE ON " + table + " BEGIN "
                "DELETE FROM fts_narrative_trigram WHERE branch_uid=OLD.branch_uid AND source_kind='" + kind + "' AND source_uid=OLD." + uid_col + "; END")
            self.db.exec(insert_sql)
            self.db.exec(update_sql)
            self.db.exec(delete_sql)

        if needs_backfill:
            self.db.exec("DELETE FROM fts_narrative_trigram")
            self.db.exec(
                "INSERT INTO fts_narrative_trigram "
                "(branch_uid,source_kind,source_uid,parent_uid,title,body) "
                "SELECT branch_uid,'scene_draft',draft_uid,scene_uid,'',content "
                "FROM writing_scene_drafts WHERE status='accepted'")
            self.db.exec(
                "INSERT INTO fts_narrative_trigram "
                "(branch_uid,source_kind,source_uid,parent_uid,title,body) "
                "SELECT branch_uid,'chapter_draft',draft_uid,chapter_uid,'',content "
                "FROM writing_chapter_drafts WHERE status='accepted'")
            self.db.exec(
                "INSERT INTO fts_narrative_trigram "
                "(branch_uid,source_kind,source_uid,parent_uid,title,body) "
                "SELECT branch_uid,'freeform_draft',draft_uid,document_uid,'',content "
                "FROM writing_freeform_drafts WHERE status='accepted'")
            self.db.exec(
                "INSERT INTO fts_narrative_trigram "
                "(branch_uid,source_kind,source_uid,parent_uid,title,body) "
                "SELECT branch_uid,'scene_note',note_uid,scene_uid,note_type,content "
                "FROM writing_scene_notes WHERE lifecycle_state='active'")
            self.db.exec(
                "INSERT INTO fts_narrative_trigram "
                "(branch_uid,source_kind,source_uid,parent_uid,title,body) "
                "SELECT branch_uid,'ledger',record_uid,rec_type,field_path,now_value "
                "FROM ledger WHERE lifecycle_state='active' AND assertion_status='active'")
        self.db.exec(
            "INSERT INTO meta(key,value) VALUES('search_trigram_mode','trigram') "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value")
    def _verify_source_policy_registry(self):
        rows = self.db.query("PRAGMA table_info(writing_source_policies)")
        expected = {'branch_uid','source_kind','source_uid','visibility','epistemic_role',
                    'known_by','policy_revision','changed_by','changed_at'} | ({'source_hash'} if self._ver_tuple(SCHEMA_VERSION) >= (0,2,6) else set())
        if {r['name'] for r in rows} != expected:
            raise StorageError("invalid 0.2.4 source policy registry columns")
        pk = {r['name']: r['pk'] for r in rows if r['pk']}
        if pk != {'branch_uid': 1, 'source_kind': 2, 'source_uid': 3}:
            raise StorageError("invalid 0.2.4 source policy identity")
        fk = self.db.query("PRAGMA foreign_key_list(writing_source_policies)")
        if not any(r['table']=='branches' and r['from']=='branch_uid' and r['to']=='branch_uid' for r in fk):
            raise StorageError("missing source policy branch foreign key")
        ddl=self.db.query("SELECT sql FROM sqlite_master WHERE type='table' AND name='writing_source_policies'")
        normalized="".join(str(ddl[0]["sql"] or "").lower().split()) if ddl else ""
        for kind in ("scene_beat","scene_outline","chapter_outline","scene_structure","character_arc"):
            if "'"+kind+"'" not in normalized: raise StorageError("source policy registry missing kind: "+kind)

    def _verify_event_actor_resolution_schema(self):
        expected_resolution = {"branch_uid","event_uid","actor_ref","resolved_entity_uid",
                               "event_digest","resolution_revision","changed_by","changed_at","reason"}
        expected_audit = {"audit_uid","branch_uid","event_uid","actor_ref","resolution_revision",
                          "resolved_entity_uid","event_digest","actor","reason","expected_version",
                          "resulting_version","created_at"}
        for table, expected in (("event_actor_resolutions", expected_resolution),
                                ("event_actor_resolution_audit", expected_audit)):
            actual = {r["name"] for r in self.db.query("PRAGMA table_info("+table+")")}
            if actual != expected:
                raise StorageError("invalid Event actor resolution schema: "+table)
        pk = {r["name"]:r["pk"] for r in self.db.query("PRAGMA table_info(event_actor_resolutions)") if r["pk"]}
        if pk != {"branch_uid":1,"event_uid":2,"actor_ref":3}:
            raise StorageError("invalid Event actor resolution identity")
        triggers = {r["name"] for r in self.db.query("SELECT name FROM sqlite_master WHERE type='trigger'")}
        if not {"trg_event_actor_resolution_audit_no_update",
                "trg_event_actor_resolution_audit_no_delete"}.issubset(triggers):
            raise StorageError("missing append-only Event actor resolution audit triggers")

    def _verify_book_lifecycle_and_scene_delete_schema(self):
        ddl = self.db.query("SELECT sql FROM sqlite_master WHERE type='table' AND name='writing_object_state'")
        normalized = "".join(str(ddl[0]["sql"] or "").lower().split()) if ddl else ""
        if "object_typein('book','chapter','scene')" not in normalized:
            raise StorageError("writing_object_state does not support book lifecycle")
        triggers = {r["name"]: str(r["sql"] or "") for r in self.db.query(
            "SELECT name,sql FROM sqlite_master WHERE type='trigger'")}
        for name in ("trg_writing_object_state_owner_insert", "trg_writing_object_state_owner_update"):
            if "writing_books" not in triggers.get(name, "") or "'book'" not in triggers.get(name, ""):
                raise StorageError("missing book ownership guard in " + name)
        expected = {"receipt_uid","branch_uid","scene_uid","idempotency_key","preview_digest",
                    "expected_version","resulting_version","actor","reason","deleted_counts","created_at"}
        actual = {r["name"] for r in self.db.query("PRAGMA table_info(scene_delete_receipts)")}
        if actual != expected:
            raise StorageError("invalid scene delete receipt schema")
        if not {"trg_scene_delete_receipts_no_update", "trg_scene_delete_receipts_no_delete"}.issubset(triggers):
            raise StorageError("missing append-only scene delete receipt triggers")

    def _verify_trigram_search_index(self):
        rows = self.db.query("SELECT value FROM meta WHERE key='search_trigram_mode'")
        if len(rows) != 1 or rows[0]["value"] not in ("trigram", "unicode61_fallback"):
            raise StorageError("invalid or missing FTS5 trigram capability marker")
        if rows[0]["value"] == "unicode61_fallback":
            return
        definitions = self.db.query(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='fts_narrative_trigram'")
        normalized = "".join(str(definitions[0]["sql"] or "").lower().split()) if definitions else ""
        if "usingfts5(" not in normalized or "tokenize='trigram'" not in normalized:
            raise StorageError("invalid FTS5 trigram table definition")
        expected = {
            "trg_fts_trigram_" + kind + suffix
            for kind in ("scene_draft", "chapter_draft", "freeform_draft", "scene_note", "ledger")
            for suffix in ("_insert", "_update", "_delete")}
        actual = {row["name"] for row in self.db.query(
            "SELECT name FROM sqlite_master WHERE type='trigger'")}
        if not expected.issubset(actual):
            raise StorageError("missing FTS5 trigram synchronization triggers")
        # Do not use the derivative unicode61 index as an authority here.
        # It can independently drift; the canonical comparison below detects
        # missing, extra, duplicate and changed trigram rows.
        if self._ver_tuple(SCHEMA_VERSION) >= (0,2,2):
            self.db.exec("INSERT INTO fts_narrative_trigram(fts_narrative_trigram) VALUES('integrity-check')")
            canonical = (
                "SELECT branch_uid,'scene_draft' AS source_kind,draft_uid AS source_uid,scene_uid AS parent_uid,'' AS title,content  AS body FROM writing_scene_drafts WHERE status='accepted'",
                "SELECT branch_uid,'chapter_draft' AS source_kind,draft_uid AS source_uid,chapter_uid AS parent_uid,'' AS title,content  AS body FROM writing_chapter_drafts WHERE status='accepted'",
                "SELECT branch_uid,'freeform_draft' AS source_kind,draft_uid AS source_uid,document_uid AS parent_uid,'' AS title,content  AS body FROM writing_freeform_drafts WHERE status='accepted'",
                "SELECT branch_uid,'scene_note' AS source_kind,note_uid AS source_uid,scene_uid AS parent_uid,note_type AS title,content  AS body FROM writing_scene_notes WHERE lifecycle_state='active'",
                "SELECT branch_uid,'ledger' AS source_kind,record_uid AS source_uid,rec_type AS parent_uid,field_path AS title,now_value  AS body FROM ledger WHERE lifecycle_state='active' AND assertion_status='active'",
            )
            cols = "branch_uid,source_kind,source_uid,parent_uid,title,body"
            expected_sql = " UNION ALL ".join(canonical)
            expected = self.db.query("SELECT " + cols + " FROM (" + expected_sql + ")")
            actual = self.db.query("SELECT " + cols + " FROM fts_narrative_trigram")
            def identity(rows):
                return [tuple(row[c] for c in cols.split(",")) for row in rows]
            from collections import Counter
            if Counter(identity(expected)) != Counter(identity(actual)):
                raise StorageError("FTS5 trigram canonical semantic parity failed")
    def _verify_scene_placements(self):
        """Verify the canonical 0.2.0 branch-local placement table and safeguards."""
        info = self.db.query("PRAGMA table_info(writing_scene_placements)")
        layout = [(row["name"],row["type"],row["notnull"],row["pk"]) for row in info]
        expected = [
            ("branch_uid","TEXT",1,1),("scene_uid","TEXT",1,2),
            ("chapter_uid","TEXT",1,0),("sort_key","TEXT",1,0),
            ("visibility_state","TEXT",1,0),("updated_at","INTEGER",1,0)]
        if layout != expected:
            raise StorageError("invalid writing_scene_placements column layout")
        definitions = self.db.query(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'")
        normalized = "".join(str(definitions[0]["sql"] or "").lower().split()) if definitions else ""
        for token in (
            "sort_keytextcollatebinarynotnull",
            "length(sort_key)between2and256",
            "sort_keynotglob'*[^0-9a-za-z]*'",
            "primarykey(branch_uid,scene_uid)",
            "unique(branch_uid,chapter_uid,sort_key)",
            "visibility_statein('active','inactive','archived','tombstoned')",
            "visibility_statetextnotnullcheck(",
            "updated_atintegernotnull",
        ):
            if token not in normalized:
                raise StorageError("non-canonical placement table DDL: missing " + token)
        fk_rows = self.db.query("PRAGMA foreign_key_list(writing_scene_placements)")
        actual_fks = {(row["from"],row["table"],row["to"],row["on_delete"])
                      for row in fk_rows}
        expected_fks = {
            ("branch_uid","branches","branch_uid","RESTRICT"),
            ("scene_uid","writing_scenes","scene_uid","RESTRICT"),
            ("chapter_uid","writing_chapters","chapter_uid","RESTRICT"),
        }
        if actual_fks != expected_fks or len(fk_rows) != 3:
            raise StorageError("invalid writing_scene_placements foreign keys")
        indexes = {row["name"] for row in self.db.query(
            "SELECT name FROM sqlite_master WHERE type='index'")}
        if "idx_writing_scene_placements_branch_chapter_order" not in indexes:
            raise StorageError("missing branch-local placement ordering index")
        unique_groups = []
        for row in self.db.query("PRAGMA index_list(writing_scene_placements)"):
            if row["unique"]:
                cols = tuple(info["name"] for info in self.db.query(
                    "PRAGMA index_info('" + row["name"].replace("'","''") + "')"))
                unique_groups.append(cols)
        if ("branch_uid","scene_uid") not in unique_groups or (
            "branch_uid","chapter_uid","sort_key") not in unique_groups:
            raise StorageError("missing placement primary/unique constraints")
        required_triggers = {
            "trg_writing_scene_placement_owner_insert",
            "trg_writing_scene_placement_owner_update",
            "trg_writing_scene_placement_identity_immutable",
            "trg_writing_scene_placement_state_ai",
            "trg_writing_scene_placement_state_au",
        }
        present_triggers = {row["name"] for row in self.db.query(
            "SELECT name FROM sqlite_master WHERE type='trigger'")}
        missing = required_triggers-present_triggers
        if missing:
            raise StorageError("missing placement triggers: " + ",".join(sorted(missing)))
        from .placement_backfill import verify_placements
        verify_placements(self.db)

    def _verify_structure(self):
        """Проверяет наличие всех таблиц и ключевых колонок. Бросает StorageError."""
        required_tables = {"meta","branches","messages","entities","events","ledger","cherry_pick_ledger_audit",
                           "record_deps","record_dep_audit","wal","quarantine","summaries","init_cards",
                           "scene_state","message_revisions","branch_snapshots",
                            "writing_projects","writing_series","writing_books","writing_arcs",
                            "writing_chapters","writing_scenes","writing_object_state","writing_scene_notes","writing_scene_beats",
                            "writing_scene_drafts","writing_chapter_drafts","writing_audit","writing_canon_proposals","writing_canon_proposal_audit","agent_reports",
                            "writing_freeform_documents","writing_freeform_drafts","writing_freeform_state","writing_freeform_audit",
                            "writing_character_arcs","memory_outbox",
                            "fts_narrative"}
        if self._ver_tuple(SCHEMA_VERSION) >= (0,2,0):
            required_tables.add("writing_scene_placements")
        if self._ver_tuple(SCHEMA_VERSION) >= (0,2,9):
            required_tables.update({"event_actor_resolutions", "event_actor_resolution_audit"})
        if self._ver_tuple(SCHEMA_VERSION) >= (0,2,1):
            self._verify_trigram_search_index()
        present = {r["name"] for r in self.db.query("SELECT name FROM sqlite_master WHERE type='table'")}
        missing = required_tables - present
        if missing:
            raise StorageError("missing tables: " + ",".join(sorted(missing)))
        required_cols = {
            "meta": {"key","value"},
            "branches": {"branch_uid","story_uid","chat_uid","parent_branch_uid","state_version"},
            "branch_snapshots": {"snapshot_uid","child_branch_uid","parent_branch_uid","parent_state_version",
                                 "payload","content_hash","created_at"},
            "messages": {"message_uid","branch_uid","current_revision","current_swipe_uid"},
            "message_revisions": {"message_uid","branch_uid","swipe_uid","revision","source_state_version",
                                  "content_hash","parsed_payload","lifecycle_state","created_at"},
            "entities": {"entity_uid","branch_uid","entity_type","normalized_name"},
            "events": {"event_uid","branch_uid","seq","actors","priority","content_hash",
                       "source_message_uid","source_swipe_uid","source_revision","source_state_version"},
            "ledger": {"record_uid","branch_uid","idempotency_key","rec_type","field_path",
                       "scope","known_by","links","visibility","epistemic_role","content_hash","record_version","source_message_uid",
                       "source_swipe_uid","source_revision","source_state_version"},
            "record_deps": {"parent_record_uid","child_record_uid"},
            "record_dep_audit": {"audit_uid","branch_uid","parent_record_uid","child_record_uid","action","expected_version","resulting_version","reason","created_at"},
            "cherry_pick_ledger_audit": {"audit_uid","source_branch_uid","target_branch_uid","source_record_uid","target_record_uid","source_component_hash","target_record_map","reason","created_at"},
            "wal": {"txid","seq","state","payload"},
            "quarantine": {"reason","payload","created_at"},
            "summaries": {"branch_uid","kind","last_event_id","content","source_message_uid",
                          "source_swipe_uid","source_revision","source_state_version","content_hash"},
            "init_cards": {"card_uid","branch_uid","card_type","entity_id","payload","source_message_uid",
                           "source_swipe_uid","source_revision","source_state_version"},
            "scene_state": {"scene_uid","branch_uid","message_uid","source_swipe_uid","source_revision",
                            "source_state_version","content_hash","payload","lifecycle_state"},
            "writing_object_state": {"branch_uid","object_type","object_uid","status","outline_text","accepted_draft_uid","metadata","content_hash","lifecycle_state","updated_at"},
            "writing_scene_notes": {"note_uid","branch_uid","scene_uid","note_type","content","order_index","lifecycle_state","created_at","updated_at"},
            "writing_scene_beats": {"beat_uid","branch_uid","scene_uid","beat_order","beat_type","content","is_optional","status","lifecycle_state","created_at","updated_at"},
            "writing_scene_drafts": {"draft_uid","branch_uid","scene_uid","version_no","content","content_hash","status","source_type","parent_draft_uid","created_at","accepted_at"},
            "writing_chapter_drafts": {"draft_uid","branch_uid","chapter_uid","version_no","content","content_hash","status","source_type","parent_draft_uid","created_at","accepted_at"},
            "writing_audit": {"audit_uid","branch_uid","object_type","object_uid","draft_uid","action","before_hash","after_hash","reason","actor","is_baseline","created_at"},
            "writing_canon_proposals": {"proposal_uid","branch_uid","target_type","target_uid","source_draft_uid","source_hash","proposed_record","rationale","status","created_by","created_at","reviewed_by","review_reason","reviewed_at","applied_record_uid","applied_at"},
            "writing_canon_proposal_audit": {"audit_uid","proposal_uid","branch_uid","action","actor","reason","created_at"},
            "agent_reports": {"report_uid","branch_uid","role_id","provider","model","request_uid","branch_state_version","target_type","target_uid","source_draft_uid","source_version_no","source_content_hash","prompt_text","prompt_hash","context_source_refs","context_stats","report_text","report_hash","created_at"},
            "writing_freeform_documents": {"document_uid","story_uid","title","metadata","created_at","updated_at"},
            "writing_freeform_drafts": {"draft_uid","branch_uid","document_uid","version_no","content","content_hash","status","source_type","source_message_uid","source_swipe_uid","source_revision","parent_draft_uid","reason","metadata","created_at","accepted_at"},
            "writing_freeform_state": {"branch_uid","document_uid","status","accepted_draft_uid","metadata","updated_at"},
            "writing_freeform_audit": {"audit_uid","branch_uid","document_uid","draft_uid","action","before_hash","after_hash","reason","actor","source_message_uid","source_swipe_uid","source_revision","is_baseline","created_at"},
            "writing_character_arcs": {"branch_uid","character_uid","ghost","lie","truth","want","need","scope","provenance","version","lifecycle_state","created_at","updated_at"},
            "memory_summaries": {"summary_uid","branch_uid","target_type","target_uid","summary_kind","source_draft_uid","source_content_hash","source_state_version","generator_version","profile_version","summary_text","status","created_at","updated_at"},
            "memory_summary_lineage": {"parent_summary_uid","child_summary_uid","created_at"},
            "memory_outbox": {"provider_id","provider_type","model_id","config_fingerprint","provider_config_version","pin_policy","task_uid","replay_of_task_uid","replay_actor","branch_uid","source_message_uid","source_swipe_uid","source_revision","source_content_hash","source_state_version","task_type","task_schema_version","result_schema_version","target_type","target_uid","source_draft_uid","source_draft_hash","profile_id","profile_version","idempotency_key","input_payload","input_hash","status","attempts","max_attempts","available_at","lease_token","lease_expires_at","hard_deadline_at","heartbeat_at","result_payload","result_hash","last_error","quarantine_reason","created_at","updated_at","completed_at","cancelled_at"},
        }
        for table, need in required_cols.items():
            have = {r["name"] for r in self.db.query("PRAGMA table_info(%s)" % table)}
            miss = need - have
            if miss:
                raise StorageError("table %s missing cols: %s" % (table, ",".join(sorted(miss))))
        if self._ver_tuple(SCHEMA_VERSION) >= (0,2,9):
            audit_cols = {r["name"] for r in self.db.query("PRAGMA table_info(writing_source_policy_audit)")}
            if "reason" not in audit_cols:
                raise StorageError("missing writing_source_policy_audit.reason column")
            self._verify_event_actor_resolution_schema()
        if self._ver_tuple(SCHEMA_VERSION) >= (0,2,10):
            self._verify_book_lifecycle_and_scene_delete_schema()
        if self._ver_tuple(SCHEMA_VERSION) >= (0,2,3):
            invalid_policy = self.db.query(
                "SELECT COUNT(*) AS n FROM ledger WHERE "
                "visibility NOT IN ('character','author_only') OR "
                "epistemic_role NOT IN ('unspecified','world_fact','character_belief','rumor','author_knowledge') OR "
                "((visibility='author_only') <> (epistemic_role='author_knowledge'))")
            if invalid_policy and invalid_policy[0]["n"]:
                raise StorageError("invalid Ledger visibility/epistemic_role pairing")
        required_indexes = {"idx_cherry_pick_ledger_audit_target","idx_message_revisions_branch","idx_events_source","idx_ledger_source",
                            "idx_init_source","idx_summaries_source","idx_scene_source","idx_branch_snapshots_parent",
                             "idx_writing_series_project_order","idx_writing_books_series_order",
                             "idx_writing_books_standalone_order","idx_writing_arcs_book_order",
                             "idx_writing_chapters_book_order","idx_writing_chapters_book_number",
                             "idx_writing_scenes_chapter_order","idx_writing_scenes_chapter_number",
                             "idx_writing_books_project","idx_writing_arcs_book",
                             "idx_writing_chapters_book","idx_writing_scenes_chapter",
                             "idx_writing_notes_scene_order","idx_writing_notes_branch_scene",
                             "idx_writing_beats_scene_order","idx_writing_beats_branch_scene","idx_writing_object_state_lookup",
                            "idx_scene_drafts_version","idx_scene_drafts_branch_object","idx_chapter_drafts_version",
                            "idx_chapter_drafts_branch_object","idx_writing_audit_branch_object","idx_canon_proposals_branch_status","idx_canon_proposals_source",
                             "idx_agent_reports_branch_created","idx_agent_reports_branch_role_created",
                            "idx_writing_character_arcs_branch",
                             "idx_entities_branch_name","idx_ledger_branch_entity_lifecycle",
                             "idx_ledger_branch_event_lifecycle","idx_init_branch_entity_lifecycle",
                             "idx_record_deps_child_parent","idx_memory_summaries_lookup","idx_memory_summary_lineage_child","idx_memory_outbox_claim","idx_memory_outbox_lease","idx_memory_outbox_source","idx_memory_outbox_branch_status","idx_memory_outbox_replay"}
        indexes = {r["name"] for r in self.db.query("SELECT name FROM sqlite_master WHERE type='index'")}
        missing_indexes = required_indexes - indexes
        if missing_indexes:
            raise StorageError("missing indexes: " + ",".join(sorted(missing_indexes)))
        required_triggers = {"trg_writing_object_state_owner_insert","trg_writing_object_state_owner_update",
                             "trg_writing_scene_notes_owner_insert","trg_writing_scene_notes_owner_update",
                             "trg_writing_scene_beats_owner_insert","trg_writing_scene_beats_owner_update",
                             "trg_wos_state_ai","trg_wos_state_au","trg_wos_state_ad","trg_wsn_state_ai","trg_wsn_state_au","trg_wsn_state_ad","trg_wsb_state_ai","trg_wsb_state_au","trg_wsb_state_ad",
                             "trg_scene_draft_owner_insert","trg_chapter_draft_owner_insert",
                             "trg_scene_draft_immutable","trg_chapter_draft_immutable",
                             "trg_scene_draft_no_delete","trg_chapter_draft_no_delete",
                             "trg_writing_accept_scene_insert","trg_writing_accept_chapter_insert",
                             "trg_writing_accept_scene_update","trg_writing_accept_chapter_update",
                             "trg_writing_audit_owner_insert","trg_scene_draft_status_transition","trg_chapter_draft_status_transition",
                             "trg_writing_audit_immutable_update",
                             "trg_writing_audit_immutable_delete","trg_agent_reports_immutable_update","trg_agent_reports_immutable_delete","trg_canon_proposal_immutable","trg_canon_proposal_status","trg_canon_proposal_no_delete","trg_canon_proposal_audit_immutable_update","trg_canon_proposal_audit_immutable_delete",
                             "trg_freeform_draft_owner_insert","trg_freeform_state_owner_insert","trg_freeform_draft_immutable",
                             "trg_freeform_audit_immutable_update","trg_freeform_audit_immutable_delete",
                             "trg_freeform_draft_no_delete","trg_freeform_draft_status_transition",
                             "trg_record_dep_audit_immutable_update","trg_record_dep_audit_immutable_delete",
                             "trg_writing_accept_freeform_insert","trg_writing_accept_freeform_update",
                             "trg_fts_scene_draft_insert","trg_fts_scene_draft_update",
                             "trg_fts_chapter_draft_insert","trg_fts_chapter_draft_update",
                             "trg_fts_freeform_draft_insert","trg_fts_freeform_draft_update",
                             "trg_fts_scene_note_insert","trg_fts_scene_note_update",
                             "trg_fts_ledger_insert","trg_fts_ledger_update",
                             "trg_fts_scene_draft_delete","trg_fts_chapter_draft_delete",
                             "trg_fts_freeform_draft_delete","trg_fts_scene_note_delete","trg_fts_ledger_delete",
                             "trg_memory_outbox_source_owner_insert","trg_memory_outbox_identity_immutable","trg_memory_outbox_status_transition","trg_memory_outbox_terminal_immutable"}
        triggers = {r["name"] for r in self.db.query("SELECT name FROM sqlite_master WHERE type='trigger'")}
        if required_triggers - triggers:
            raise StorageError("missing writing ownership triggers: " + ",".join(sorted(required_triggers - triggers)))
        if self._ver_tuple(SCHEMA_VERSION) >= (0,2,0):
            self._verify_scene_placements()
        fk_errors = self.db.query("PRAGMA foreign_key_check")
        if fk_errors:
            raise StorageError("foreign_key_check failed: %d violation(s)" % len(fk_errors))


    def _verify_summary_taint_schema(self):
        expected_state = {"branch_uid","generation","active","taint_state_version","tainted_at",
                          "cleared_at","cleared_by","clear_reason","updated_at"}
        expected_audit = {"audit_uid","branch_uid","generation","action","source_record_uid",
                          "source_content_hash","actor","reason","expected_state_version",
                          "resulting_state_version","created_at"}
        for table, expected in (("branch_summary_taint", expected_state),
                                ("branch_summary_taint_audit", expected_audit)):
            actual = {r["name"] for r in self.db.query("PRAGMA table_info("+table+")")}
            if actual != expected:
                raise StorageError("invalid Summary taint schema: "+table)
        pk = {r["name"]:r["pk"] for r in self.db.query("PRAGMA table_info(branch_summary_taint)") if r["pk"]}
        if pk != {"branch_uid":1}:
            raise StorageError("invalid Summary taint branch identity")
        triggers = {r["name"] for r in self.db.query("SELECT name FROM sqlite_master WHERE type='trigger'")}
        if not {"trg_summary_taint_audit_no_update","trg_summary_taint_audit_no_delete"}.issubset(triggers):
            raise StorageError("missing append-only Summary taint audit triggers")
