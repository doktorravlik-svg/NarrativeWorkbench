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
            # Fresh install only. Existing databases must be changed exclusively by migrations.
            # A missing bootstrap file fails loud instead of leaving a bare `meta` table.
            self.db.script(self._bootstrap_sql())
        # Existing DBs are never pre-mutated by the latest schema script; migrations own DDL.
        migrated = self._migrate(write_version=True)
        if not migrated:
            # An already-current database still receives full fail-closed checks.
            self._verify_structure()
            self._verify_rollup_archive()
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
        """Настоящий контроль версий: упорядоченная последовательность миграций
        (prev -> ... -> SCHEMA_VERSION), только вперёд; метка версии обновляется
        ТОЛЬКО после успешного завершения всех шагов."""
        rows = self.db.query("SELECT value FROM meta WHERE key='schema_version'")
        prev = rows[0]["value"] if rows else None
        if prev == SCHEMA_VERSION:
            return False
        if prev is not None and self._ver_tuple(prev) > self._ver_tuple(SCHEMA_VERSION):
            raise StorageError("downgrade forbidden: db %s > code %s" % (prev, SCHEMA_VERSION))
        # One transaction covers every migration and structural verification.
        # The schema version marker is written inside this transaction after verification.
        self.db.begin()
        try:
            # Re-read under BEGIN IMMEDIATE: another connection may have
            # completed the upgrade while this connection waited for the lock.
            rows = self.db.query("SELECT value FROM meta WHERE key='schema_version'")
            prev = rows[0]["value"] if rows else None
            if prev == SCHEMA_VERSION:
                self._verify_structure()
                self._verify_rollup_archive()
                self._verify_source_policy_registry()
                self._verify_summary_taint_schema()
                self.db.rollback()
                return False
            if prev is not None and self._ver_tuple(prev) > self._ver_tuple(SCHEMA_VERSION):
                raise StorageError("downgrade forbidden: db %s > code %s" % (prev, SCHEMA_VERSION))
            steps = [
                ("0.1.2", self._mig_012),
                ("0.1.3", self._mig_013),
                ("0.1.4", self._mig_014),
                ("0.1.5", self._mig_015),
                ("0.1.6", self._mig_016),
                ("0.1.7", self._mig_017),
                ("0.1.8", self._mig_018),
                ("0.1.9", self._mig_019),
                ("0.1.10", self._mig_0110),
                ("0.1.11", self._mig_0111),
                ("0.1.12", self._mig_0112),
                ("0.1.13", self._mig_0113),
                ("0.1.14", self._mig_0114),
                ("0.1.15", self._mig_0115),
                ("0.1.16", self._mig_0116),
                ("0.1.17", self._mig_0117),
                ("0.1.18", self._mig_0118),
                ("0.1.19", self._mig_0119),
                ("0.1.20", self._mig_0120),
                ("0.1.21", self._mig_0121),
                ("0.1.22", self._mig_0122),
                ("0.1.23", self._mig_0123),
                ("0.1.24", self._mig_0124),
                ("0.1.25", self._mig_0125),
                ("0.1.26", self._mig_0126),
                ("0.1.27", self._mig_0127),
                ("0.1.28", self._mig_0128),
                ("0.2.0", self._mig_020),
                ("0.2.1", self._mig_021),
                ("0.2.2", self._mig_022),
                ("0.2.3", self._mig_023),
                ("0.2.4", self._mig_024),
                ("0.2.5", self._mig_025),
                ("0.2.6", self._mig_026),
                ("0.2.7", self._mig_027),
                ("0.2.8", self._mig_028),
                ("0.2.9", self._mig_029),
                ("0.2.10", self._mig_0210),
                ("0.2.11", self._mig_0211),
            ]
            for ver, fn in steps:
                if prev is None or self._ver_tuple(prev) < self._ver_tuple(ver):
                    fn()
            cols = [r["name"] for r in self.db.query("PRAGMA table_info(ledger)")]
            if "links" not in cols:
                raise StorageError("migration failed: ledger.links missing")
            self._verify_structure()
            self._verify_rollup_archive()
            self._verify_source_policy_registry()
            self._verify_summary_taint_schema()
            # _ensure_schema owns version finalization; direct migration calls
            # retain the historical marker-ownership contract.
            if write_version:
                self.db.exec("INSERT OR REPLACE INTO meta VALUES ('schema_version', ?)", (SCHEMA_VERSION,))
            if dry_run:
                self.db.rollback()
            else:
                self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        return True
        # Точка расширения для 0.1.5+: новый шаг добавляется в steps.

    def _mig_021(self):
        """Optional FTS5 trigram index for CJK substring search (0.2.1).

        FTS5 trigram is an optimization, not a hard runtime dependency. SQLite
        builds without the tokenizer keep the established unicode61 index and
        record that capability explicitly. The derived table is rebuilt from
        the canonical fts_narrative rows inside this migration transaction.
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
            if "tokenizer" not in message:
                raise
            self.db.exec(
                "INSERT INTO meta(key,value) VALUES('search_trigram_mode','unicode61_fallback') "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value")
            return

        self.db.exec(
            "CREATE VIRTUAL TABLE IF NOT EXISTS fts_narrative_trigram USING fts5("
            "branch_uid UNINDEXED, source_kind UNINDEXED, source_uid UNINDEXED, "
            "parent_uid UNINDEXED, title, body, tokenize='trigram')")
        sources = (
            ("scene_draft", "writing_scene_drafts", "draft_uid", "scene_uid", "''", "content",
             "NEW.status='accepted'", "status,content,scene_uid"),
            ("chapter_draft", "writing_chapter_drafts", "draft_uid", "chapter_uid", "''", "content",
             "NEW.status='accepted'", "status,content,chapter_uid"),
            ("freeform_draft", "writing_freeform_drafts", "draft_uid", "document_uid", "''", "content",
             "NEW.status='accepted'", "status,content,document_uid"),
            ("scene_note", "writing_scene_notes", "note_uid", "scene_uid", "note_type", "content",
             "NEW.lifecycle_state='active'", "lifecycle_state,content,note_type,scene_uid"),
            ("ledger", "ledger", "record_uid", "rec_type", "field_path", "now_value",
             "NEW.lifecycle_state='active' AND NEW.assertion_status='active'",
             "lifecycle_state,assertion_status,now_value,rec_type,field_path"),
        )
        for kind, table, uid_col, parent_col, title_expr, body_expr, predicate, update_cols in sources:
            prefix = "trg_fts_trigram_" + kind
            # Expressions must be bound to the trigger row; bare column
            # names are not in scope inside VALUES/SELECT trigger bodies.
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
                "DELETE FROM fts_narrative_trigram WHERE source_kind='" + kind + "' AND source_uid=OLD." + uid_col + "; "
                "INSERT INTO fts_narrative_trigram(branch_uid,source_kind,source_uid,parent_uid,title,body) "
                "SELECT NEW.branch_uid,'" + kind + "',NEW." + uid_col + ",NEW." + parent_col + ","
                + title_expr + "," + body_expr + " WHERE " + predicate + "; END")
            delete_sql = (
                "CREATE TRIGGER IF NOT EXISTS " + prefix + "_delete "
                "AFTER DELETE ON " + table + " BEGIN "
                "DELETE FROM fts_narrative_trigram WHERE source_kind='" + kind + "' AND source_uid=OLD." + uid_col + "; END")
            self.db.exec(insert_sql)
            self.db.exec(update_sql)
            self.db.exec(delete_sql)
        self.db.exec("DELETE FROM fts_narrative_trigram")
        self.db.exec(
            "INSERT INTO fts_narrative_trigram "
            "(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,source_kind,source_uid,parent_uid,title,body FROM fts_narrative")
        self.db.exec(
            "INSERT INTO meta(key,value) VALUES('search_trigram_mode','trigram') "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value")

    def _mig_022(self):
        """Forward repair of trigram index from canonical sources (0.2.2).

        FTS5 trigram is an optimization, not a hard runtime dependency. SQLite
        builds without the tokenizer keep the established unicode61 index and
        record that capability explicitly. The derived table is rebuilt from
        five canonical source tables inside this migration transaction.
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
            if "no such tokenizer: trigram" not in message:
                raise
            # A downgraded SQLite build must not leave stale triggers or an
            # unusable virtual table attached to canonical writes. Remove only
            # the derived trigram objects; unicode61 remains untouched.
            for kind in ("scene_draft", "chapter_draft", "freeform_draft", "scene_note", "ledger"):
                for suffix in ("_insert", "_update", "_delete"):
                    self.db.exec("DROP TRIGGER IF EXISTS trg_fts_trigram_" + kind + suffix)
            self.db.exec("DROP TABLE IF EXISTS fts_narrative_trigram")
            self.db.exec(
                "INSERT INTO meta(key,value) VALUES('search_trigram_mode','unicode61_fallback') "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value")
            return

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
            # Expressions must be bound to the trigger row; bare column
            # names are not in scope inside VALUES/SELECT trigger bodies.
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

    def _mig_023(self):
        """Add explicit audience and epistemic-role fields to Ledger (0.2.3).

        Legacy rows keep their prior ACL behavior through conservative defaults;
        no old record is reclassified from free text or certainty.
        """
        columns = {row["name"] for row in self.db.query("PRAGMA table_info(ledger)")}
        if "visibility" not in columns:
            self.db.exec(
                "ALTER TABLE ledger ADD COLUMN visibility TEXT NOT NULL DEFAULT 'character' "
                "CHECK(visibility IN ('character','author_only'))")
        if "epistemic_role" not in columns:
            self.db.exec(
                "ALTER TABLE ledger ADD COLUMN epistemic_role TEXT NOT NULL DEFAULT 'unspecified' "
                "CHECK(epistemic_role IN ('unspecified','world_fact','character_belief','rumor','author_knowledge'))")
        invalid = self.db.query(
            "SELECT COUNT(*) AS n FROM ledger WHERE "
            "visibility NOT IN ('character','author_only') OR "
            "epistemic_role NOT IN ('unspecified','world_fact','character_belief','rumor','author_knowledge') OR "
            "((visibility='author_only') <> (epistemic_role='author_knowledge'))")
        if invalid and invalid[0]["n"]:
            raise StorageError("Ledger epistemic visibility/role invariant failed during 0.2.3 migration")

    def _mig_026(self):
        """Bind explicit source policies to canonical content; legacy stays unclassified."""
        cols = {r["name"] for r in self.db.query("PRAGMA table_info(writing_source_policies)")}
        if "source_hash" not in cols:
            self.db.exec("ALTER TABLE writing_source_policies ADD COLUMN source_hash TEXT")
        self.db.exec("""
            CREATE TABLE IF NOT EXISTS writing_source_policy_audit (
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
                source_kind TEXT NOT NULL,
                source_uid TEXT NOT NULL,
                policy_revision INTEGER NOT NULL,
                source_hash TEXT NOT NULL CHECK(length(source_hash)=64),
                visibility TEXT NOT NULL,
                epistemic_role TEXT NOT NULL,
                known_by TEXT NOT NULL CHECK(json_valid(known_by) AND json_type(known_by)='array'),
                changed_by TEXT NOT NULL,
                changed_at TEXT NOT NULL,
                PRIMARY KEY(branch_uid,source_kind,source_uid,policy_revision)
            ) WITHOUT ROWID
        """)
        self.db.exec("""CREATE TRIGGER IF NOT EXISTS trg_source_policy_audit_no_update
            BEFORE UPDATE ON writing_source_policy_audit BEGIN
            SELECT RAISE(ABORT,'source policy audit is append-only'); END""")
        self.db.exec("""CREATE TRIGGER IF NOT EXISTS trg_source_policy_audit_no_delete
            BEFORE DELETE ON writing_source_policy_audit BEGIN
            SELECT RAISE(ABORT,'source policy audit is append-only'); END""")

    def _mig_025(self):
        """Repair canonical Ledger unicode61 update coverage and stale rows."""
        self.db.exec("DROP TRIGGER IF EXISTS trg_fts_ledger_update")
        self.db.exec("""
            CREATE TRIGGER trg_fts_ledger_update
            AFTER UPDATE OF branch_uid,record_uid,rec_type,field_path,now_value,
                            lifecycle_state,assertion_status ON ledger
            BEGIN
                DELETE FROM fts_narrative
                WHERE branch_uid=OLD.branch_uid AND source_kind='ledger'
                  AND source_uid=OLD.record_uid;
                INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
                SELECT NEW.branch_uid,'ledger',NEW.record_uid,NEW.rec_type,NEW.field_path,NEW.now_value
                WHERE NEW.lifecycle_state='active' AND NEW.assertion_status='active';
            END
        """)
        self.db.exec("DELETE FROM fts_narrative WHERE source_kind='ledger'")
        self.db.exec("""
            INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
            SELECT branch_uid,'ledger',record_uid,rec_type,field_path,now_value
            FROM ledger WHERE lifecycle_state='active' AND assertion_status='active'
        """)

    def _mig_024(self):
        """Branch-scoped source policy; absent rows remain unclassified."""
        self.db.exec("""
            CREATE TABLE IF NOT EXISTS writing_source_policies (
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
                source_kind TEXT NOT NULL CHECK(source_kind IN
                    ('scene_draft','chapter_draft','freeform_draft','scene_note')),
                source_uid TEXT NOT NULL CHECK(length(source_uid)>0),
                visibility TEXT NOT NULL CHECK(visibility IN ('character','author_only')),
                epistemic_role TEXT NOT NULL CHECK(epistemic_role IN
                    ('unspecified','world_fact','character_belief','rumor','author_knowledge')),
                known_by TEXT NOT NULL CHECK(json_valid(known_by) AND json_type(known_by)='array'),
                policy_revision INTEGER NOT NULL CHECK(policy_revision>0),
                changed_by TEXT NOT NULL CHECK(length(trim(changed_by))>0),
                changed_at TEXT NOT NULL,
                PRIMARY KEY(branch_uid,source_kind,source_uid),
                CHECK((visibility='author_only')=(epistemic_role='author_knowledge'))
            ) WITHOUT ROWID
        """)
        # Final verification runs after all registered migrations.

    def _mig_028(self):
        """Expand typed writing-source registry without reclassifying or dropping rows."""
        tables=self.db.query("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        for table in tables:
            for fk in self.db.query("PRAGMA foreign_key_list("+table["name"]+")"):
                if fk["table"]=="writing_source_policies":
                    raise StorageError("cannot rebuild source policy registry with inbound foreign keys")
        self.db.exec("""
            CREATE TABLE writing_source_policies_028 (
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
                source_kind TEXT NOT NULL CHECK(source_kind IN
                    ('scene_draft','chapter_draft','freeform_draft','scene_note','scene_beat',
                     'scene_outline','chapter_outline','scene_structure','character_arc')),
                source_uid TEXT NOT NULL CHECK(length(source_uid)>0),
                visibility TEXT NOT NULL CHECK(visibility IN ('character','author_only')),
                epistemic_role TEXT NOT NULL CHECK(epistemic_role IN
                    ('unspecified','world_fact','character_belief','rumor','author_knowledge')),
                known_by TEXT NOT NULL CHECK(json_valid(known_by) AND json_type(known_by)='array'),
                policy_revision INTEGER NOT NULL CHECK(policy_revision>0),
                changed_by TEXT NOT NULL CHECK(length(trim(changed_by))>0),
                changed_at TEXT NOT NULL, source_hash TEXT,
                PRIMARY KEY(branch_uid,source_kind,source_uid),
                CHECK((visibility='author_only')=(epistemic_role='author_knowledge'))
            ) WITHOUT ROWID
        """)
        self.db.exec("INSERT INTO writing_source_policies_028 (branch_uid,source_kind,source_uid,visibility,epistemic_role,known_by,policy_revision,changed_by,changed_at,source_hash) SELECT branch_uid,source_kind,source_uid,visibility,epistemic_role,known_by,policy_revision,changed_by,changed_at,source_hash FROM writing_source_policies")
        self.db.exec("DROP TABLE writing_source_policies")
        self.db.exec("ALTER TABLE writing_source_policies_028 RENAME TO writing_source_policies")
        if self.db.query("PRAGMA foreign_key_check"):
            raise StorageError("foreign_key_check failed after source policy registry 0.2.8 rebuild")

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

    def _mig_029(self):
        """Schema 0.2.9: source-policy audit reason + explicit Event actor resolutions."""
        audit_cols = {r["name"] for r in self.db.query("PRAGMA table_info(writing_source_policy_audit)")}
        if "reason" not in audit_cols:
            self.db.exec("ALTER TABLE writing_source_policy_audit ADD COLUMN reason TEXT NOT NULL DEFAULT ''")
        self.db.exec("""
            CREATE TABLE IF NOT EXISTS event_actor_resolutions (
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                event_uid TEXT NOT NULL REFERENCES events(event_uid),
                actor_ref TEXT NOT NULL CHECK(length(trim(actor_ref))>0),
                resolved_entity_uid TEXT NOT NULL CHECK(length(trim(resolved_entity_uid))>0),
                event_digest TEXT NOT NULL CHECK(length(event_digest)=64),
                resolution_revision INTEGER NOT NULL CHECK(resolution_revision>=1),
                changed_by TEXT NOT NULL CHECK(length(trim(changed_by))>0),
                changed_at INTEGER NOT NULL,
                reason TEXT NOT NULL CHECK(length(trim(reason))>0),
                PRIMARY KEY(branch_uid, event_uid, actor_ref)
            ) WITHOUT ROWID
        """)
        self.db.exec("""
            CREATE TABLE IF NOT EXISTS event_actor_resolution_audit (
                audit_uid TEXT PRIMARY KEY,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                event_uid TEXT NOT NULL,
                actor_ref TEXT NOT NULL CHECK(length(trim(actor_ref))>0),
                resolution_revision INTEGER NOT NULL CHECK(resolution_revision>=1),
                resolved_entity_uid TEXT NOT NULL CHECK(length(trim(resolved_entity_uid))>0),
                event_digest TEXT NOT NULL CHECK(length(event_digest)=64),
                actor TEXT NOT NULL CHECK(length(trim(actor))>0),
                reason TEXT NOT NULL CHECK(length(trim(reason))>0),
                expected_version INTEGER NOT NULL CHECK(expected_version>=0),
                resulting_version INTEGER NOT NULL CHECK(resulting_version=expected_version+1),
                created_at INTEGER NOT NULL,
                UNIQUE(branch_uid, event_uid, actor_ref, resolution_revision)
            ) WITHOUT ROWID
        """)
        self.db.exec("""CREATE TRIGGER IF NOT EXISTS trg_event_actor_resolution_audit_no_update
            BEFORE UPDATE ON event_actor_resolution_audit BEGIN
            SELECT RAISE(ABORT,'event actor resolution audit is append-only'); END""")
        self.db.exec("""CREATE TRIGGER IF NOT EXISTS trg_event_actor_resolution_audit_no_delete
            BEFORE DELETE ON event_actor_resolution_audit BEGIN
            SELECT RAISE(ABORT,'event actor resolution audit is append-only'); END""")
        if self.db.query("PRAGMA foreign_key_check"):
            raise StorageError("foreign_key_check failed after schema 0.2.9 migration")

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

    def _mig_0210(self):
        """Schema 0.2.10: book-level lifecycle state and permanent scene delete receipts."""
        tables = self.db.query("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
        for table in tables:
            for fk in self.db.query("PRAGMA foreign_key_list(" + table["name"] + ")"):
                if fk["table"] == "writing_object_state":
                    raise StorageError("cannot rebuild writing_object_state with inbound foreign keys")
        old_triggers = [dict(r) for r in self.db.query(
            "SELECT name,sql FROM sqlite_master WHERE type='trigger' AND tbl_name='writing_object_state'")]
        self.db.exec("""
            CREATE TABLE writing_object_state_0210 (
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                object_type TEXT NOT NULL CHECK(object_type IN ('book','chapter','scene')),
                object_uid TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned','drafting','review','accepted','archived')),
                outline_text TEXT NOT NULL DEFAULT '', accepted_draft_uid TEXT,
                metadata TEXT NOT NULL DEFAULT '{}', content_hash TEXT NOT NULL DEFAULT '',
                lifecycle_state TEXT NOT NULL DEFAULT 'active' CHECK(lifecycle_state IN ('active','inactive','tombstoned')),
                updated_at INTEGER NOT NULL,
                PRIMARY KEY(branch_uid,object_type,object_uid)
            )
        """)
        self.db.exec(
            "INSERT INTO writing_object_state_0210 (branch_uid,object_type,object_uid,status,outline_text,"
            "accepted_draft_uid,metadata,content_hash,lifecycle_state,updated_at) "
            "SELECT branch_uid,object_type,object_uid,status,outline_text,accepted_draft_uid,"
            "metadata,content_hash,lifecycle_state,updated_at FROM writing_object_state")
        self.db.exec("DROP TABLE writing_object_state")
        # Other tables' triggers reference writing_object_state by name; legacy
        # rename mode skips cross-trigger validation while the table is swapped.
        self.db.exec("PRAGMA legacy_alter_table = ON")
        try:
            self.db.exec("ALTER TABLE writing_object_state_0210 RENAME TO writing_object_state")
        finally:
            self.db.exec("PRAGMA legacy_alter_table = OFF")
        self.db.exec("CREATE INDEX IF NOT EXISTS idx_writing_object_state_lookup "
                     "ON writing_object_state(branch_uid,object_type,lifecycle_state)")
        book_owner_insert = """CREATE TRIGGER trg_writing_object_state_owner_insert BEFORE INSERT ON writing_object_state BEGIN
 SELECT CASE
 WHEN NEW.object_type='book' AND NOT EXISTS (SELECT 1 FROM writing_books b JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE b.book_uid=NEW.object_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing book does not belong to branch story')
 WHEN NEW.object_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE c.chapter_uid=NEW.object_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing chapter does not belong to branch story')
 WHEN NEW.object_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.object_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing scene does not belong to branch story') END;
END"""
        book_owner_update = (book_owner_insert
            .replace("trg_writing_object_state_owner_insert", "trg_writing_object_state_owner_update")
            .replace("BEFORE INSERT", "BEFORE UPDATE OF branch_uid,object_type,object_uid"))
        for trigger in old_triggers:
            if trigger["name"] == "trg_writing_object_state_owner_insert":
                self.db.exec(book_owner_insert)
            elif trigger["name"] == "trg_writing_object_state_owner_update":
                self.db.exec(book_owner_update)
            else:
                self.db.exec(trigger["sql"])
        self.db.exec("""
            CREATE TABLE IF NOT EXISTS scene_delete_receipts (
                receipt_uid TEXT PRIMARY KEY,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                scene_uid TEXT NOT NULL CHECK(length(trim(scene_uid))>0),
                idempotency_key TEXT NOT NULL CHECK(length(trim(idempotency_key))>0),
                preview_digest TEXT NOT NULL CHECK(length(preview_digest)=64),
                expected_version INTEGER NOT NULL CHECK(expected_version>=0),
                resulting_version INTEGER NOT NULL CHECK(resulting_version>expected_version),
                actor TEXT NOT NULL CHECK(length(trim(actor))>0),
                reason TEXT NOT NULL CHECK(length(trim(reason))>0),
                deleted_counts TEXT NOT NULL CHECK(json_valid(deleted_counts) AND json_type(deleted_counts)='object'),
                created_at INTEGER NOT NULL,
                UNIQUE(branch_uid, idempotency_key),
                UNIQUE(branch_uid, scene_uid)
            ) WITHOUT ROWID
        """)
        self.db.exec("""CREATE TRIGGER IF NOT EXISTS trg_scene_delete_receipts_no_update
            BEFORE UPDATE ON scene_delete_receipts BEGIN
            SELECT RAISE(ABORT,'scene delete receipts are append-only'); END""")
        self.db.exec("""CREATE TRIGGER IF NOT EXISTS trg_scene_delete_receipts_no_delete
            BEFORE DELETE ON scene_delete_receipts BEGIN
            SELECT RAISE(ABORT,'scene delete receipts are append-only'); END""")
        if self.db.query("PRAGMA foreign_key_check"):
            raise StorageError("foreign_key_check failed after schema 0.2.10 migration")

    def _mig_0211(self):
        """Schema 0.2.11: resync FTS note title when note_type changes."""
        self.db.exec("DROP TRIGGER IF EXISTS trg_fts_scene_note_update")
        self.db.exec(
            """CREATE TRIGGER trg_fts_scene_note_update AFTER UPDATE OF lifecycle_state,content,note_type ON writing_scene_notes
               BEGIN
               DELETE FROM fts_narrative WHERE source_kind='scene_note' AND source_uid=NEW.note_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'scene_note',NEW.note_uid,NEW.scene_uid,NEW.note_type,NEW.content
               WHERE NEW.lifecycle_state='active';
               END""")
        self.db.exec("DELETE FROM fts_narrative WHERE source_kind='scene_note'")
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'scene_note',note_uid,scene_uid,note_type,content "
            "FROM writing_scene_notes WHERE lifecycle_state='active'")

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

    def _mig_020(self):
        """Atomic branch-local scene placement migration (0.2.0)."""
        from .placement_backfill import prepare_placement_table
        self.db.exec("SAVEPOINT nf_mig_020")
        try:
            from .placement_backfill import audit_legacy_shared_order_mutations
            legacy_audit = audit_legacy_shared_order_mutations(self.db)
            if not legacy_audit["safe_to_migrate"]:
                raise StorageError(
                    "legacy shared scene order was edited while sibling branches existed; "
                    "independent historical branch orders cannot be reconstructed automatically: "
                    + repr(legacy_audit["ambiguous"][:20]))
            prepare_placement_table(self.db)
            self.db.exec(
                "CREATE INDEX IF NOT EXISTS idx_writing_scene_placements_branch_chapter_order "
                "ON writing_scene_placements(branch_uid,chapter_uid,sort_key COLLATE BINARY,scene_uid)")
            owner_insert = """
                CREATE TRIGGER IF NOT EXISTS trg_writing_scene_placement_owner_insert
                BEFORE INSERT ON writing_scene_placements BEGIN
                    SELECT CASE WHEN NOT EXISTS (
                        SELECT 1 FROM writing_scenes s
                        JOIN writing_chapters source_c ON source_c.chapter_uid=s.chapter_uid
                        JOIN writing_books source_bk ON source_bk.book_uid=source_c.book_uid
                        JOIN writing_projects source_p ON source_p.project_uid=source_bk.project_uid
                        JOIN writing_chapters target_c ON target_c.chapter_uid=NEW.chapter_uid
                        JOIN writing_books target_bk ON target_bk.book_uid=target_c.book_uid
                        JOIN writing_projects target_p ON target_p.project_uid=target_bk.project_uid
                        JOIN branches br ON br.branch_uid=NEW.branch_uid
                        WHERE s.scene_uid=NEW.scene_uid
                          AND source_p.story_uid=target_p.story_uid
                          AND source_p.story_uid=br.story_uid
                    ) THEN RAISE(ABORT,'scene placement owner does not belong to branch story') END;
                END"""
            owner_update = owner_insert.replace(
                "trg_writing_scene_placement_owner_insert","trg_writing_scene_placement_owner_update"
            ).replace("BEFORE INSERT","BEFORE UPDATE OF chapter_uid")
            self.db.exec(owner_insert)
            self.db.exec(owner_update)
            self.db.exec("""
                CREATE TRIGGER IF NOT EXISTS trg_writing_scene_placement_identity_immutable
                BEFORE UPDATE OF branch_uid,scene_uid ON writing_scene_placements
                WHEN NEW.branch_uid<>OLD.branch_uid OR NEW.scene_uid<>OLD.scene_uid
                BEGIN SELECT RAISE(ABORT,'scene placement identity is immutable'); END
            """)
            state_sync = """
                UPDATE writing_scene_placements
                SET visibility_state=CASE
                    WHEN NEW.lifecycle_state='tombstoned' THEN 'tombstoned'
                    WHEN NEW.status='archived' THEN 'archived'
                    WHEN NEW.lifecycle_state='active' THEN 'active'
                    ELSE 'inactive' END
                WHERE branch_uid=NEW.branch_uid AND scene_uid=NEW.object_uid
            """
            self.db.exec(
                "CREATE TRIGGER IF NOT EXISTS trg_writing_scene_placement_state_ai "
                "AFTER INSERT ON writing_object_state WHEN NEW.object_type='scene' BEGIN "
                + state_sync + "; END"
            )
            self.db.exec(
                "CREATE TRIGGER IF NOT EXISTS trg_writing_scene_placement_state_au "
                "AFTER UPDATE OF status,lifecycle_state ON writing_object_state "
                "WHEN NEW.object_type='scene' BEGIN " + state_sync + "; END"
            )
            self._verify_scene_placements()
            self.db.exec("RELEASE SAVEPOINT nf_mig_020")
        except Exception:
            self.db.exec("ROLLBACK TO SAVEPOINT nf_mig_020")
            self.db.exec("RELEASE SAVEPOINT nf_mig_020")
            raise

    def _mig_012(self):
        # 0.1.2: таблица init_cards (INIT:CHARACTER/LOCATION).
        self.db.exec(
            "CREATE TABLE IF NOT EXISTS init_cards ("
            "card_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid), "
            "card_type TEXT NOT NULL, entity_id TEXT NOT NULL, content_hash TEXT NOT NULL, "
            "payload TEXT NOT NULL, lifecycle_state TEXT NOT NULL DEFAULT 'active', "
            "UNIQUE (branch_uid, card_type, entity_id))")

    def _mig_013(self):
        # 0.1.3: колонка actors в events (массив).
        cols = [r["name"] for r in self.db.query("PRAGMA table_info(events)")]
        if "actors" not in cols:
            self.db.exec("ALTER TABLE events ADD COLUMN actors TEXT")

    def _mig_014(self):
        # 0.1.4: колонка links в ledger (массивы links/known_by/actors).
        cols = [r["name"] for r in self.db.query("PRAGMA table_info(ledger)")]
        if "links" not in cols:
            self.db.exec("ALTER TABLE ledger ADD COLUMN links TEXT")


    def _mig_015(self):
        """Additive source identity/provenance migration; historical unknowns remain NULL."""
        self.db.exec("SAVEPOINT nf_mig_015")
        try:
            additions = {
                "messages": [("current_swipe_uid", "TEXT")],
                "events": [("source_swipe_uid", "TEXT"),
                           ("source_revision", "INTEGER"),
                           ("source_state_version", "INTEGER")],
                "ledger": [("source_state_version", "INTEGER")],
                "init_cards": [("source_message_uid", "TEXT"),
                               ("source_swipe_uid", "TEXT"),
                               ("source_revision", "INTEGER"),
                               ("source_state_version", "INTEGER")],
                "summaries": [("source_message_uid", "TEXT"),
                              ("source_swipe_uid", "TEXT"),
                              ("source_revision", "INTEGER"),
                              ("source_state_version", "INTEGER"),
                              ("content_hash", "TEXT")],
                "scene_state": [("source_swipe_uid", "TEXT"),
                                ("source_revision", "INTEGER"),
                                ("source_state_version", "INTEGER"),
                                ("content_hash", "TEXT")],
            }
            for table, columns in additions.items():
                present = {r["name"] for r in self.db.query("PRAGMA table_info(%s)" % table)}
                for name, declaration in columns:
                    if name not in present:
                        self.db.exec("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, declaration))
            self.db.exec(
                "CREATE TABLE IF NOT EXISTS message_revisions ("
                "message_uid TEXT NOT NULL REFERENCES messages(message_uid),"
                "branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),"
                "swipe_uid TEXT NOT NULL,"
                "revision INTEGER NOT NULL CHECK(revision >= 1),"
                "source_state_version INTEGER NOT NULL,"
                "content_hash TEXT NOT NULL,"
                "parsed_payload TEXT NOT NULL,"
                "lifecycle_state TEXT NOT NULL DEFAULT 'active' "
                "CHECK(lifecycle_state IN ('active','inactive','invalidated','tombstoned','quarantined')),"
                "created_at INTEGER NOT NULL,"
                "PRIMARY KEY(message_uid, swipe_uid, revision))")
            self.db.exec("CREATE INDEX IF NOT EXISTS idx_message_revisions_branch ON message_revisions(branch_uid, lifecycle_state)")
            self.db.exec("CREATE INDEX IF NOT EXISTS idx_events_source ON events(source_message_uid, source_swipe_uid, source_revision)")
            self.db.exec("CREATE INDEX IF NOT EXISTS idx_ledger_source ON ledger(source_message_uid, source_swipe_uid, source_revision)")
            self.db.exec("CREATE INDEX IF NOT EXISTS idx_init_source ON init_cards(source_message_uid, source_swipe_uid, source_revision)")
            self.db.exec("CREATE INDEX IF NOT EXISTS idx_summaries_source ON summaries(source_message_uid, source_swipe_uid, source_revision)")
            self.db.exec("CREATE INDEX IF NOT EXISTS idx_scene_source ON scene_state(message_uid, source_swipe_uid, source_revision)")
            self.db.exec("RELEASE SAVEPOINT nf_mig_015")
        except Exception:
            self.db.exec("ROLLBACK TO SAVEPOINT nf_mig_015")
            self.db.exec("RELEASE SAVEPOINT nf_mig_015")
            raise

    def _mig_016(self):
        """Add immutable branch fork snapshot storage."""
        self.db.exec(
            "CREATE TABLE IF NOT EXISTS branch_snapshots ("
            "snapshot_uid TEXT PRIMARY KEY, child_branch_uid TEXT NOT NULL UNIQUE REFERENCES branches(branch_uid), "
            "parent_branch_uid TEXT NOT NULL REFERENCES branches(branch_uid), parent_state_version INTEGER NOT NULL, "
            "payload TEXT NOT NULL, content_hash TEXT NOT NULL, created_at INTEGER NOT NULL)")
        self.db.exec("CREATE INDEX IF NOT EXISTS idx_branch_snapshots_parent "
                     "ON branch_snapshots(parent_branch_uid,parent_state_version)")
        self.db.exec(
            "CREATE TRIGGER IF NOT EXISTS trg_branch_snapshots_immutable_update "
            "BEFORE UPDATE ON branch_snapshots BEGIN "
            "SELECT RAISE(ABORT, 'branch snapshots are immutable'); END")
        self.db.exec(
            "CREATE TRIGGER IF NOT EXISTS trg_branch_snapshots_immutable_delete "
            "BEFORE DELETE ON branch_snapshots BEGIN "
            "SELECT RAISE(ABORT, 'branch snapshots are immutable'); END")


    def _mig_017(self):
        """Add the shared, branch-independent manuscript hierarchy."""
        statements = [
            """CREATE TABLE IF NOT EXISTS writing_projects (
                project_uid TEXT PRIMARY KEY,
                story_uid TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL CHECK(length(trim(title)) > 0),
                description TEXT NOT NULL DEFAULT '',
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS writing_series (
                series_uid TEXT PRIMARY KEY,
                project_uid TEXT NOT NULL REFERENCES writing_projects(project_uid) ON DELETE RESTRICT,
                title TEXT NOT NULL CHECK(length(trim(title)) > 0),
                order_index INTEGER NOT NULL CHECK(order_index >= 0),
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                UNIQUE(series_uid, project_uid)
            )""",
            """CREATE TABLE IF NOT EXISTS writing_books (
                book_uid TEXT PRIMARY KEY,
                project_uid TEXT NOT NULL REFERENCES writing_projects(project_uid) ON DELETE RESTRICT,
                series_uid TEXT,
                title TEXT NOT NULL CHECK(length(trim(title)) > 0),
                order_index INTEGER NOT NULL CHECK(order_index >= 0),
                status TEXT NOT NULL DEFAULT 'planned'
                    CHECK(status IN ('planned','drafting','review','accepted','archived')),
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                UNIQUE(book_uid, project_uid),
                FOREIGN KEY(series_uid, project_uid)
                    REFERENCES writing_series(series_uid, project_uid) ON DELETE RESTRICT
            )""",
            """CREATE TABLE IF NOT EXISTS writing_arcs (
                arc_uid TEXT PRIMARY KEY,
                book_uid TEXT NOT NULL REFERENCES writing_books(book_uid) ON DELETE RESTRICT,
                title TEXT NOT NULL CHECK(length(trim(title)) > 0),
                order_index INTEGER NOT NULL CHECK(order_index >= 0),
                status TEXT NOT NULL DEFAULT 'planned'
                    CHECK(status IN ('planned','drafting','review','accepted','archived')),
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                UNIQUE(arc_uid, book_uid)
            )""",
            """CREATE TABLE IF NOT EXISTS writing_chapters (
                chapter_uid TEXT PRIMARY KEY,
                book_uid TEXT NOT NULL REFERENCES writing_books(book_uid) ON DELETE RESTRICT,
                arc_uid TEXT,
                chapter_number INTEGER NOT NULL CHECK(chapter_number >= 1),
                order_index INTEGER NOT NULL CHECK(order_index >= 0),
                title TEXT NOT NULL CHECK(length(trim(title)) > 0),
                status TEXT NOT NULL DEFAULT 'planned'
                    CHECK(status IN ('planned','drafting','review','accepted','archived')),
                pov_uid TEXT,
                story_time_start TEXT,
                story_time_end TEXT,
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                UNIQUE(chapter_uid, book_uid),
                FOREIGN KEY(arc_uid, book_uid)
                    REFERENCES writing_arcs(arc_uid, book_uid) ON DELETE RESTRICT
            )""",
            """CREATE TABLE IF NOT EXISTS writing_scenes (
                scene_uid TEXT PRIMARY KEY,
                chapter_uid TEXT NOT NULL REFERENCES writing_chapters(chapter_uid) ON DELETE RESTRICT,
                scene_number INTEGER NOT NULL CHECK(scene_number >= 1),
                order_index INTEGER NOT NULL CHECK(order_index >= 0),
                title TEXT NOT NULL CHECK(length(trim(title)) > 0),
                status TEXT NOT NULL DEFAULT 'planned'
                    CHECK(status IN ('planned','drafting','review','accepted','archived')),
                pov_uid TEXT,
                location_uid TEXT,
                story_time_anchor TEXT,
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )""",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_writing_series_project_order ON writing_series(project_uid, order_index)",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_writing_books_series_order ON writing_books(series_uid, order_index) WHERE series_uid IS NOT NULL",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_writing_books_standalone_order ON writing_books(project_uid, order_index) WHERE series_uid IS NULL",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_writing_arcs_book_order ON writing_arcs(book_uid, order_index)",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_writing_chapters_book_order ON writing_chapters(book_uid, order_index)",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_writing_chapters_book_number ON writing_chapters(book_uid, chapter_number)",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_writing_scenes_chapter_order ON writing_scenes(chapter_uid, order_index)",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_writing_scenes_chapter_number ON writing_scenes(chapter_uid, scene_number)",
            "CREATE INDEX IF NOT EXISTS idx_writing_books_project ON writing_books(project_uid)",
            "CREATE INDEX IF NOT EXISTS idx_writing_arcs_book ON writing_arcs(book_uid)",
            "CREATE INDEX IF NOT EXISTS idx_writing_chapters_book ON writing_chapters(book_uid, arc_uid)",
            "CREATE INDEX IF NOT EXISTS idx_writing_scenes_chapter ON writing_scenes(chapter_uid)"
        ]
        for statement in statements:
            self.db.exec(statement)


    def _mig_018(self):
        """Add branch-scoped manuscript state, notes and optional beats."""
        for statement in ["CREATE TABLE IF NOT EXISTS writing_object_state (\n branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,\n object_type TEXT NOT NULL CHECK(object_type IN ('chapter','scene')), object_uid TEXT NOT NULL,\n status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned','drafting','review','accepted','archived')),\n outline_text TEXT NOT NULL DEFAULT '', accepted_draft_uid TEXT, metadata TEXT NOT NULL DEFAULT '{}',\n content_hash TEXT NOT NULL DEFAULT '', lifecycle_state TEXT NOT NULL DEFAULT 'active'\n CHECK(lifecycle_state IN ('active','inactive','tombstoned')), updated_at INTEGER NOT NULL,\n PRIMARY KEY(branch_uid,object_type,object_uid)\n);","CREATE TABLE IF NOT EXISTS writing_scene_notes (\n note_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,\n scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,\n note_type TEXT NOT NULL DEFAULT 'general' CHECK(length(trim(note_type))>0),\n content TEXT NOT NULL CHECK(length(trim(content))>0), order_index INTEGER NOT NULL CHECK(order_index>=0),\n lifecycle_state TEXT NOT NULL DEFAULT 'active' CHECK(lifecycle_state IN ('active','inactive','tombstoned')),\n created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL\n);","CREATE TABLE IF NOT EXISTS writing_scene_beats (\n beat_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,\n scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,\n beat_order INTEGER NOT NULL CHECK(beat_order>=0), beat_type TEXT NOT NULL DEFAULT 'custom' CHECK(length(trim(beat_type))>0),\n content TEXT NOT NULL CHECK(length(trim(content))>0), is_optional INTEGER NOT NULL DEFAULT 1 CHECK(is_optional IN (0,1)),\n status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned','in_progress','completed','skipped')),\n lifecycle_state TEXT NOT NULL DEFAULT 'active' CHECK(lifecycle_state IN ('active','inactive','tombstoned')),\n created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL\n);","CREATE UNIQUE INDEX IF NOT EXISTS idx_writing_notes_scene_order ON writing_scene_notes(branch_uid,scene_uid,order_index) WHERE lifecycle_state='active';","CREATE INDEX IF NOT EXISTS idx_writing_notes_branch_scene ON writing_scene_notes(branch_uid,scene_uid,lifecycle_state);","CREATE UNIQUE INDEX IF NOT EXISTS idx_writing_beats_scene_order ON writing_scene_beats(branch_uid,scene_uid,beat_order) WHERE lifecycle_state='active';","CREATE INDEX IF NOT EXISTS idx_writing_beats_branch_scene ON writing_scene_beats(branch_uid,scene_uid,lifecycle_state);","CREATE INDEX IF NOT EXISTS idx_writing_object_state_lookup ON writing_object_state(branch_uid,object_type,lifecycle_state);","CREATE TRIGGER IF NOT EXISTS trg_writing_object_state_owner_insert BEFORE INSERT ON writing_object_state BEGIN\n SELECT CASE\n WHEN NEW.object_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE c.chapter_uid=NEW.object_uid AND p.story_uid=br.story_uid)\n THEN RAISE(ABORT,'writing chapter does not belong to branch story')\n WHEN NEW.object_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.object_uid AND p.story_uid=br.story_uid)\n THEN RAISE(ABORT,'writing scene does not belong to branch story') END;\nEND;","CREATE TRIGGER IF NOT EXISTS trg_writing_object_state_owner_update BEFORE UPDATE OF branch_uid,object_type,object_uid ON writing_object_state BEGIN\n SELECT CASE\n WHEN NEW.object_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE c.chapter_uid=NEW.object_uid AND p.story_uid=br.story_uid)\n THEN RAISE(ABORT,'writing chapter does not belong to branch story')\n WHEN NEW.object_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.object_uid AND p.story_uid=br.story_uid)\n THEN RAISE(ABORT,'writing scene does not belong to branch story') END;\nEND;","CREATE TRIGGER IF NOT EXISTS trg_writing_scene_notes_owner_insert BEFORE INSERT ON writing_scene_notes BEGIN\n SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.scene_uid AND p.story_uid=br.story_uid)\n THEN RAISE(ABORT,'writing note scene does not belong to branch story') END;\nEND;","CREATE TRIGGER IF NOT EXISTS trg_writing_scene_notes_owner_update BEFORE UPDATE OF branch_uid,scene_uid ON writing_scene_notes BEGIN\n SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.scene_uid AND p.story_uid=br.story_uid)\n THEN RAISE(ABORT,'writing note scene does not belong to branch story') END;\nEND;","CREATE TRIGGER IF NOT EXISTS trg_writing_scene_beats_owner_insert BEFORE INSERT ON writing_scene_beats BEGIN\n SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.scene_uid AND p.story_uid=br.story_uid)\n THEN RAISE(ABORT,'writing beat scene does not belong to branch story') END;\nEND;","CREATE TRIGGER IF NOT EXISTS trg_writing_scene_beats_owner_update BEFORE UPDATE OF branch_uid,scene_uid ON writing_scene_beats BEGIN\n SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.scene_uid AND p.story_uid=br.story_uid)\n THEN RAISE(ABORT,'writing beat scene does not belong to branch story') END;\nEND;"]:
            self.db.exec(statement)
        for trigger_sql in ["CREATE TRIGGER IF NOT EXISTS trg_wos_state_ai AFTER INSERT ON writing_object_state BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid; END;","CREATE TRIGGER IF NOT EXISTS trg_wos_state_au AFTER UPDATE ON writing_object_state WHEN OLD.branch_uid IS NOT NEW.branch_uid OR OLD.object_type IS NOT NEW.object_type OR OLD.object_uid IS NOT NEW.object_uid OR OLD.status IS NOT NEW.status OR OLD.outline_text IS NOT NEW.outline_text OR OLD.accepted_draft_uid IS NOT NEW.accepted_draft_uid OR OLD.metadata IS NOT NEW.metadata OR OLD.content_hash IS NOT NEW.content_hash OR OLD.lifecycle_state IS NOT NEW.lifecycle_state OR OLD.updated_at IS NOT NEW.updated_at BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid AND NEW.branch_uid<>OLD.branch_uid; END;","CREATE TRIGGER IF NOT EXISTS trg_wos_state_ad AFTER DELETE ON writing_object_state BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; END;","CREATE TRIGGER IF NOT EXISTS trg_wsn_state_ai AFTER INSERT ON writing_scene_notes BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid; END;","CREATE TRIGGER IF NOT EXISTS trg_wsn_state_au AFTER UPDATE ON writing_scene_notes WHEN OLD.note_uid IS NOT NEW.note_uid OR OLD.branch_uid IS NOT NEW.branch_uid OR OLD.scene_uid IS NOT NEW.scene_uid OR OLD.note_type IS NOT NEW.note_type OR OLD.content IS NOT NEW.content OR OLD.order_index IS NOT NEW.order_index OR OLD.lifecycle_state IS NOT NEW.lifecycle_state OR OLD.created_at IS NOT NEW.created_at OR OLD.updated_at IS NOT NEW.updated_at BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid AND NEW.branch_uid<>OLD.branch_uid; END;","CREATE TRIGGER IF NOT EXISTS trg_wsn_state_ad AFTER DELETE ON writing_scene_notes BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; END;","CREATE TRIGGER IF NOT EXISTS trg_wsb_state_ai AFTER INSERT ON writing_scene_beats BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid; END;","CREATE TRIGGER IF NOT EXISTS trg_wsb_state_au AFTER UPDATE ON writing_scene_beats WHEN OLD.beat_uid IS NOT NEW.beat_uid OR OLD.branch_uid IS NOT NEW.branch_uid OR OLD.scene_uid IS NOT NEW.scene_uid OR OLD.beat_order IS NOT NEW.beat_order OR OLD.beat_type IS NOT NEW.beat_type OR OLD.content IS NOT NEW.content OR OLD.is_optional IS NOT NEW.is_optional OR OLD.status IS NOT NEW.status OR OLD.lifecycle_state IS NOT NEW.lifecycle_state OR OLD.created_at IS NOT NEW.created_at OR OLD.updated_at IS NOT NEW.updated_at BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid AND NEW.branch_uid<>OLD.branch_uid; END;","CREATE TRIGGER IF NOT EXISTS trg_wsb_state_ad AFTER DELETE ON writing_scene_beats BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; END;"]:
            self.db.exec(trigger_sql)


    def _mig_019(self):
        """Scene/Chapter draft versions, explicit acceptance and immutable audit."""
        statements = [
            """CREATE TABLE IF NOT EXISTS writing_scene_drafts (
                draft_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
                version_no INTEGER NOT NULL CHECK(version_no>=1), content TEXT NOT NULL CHECK(length(content)>0),
                content_hash TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'candidate'
                    CHECK(status IN ('candidate','review','accepted','rejected','archived')),
                source_type TEXT NOT NULL DEFAULT 'manual' CHECK(source_type IN ('generation','manual','revision','import')),
                source_message_uid TEXT, source_swipe_uid TEXT,
                source_revision INTEGER CHECK(source_revision IS NULL OR source_revision>=1),
                parent_draft_uid TEXT, reason TEXT NOT NULL DEFAULT '', metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL, accepted_at INTEGER,
                UNIQUE(branch_uid,scene_uid,version_no), UNIQUE(branch_uid,scene_uid,draft_uid),
                FOREIGN KEY(branch_uid,scene_uid,parent_draft_uid)
                    REFERENCES writing_scene_drafts(branch_uid,scene_uid,draft_uid) ON DELETE RESTRICT
            )""",
            """CREATE TABLE IF NOT EXISTS writing_chapter_drafts (
                draft_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                chapter_uid TEXT NOT NULL REFERENCES writing_chapters(chapter_uid) ON DELETE RESTRICT,
                version_no INTEGER NOT NULL CHECK(version_no>=1), content TEXT NOT NULL CHECK(length(content)>0),
                content_hash TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'candidate'
                    CHECK(status IN ('candidate','review','accepted','rejected','archived')),
                source_type TEXT NOT NULL DEFAULT 'manual' CHECK(source_type IN ('generation','manual','revision','import')),
                source_message_uid TEXT, source_swipe_uid TEXT,
                source_revision INTEGER CHECK(source_revision IS NULL OR source_revision>=1),
                parent_draft_uid TEXT, reason TEXT NOT NULL DEFAULT '', metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL, accepted_at INTEGER,
                UNIQUE(branch_uid,chapter_uid,version_no), UNIQUE(branch_uid,chapter_uid,draft_uid),
                FOREIGN KEY(branch_uid,chapter_uid,parent_draft_uid)
                    REFERENCES writing_chapter_drafts(branch_uid,chapter_uid,draft_uid) ON DELETE RESTRICT
            )""",
            """CREATE TABLE IF NOT EXISTS writing_audit (
                audit_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                object_type TEXT NOT NULL CHECK(object_type IN ('scene','chapter')), object_uid TEXT NOT NULL,
                draft_uid TEXT, action TEXT NOT NULL CHECK(action IN
                    ('candidate_created','patch_created','reviewed','rejected','accepted','fork_baseline')),
                before_hash TEXT, after_hash TEXT, reason TEXT NOT NULL DEFAULT '',
                actor TEXT NOT NULL DEFAULT 'user', source_message_uid TEXT, source_swipe_uid TEXT,
                source_revision INTEGER, is_baseline INTEGER NOT NULL DEFAULT 0 CHECK(is_baseline IN (0,1)),
                created_at INTEGER NOT NULL
            )""",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_scene_drafts_version ON writing_scene_drafts(branch_uid,scene_uid,version_no)",
            "CREATE INDEX IF NOT EXISTS idx_scene_drafts_branch_object ON writing_scene_drafts(branch_uid,scene_uid,status,version_no)",
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_chapter_drafts_version ON writing_chapter_drafts(branch_uid,chapter_uid,version_no)",
            "CREATE INDEX IF NOT EXISTS idx_chapter_drafts_branch_object ON writing_chapter_drafts(branch_uid,chapter_uid,status,version_no)",
            "CREATE INDEX IF NOT EXISTS idx_writing_audit_branch_object ON writing_audit(branch_uid,object_type,object_uid,created_at)",
            """CREATE TRIGGER IF NOT EXISTS trg_scene_draft_owner_insert BEFORE INSERT ON writing_scene_drafts BEGIN
                SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid
                    JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid
                    JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.scene_uid AND p.story_uid=br.story_uid)
                THEN RAISE(ABORT,'scene draft does not belong to branch story') END; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_chapter_draft_owner_insert BEFORE INSERT ON writing_chapter_drafts BEGIN
                SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid
                    JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid
                    WHERE c.chapter_uid=NEW.chapter_uid AND p.story_uid=br.story_uid)
                THEN RAISE(ABORT,'chapter draft does not belong to branch story') END; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_scene_draft_immutable BEFORE UPDATE OF
                draft_uid,branch_uid,scene_uid,version_no,content,content_hash,source_type,source_message_uid,
                source_swipe_uid,source_revision,parent_draft_uid,reason,metadata,created_at ON writing_scene_drafts
                BEGIN SELECT RAISE(ABORT,'scene draft version content is immutable'); END""",
            """CREATE TRIGGER IF NOT EXISTS trg_chapter_draft_immutable BEFORE UPDATE OF
                draft_uid,branch_uid,chapter_uid,version_no,content,content_hash,source_type,source_message_uid,
                source_swipe_uid,source_revision,parent_draft_uid,reason,metadata,created_at ON writing_chapter_drafts
                BEGIN SELECT RAISE(ABORT,'chapter draft version content is immutable'); END""",
            "CREATE TRIGGER IF NOT EXISTS trg_scene_draft_no_delete BEFORE DELETE ON writing_scene_drafts BEGIN SELECT RAISE(ABORT,'scene draft versions cannot be deleted'); END",
            "CREATE TRIGGER IF NOT EXISTS trg_chapter_draft_no_delete BEFORE DELETE ON writing_chapter_drafts BEGIN SELECT RAISE(ABORT,'chapter draft versions cannot be deleted'); END",
            """CREATE TRIGGER IF NOT EXISTS trg_writing_accept_scene_insert BEFORE INSERT ON writing_object_state
                WHEN NEW.accepted_draft_uid IS NOT NULL AND NEW.object_type='scene' BEGIN
                SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scene_drafts d WHERE d.branch_uid=NEW.branch_uid
                    AND d.scene_uid=NEW.object_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
                THEN RAISE(ABORT,'accepted scene draft pointer mismatch') END; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_writing_accept_chapter_insert BEFORE INSERT ON writing_object_state
                WHEN NEW.accepted_draft_uid IS NOT NULL AND NEW.object_type='chapter' BEGIN
                SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_chapter_drafts d WHERE d.branch_uid=NEW.branch_uid
                    AND d.chapter_uid=NEW.object_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
                THEN RAISE(ABORT,'accepted chapter draft pointer mismatch') END; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_writing_accept_scene_update BEFORE UPDATE OF accepted_draft_uid,branch_uid,object_type,object_uid
                ON writing_object_state WHEN NEW.accepted_draft_uid IS NOT NULL AND NEW.object_type='scene' BEGIN
                SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scene_drafts d WHERE d.branch_uid=NEW.branch_uid
                    AND d.scene_uid=NEW.object_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
                THEN RAISE(ABORT,'accepted scene draft pointer mismatch') END; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_writing_accept_chapter_update BEFORE UPDATE OF accepted_draft_uid,branch_uid,object_type,object_uid
                ON writing_object_state WHEN NEW.accepted_draft_uid IS NOT NULL AND NEW.object_type='chapter' BEGIN
                SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_chapter_drafts d WHERE d.branch_uid=NEW.branch_uid
                    AND d.chapter_uid=NEW.object_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
                THEN RAISE(ABORT,'accepted chapter draft pointer mismatch') END; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_writing_audit_owner_insert BEFORE INSERT ON writing_audit BEGIN
                SELECT CASE
                WHEN NEW.object_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid
                    JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid
                    JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.object_uid AND p.story_uid=br.story_uid)
                    THEN RAISE(ABORT,'audit scene does not belong to branch story')
                WHEN NEW.object_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid
                    JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid
                    WHERE c.chapter_uid=NEW.object_uid AND p.story_uid=br.story_uid)
                    THEN RAISE(ABORT,'audit chapter does not belong to branch story') END; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_scene_draft_status_transition BEFORE UPDATE OF status ON writing_scene_drafts
                WHEN NEW.status<>OLD.status BEGIN
                SELECT CASE WHEN NOT ((OLD.status='candidate' AND NEW.status IN ('review','accepted','rejected'))
                    OR (OLD.status='review' AND NEW.status IN ('accepted','rejected'))
                    OR (OLD.status='accepted' AND NEW.status='archived'))
                    THEN RAISE(ABORT,'invalid scene draft status transition') END;
                SELECT CASE WHEN NEW.status='archived' AND EXISTS
                    (SELECT 1 FROM writing_object_state WHERE accepted_draft_uid=OLD.draft_uid)
                    THEN RAISE(ABORT,'cannot archive the currently accepted scene draft') END;
                SELECT CASE WHEN NEW.status='accepted' AND NEW.accepted_at IS NULL
                    THEN RAISE(ABORT,'accepted scene draft requires accepted_at') END;
            END""",
            """CREATE TRIGGER IF NOT EXISTS trg_chapter_draft_status_transition BEFORE UPDATE OF status ON writing_chapter_drafts
                WHEN NEW.status<>OLD.status BEGIN
                SELECT CASE WHEN NOT ((OLD.status='candidate' AND NEW.status IN ('review','accepted','rejected'))
                    OR (OLD.status='review' AND NEW.status IN ('accepted','rejected'))
                    OR (OLD.status='accepted' AND NEW.status='archived'))
                    THEN RAISE(ABORT,'invalid chapter draft status transition') END;
                SELECT CASE WHEN NEW.status='archived' AND EXISTS
                    (SELECT 1 FROM writing_object_state WHERE accepted_draft_uid=OLD.draft_uid)
                    THEN RAISE(ABORT,'cannot archive the currently accepted chapter draft') END;
                SELECT CASE WHEN NEW.status='accepted' AND NEW.accepted_at IS NULL
                    THEN RAISE(ABORT,'accepted chapter draft requires accepted_at') END;
            END""",
            "CREATE TRIGGER IF NOT EXISTS trg_writing_audit_immutable_update BEFORE UPDATE ON writing_audit BEGIN SELECT RAISE(ABORT,'writing audit is append-only'); END",
            "CREATE TRIGGER IF NOT EXISTS trg_writing_audit_immutable_delete BEFORE DELETE ON writing_audit BEGIN SELECT RAISE(ABORT,'writing audit is append-only'); END"
        ]
        for statement in statements:
            self.db.exec(statement)

    def _mig_0118(self):
        """Branch-local character arc planning, independent of shared Canon."""
        self.db.exec(
            "CREATE TABLE IF NOT EXISTS writing_character_arcs ("
            "branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,"
            "character_uid TEXT NOT NULL CHECK(length(trim(character_uid)) BETWEEN 1 AND 200),"
            "ghost TEXT NOT NULL DEFAULT '', lie TEXT NOT NULL DEFAULT '', truth TEXT NOT NULL DEFAULT '',"
            "want TEXT NOT NULL DEFAULT '', need TEXT NOT NULL DEFAULT '',"
            "scope TEXT NOT NULL DEFAULT 'mutable' CHECK(scope='mutable'),"
            "provenance TEXT NOT NULL DEFAULT 'author' CHECK(provenance IN ('author','imported')),"
            "version INTEGER NOT NULL DEFAULT 1 CHECK(version>=1),"
            "lifecycle_state TEXT NOT NULL DEFAULT 'active' CHECK(lifecycle_state IN ('active','inactive')),"
            "created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,"
            "PRIMARY KEY(branch_uid,character_uid))")
        self.db.exec(
            "CREATE INDEX IF NOT EXISTS idx_writing_character_arcs_branch "
            "ON writing_character_arcs(branch_uid,lifecycle_state,character_uid)")

    def _mig_0119(self):
        """Audited Quick Idea archive/restore; preserve Freeform audit history.

        SQLite cannot ALTER a CHECK constraint. Rebuild only the audit table
        (it has no inbound foreign keys), copy every existing row, then restore
        its index and append-only triggers. The draft status trigger is widened
        so archive/restore requires the matching latest audit event.
        """
        audit_sql = self.db.query(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='writing_freeform_audit'")
        if not audit_sql:
            raise StorageError("migration 0.1.19: writing_freeform_audit is missing")
        definition = audit_sql[0]["sql"] or ""
        if "'archived'" not in definition or "'restored'" not in definition:
            self.db.exec("DROP INDEX IF EXISTS idx_freeform_audit_branch_document")
            self.db.exec("DROP TRIGGER IF EXISTS trg_freeform_audit_immutable_update")
            self.db.exec("DROP TRIGGER IF EXISTS trg_freeform_audit_immutable_delete")
            # The status trigger queries the audit table; remove it before the
            # table swap so SQLite never leaves a live trigger with a missing ref.
            self.db.exec("DROP TRIGGER IF EXISTS trg_freeform_draft_status_transition")
            self.db.exec(
                "CREATE TABLE writing_freeform_audit_new ("
                "audit_uid TEXT PRIMARY KEY,"
                "branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,"
                "document_uid TEXT NOT NULL REFERENCES writing_freeform_documents(document_uid) ON DELETE RESTRICT,"
                "draft_uid TEXT,"
                "action TEXT NOT NULL CHECK(action IN "
                "('document_created','candidate_created','patch_created','reviewed','rejected','accepted','fork_baseline','archived','restored')),"
                "before_hash TEXT, after_hash TEXT, reason TEXT NOT NULL DEFAULT '',"
                "actor TEXT NOT NULL DEFAULT 'user',"
                "source_message_uid TEXT, source_swipe_uid TEXT, source_revision INTEGER,"
                "is_baseline INTEGER NOT NULL DEFAULT 0 CHECK(is_baseline IN (0,1)),"
                "created_at INTEGER NOT NULL,"
                "FOREIGN KEY(branch_uid,document_uid,draft_uid) "
                "REFERENCES writing_freeform_drafts(branch_uid,document_uid,draft_uid) ON DELETE RESTRICT)")
            self.db.exec(
                "INSERT INTO writing_freeform_audit_new "
                "(audit_uid,branch_uid,document_uid,draft_uid,action,before_hash,after_hash,reason,actor,"
                "source_message_uid,source_swipe_uid,source_revision,is_baseline,created_at) "
                "SELECT audit_uid,branch_uid,document_uid,draft_uid,action,before_hash,after_hash,reason,actor,"
                "source_message_uid,source_swipe_uid,source_revision,is_baseline,created_at "
                "FROM writing_freeform_audit")
            self.db.exec("DROP TABLE writing_freeform_audit")
            self.db.exec("ALTER TABLE writing_freeform_audit_new RENAME TO writing_freeform_audit")
        self.db.exec(
            "CREATE INDEX IF NOT EXISTS idx_freeform_audit_branch_document "
            "ON writing_freeform_audit(branch_uid,document_uid,created_at)")
        self.db.exec(
            "CREATE TRIGGER IF NOT EXISTS trg_freeform_audit_immutable_update "
            "BEFORE UPDATE ON writing_freeform_audit BEGIN "
            "SELECT RAISE(ABORT,'freeform audit is append-only'); END")
        self.db.exec(
            "CREATE TRIGGER IF NOT EXISTS trg_freeform_audit_immutable_delete "
            "BEFORE DELETE ON writing_freeform_audit BEGIN "
            "SELECT RAISE(ABORT,'freeform audit is append-only'); END")
        self.db.exec("DROP TRIGGER IF EXISTS trg_freeform_draft_status_transition")
        self.db.exec(
            "CREATE TRIGGER trg_freeform_draft_status_transition "
            "BEFORE UPDATE OF status ON writing_freeform_drafts "
            "WHEN NEW.status<>OLD.status BEGIN "
            "SELECT CASE WHEN NOT ("
            "(OLD.status='candidate' AND NEW.status IN ('review','accepted','rejected','archived')) "
            "OR (OLD.status='review' AND NEW.status IN ('accepted','rejected','archived')) "
            "OR (OLD.status='accepted' AND NEW.status='archived') "
            "OR (OLD.status='archived' AND NEW.status='candidate')) "
            "THEN RAISE(ABORT,'invalid freeform draft status transition') END; "
            "SELECT CASE WHEN NEW.status='archived' AND EXISTS "
            "(SELECT 1 FROM writing_freeform_state WHERE accepted_draft_uid=OLD.draft_uid) "
            "THEN RAISE(ABORT,'cannot archive the currently accepted freeform draft') END; "
            "SELECT CASE WHEN OLD.status IN ('candidate','review') AND NEW.status='archived' "
            "AND COALESCE((SELECT action FROM writing_freeform_audit WHERE draft_uid=OLD.draft_uid "
            "ORDER BY created_at DESC,audit_uid DESC LIMIT 1),'')<>'archived' "
            "THEN RAISE(ABORT,'archive requires an append-only archive audit event') END; "
            "SELECT CASE WHEN OLD.status='archived' AND NEW.status='candidate' "
            "AND COALESCE((SELECT action FROM writing_freeform_audit WHERE draft_uid=OLD.draft_uid "
            "ORDER BY created_at DESC,audit_uid DESC LIMIT 1),'')<>'restored' "
            "THEN RAISE(ABORT,'restore requires an append-only restore audit event') END; "
            "SELECT CASE WHEN NEW.status='accepted' AND NEW.accepted_at IS NULL "
            "THEN RAISE(ABORT,'accepted freeform draft requires accepted_at') END; "
            "END")
        fk_errors = self.db.query("PRAGMA foreign_key_check")
        if fk_errors:
            raise StorageError("foreign_key_check failed after freeform audit migration: %d violation(s)" % len(fk_errors))

    def _mig_0123(self):
        """Durable, Candidate-scoped memory extraction outbox (no provider work here)."""
        statements = [
            """CREATE TABLE IF NOT EXISTS memory_outbox (
                task_uid TEXT PRIMARY KEY,
                replay_of_task_uid TEXT REFERENCES memory_outbox(task_uid) ON DELETE RESTRICT,
                replay_actor TEXT NOT NULL DEFAULT '',
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                source_message_uid TEXT NOT NULL REFERENCES messages(message_uid) ON DELETE RESTRICT,
                source_swipe_uid TEXT NOT NULL CHECK(length(trim(source_swipe_uid)) BETWEEN 1 AND 200),
                source_revision INTEGER NOT NULL CHECK(source_revision >= 1),
                source_content_hash TEXT NOT NULL CHECK(length(source_content_hash)=64),
                source_state_version INTEGER NOT NULL CHECK(source_state_version >= 0),
                task_type TEXT NOT NULL CHECK(task_type='extract_proposals_from_candidate'),
                task_schema_version INTEGER NOT NULL DEFAULT 1 CHECK(task_schema_version=1),
                result_schema_version INTEGER NOT NULL DEFAULT 1 CHECK(result_schema_version=1),
                target_type TEXT NOT NULL CHECK(target_type IN ('freeform','scene','chapter')),
                target_uid TEXT NOT NULL CHECK(length(trim(target_uid)) BETWEEN 1 AND 200),
                source_draft_uid TEXT NOT NULL CHECK(length(trim(source_draft_uid)) BETWEEN 1 AND 200),
                source_draft_hash TEXT NOT NULL CHECK(length(source_draft_hash)=64),
                profile_id TEXT NOT NULL CHECK(length(trim(profile_id)) BETWEEN 1 AND 120),
                profile_version TEXT NOT NULL CHECK(length(trim(profile_version)) BETWEEN 1 AND 80),
                idempotency_key TEXT NOT NULL UNIQUE CHECK(length(idempotency_key)=64),
                input_payload TEXT NOT NULL CHECK(json_valid(input_payload)=1 AND length(CAST(input_payload AS BLOB))<=262144),
                input_hash TEXT NOT NULL CHECK(length(input_hash)=64),
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending','leased','retry_wait','completed','cancelled','quarantined')),
                attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 5),
                max_attempts INTEGER NOT NULL DEFAULT 5 CHECK(max_attempts=5),
                available_at INTEGER NOT NULL,
                lease_token TEXT,
                lease_expires_at INTEGER,
                hard_deadline_at INTEGER,
                heartbeat_at INTEGER,
                result_payload TEXT CHECK(result_payload IS NULL OR
                    (json_valid(result_payload)=1 AND length(CAST(result_payload AS BLOB))<=131072)),
                result_hash TEXT CHECK(result_hash IS NULL OR length(result_hash)=64),
                last_error TEXT NOT NULL DEFAULT '',
                quarantine_reason TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                completed_at INTEGER,
                cancelled_at INTEGER,
                CHECK(replay_of_task_uid IS NULL OR replay_of_task_uid<>task_uid),
                CHECK((replay_of_task_uid IS NULL AND replay_actor='') OR
                      (replay_of_task_uid IS NOT NULL AND length(trim(replay_actor))>0)),
                CHECK((status='leased' AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL
                       AND hard_deadline_at IS NOT NULL AND heartbeat_at IS NOT NULL
                       AND lease_expires_at<=hard_deadline_at)
                   OR (status<>'leased' AND lease_token IS NULL AND lease_expires_at IS NULL
                       AND hard_deadline_at IS NULL AND heartbeat_at IS NULL)),
                CHECK((result_payload IS NULL AND result_hash IS NULL) OR (result_payload IS NOT NULL AND result_hash IS NOT NULL)),
                CHECK(status<>'completed' OR (result_payload IS NOT NULL AND result_hash IS NOT NULL AND completed_at IS NOT NULL)),
                CHECK(status<>'cancelled' OR cancelled_at IS NOT NULL),
                CHECK(status<>'quarantined' OR length(trim(quarantine_reason))>0)
            )""",
            "CREATE INDEX IF NOT EXISTS idx_memory_outbox_claim ON memory_outbox(status,available_at,created_at,task_uid)",
            "CREATE INDEX IF NOT EXISTS idx_memory_outbox_lease ON memory_outbox(status,lease_expires_at)",
            "CREATE INDEX IF NOT EXISTS idx_memory_outbox_source ON memory_outbox(branch_uid,source_message_uid,source_swipe_uid,source_revision,status)",
            "CREATE INDEX IF NOT EXISTS idx_memory_outbox_branch_status ON memory_outbox(branch_uid,status,created_at)",
            "CREATE INDEX IF NOT EXISTS idx_memory_outbox_replay ON memory_outbox(replay_of_task_uid,created_at)",
            """CREATE TRIGGER IF NOT EXISTS trg_memory_outbox_source_owner_insert
            BEFORE INSERT ON memory_outbox BEGIN
                SELECT CASE WHEN NOT EXISTS (
                    SELECT 1 FROM messages m
                    WHERE m.message_uid=NEW.source_message_uid AND m.branch_uid=NEW.branch_uid
                          AND m.current_revision=NEW.source_revision
                          AND m.current_swipe_uid=NEW.source_swipe_uid
                          AND m.content_hash=NEW.source_content_hash
                    ) THEN RAISE(ABORT,'outbox source message does not belong to branch') END;
                SELECT CASE WHEN NOT EXISTS (
                    SELECT 1 FROM branches b WHERE b.branch_uid=NEW.branch_uid AND b.state_version=NEW.source_state_version
                ) THEN RAISE(ABORT,'outbox source branch state version is stale') END;
                SELECT CASE WHEN
                    (NEW.target_type='freeform' AND NOT EXISTS (
                        SELECT 1 FROM writing_freeform_drafts d
                        WHERE d.draft_uid=NEW.source_draft_uid AND d.branch_uid=NEW.branch_uid
                          AND d.document_uid=NEW.target_uid AND d.status<>'rejected' AND d.source_message_uid=NEW.source_message_uid
                          AND d.source_swipe_uid=NEW.source_swipe_uid AND d.source_revision=NEW.source_revision
                          AND d.content_hash=NEW.source_draft_hash))
                    OR (NEW.target_type='scene' AND NOT EXISTS (
                        SELECT 1 FROM writing_scene_drafts d
                        WHERE d.draft_uid=NEW.source_draft_uid AND d.branch_uid=NEW.branch_uid
                          AND d.scene_uid=NEW.target_uid AND d.status<>'rejected' AND d.source_message_uid=NEW.source_message_uid
                          AND d.source_swipe_uid=NEW.source_swipe_uid AND d.source_revision=NEW.source_revision
                          AND d.content_hash=NEW.source_draft_hash))
                    OR (NEW.target_type='chapter' AND NOT EXISTS (
                        SELECT 1 FROM writing_chapter_drafts d
                        WHERE d.draft_uid=NEW.source_draft_uid AND d.branch_uid=NEW.branch_uid
                          AND d.chapter_uid=NEW.target_uid AND d.status<>'rejected' AND d.source_message_uid=NEW.source_message_uid
                          AND d.source_swipe_uid=NEW.source_swipe_uid AND d.source_revision=NEW.source_revision
                          AND d.content_hash=NEW.source_draft_hash))
                THEN RAISE(ABORT,'outbox source Candidate does not match branch, target and hash') END;
            END""",
            """CREATE TRIGGER IF NOT EXISTS trg_memory_outbox_identity_immutable
            BEFORE UPDATE OF task_uid,replay_of_task_uid,replay_actor,branch_uid,source_message_uid,source_swipe_uid,source_revision,
             source_content_hash,source_state_version,task_type,task_schema_version,result_schema_version,
             target_type,target_uid,source_draft_uid,source_draft_hash,profile_id,profile_version,
             idempotency_key,input_payload,input_hash,created_at ON memory_outbox
            BEGIN SELECT RAISE(ABORT,'memory outbox task identity is immutable'); END""",
            """CREATE TRIGGER IF NOT EXISTS trg_memory_outbox_status_transition
            BEFORE UPDATE OF status ON memory_outbox WHEN NEW.status<>OLD.status BEGIN
                SELECT CASE WHEN NOT (
                    (OLD.status='pending' AND NEW.status IN ('leased','cancelled','quarantined')) OR
                    (OLD.status='retry_wait' AND NEW.status IN ('leased','cancelled','quarantined')) OR
                    (OLD.status='leased' AND NEW.status IN ('retry_wait','completed','cancelled','quarantined'))
                ) THEN RAISE(ABORT,'invalid memory outbox status transition') END;
            END""",
            """CREATE TRIGGER IF NOT EXISTS trg_memory_outbox_terminal_immutable
            BEFORE UPDATE ON memory_outbox WHEN OLD.status IN ('completed','cancelled','quarantined')
            BEGIN SELECT RAISE(ABORT,'terminal memory outbox task is immutable'); END""",
        ]
        for statement in statements:
            self.db.exec(statement)
        fk_errors = self.db.query("PRAGMA foreign_key_check")
        if fk_errors:
            raise StorageError("foreign_key_check failed after memory outbox migration: %d violation(s)" % len(fk_errors))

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


    def _mig_0120(self):
        """Persist append-only audit and stable mapping for Ledger cherry-picks."""
        self.db.exec(
            "CREATE TABLE IF NOT EXISTS cherry_pick_ledger_audit ("
            "audit_uid TEXT PRIMARY KEY,"
            "source_branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,"
            "target_branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,"
            "source_record_uid TEXT NOT NULL,"
            "target_record_uid TEXT NOT NULL,"
            "source_component_hash TEXT NOT NULL,"
            "target_record_map TEXT NOT NULL,"
            "reason TEXT NOT NULL CHECK(length(trim(reason))>0),"
            "created_at INTEGER NOT NULL,"
            "UNIQUE(source_branch_uid,target_branch_uid,source_record_uid))")
        self.db.exec(
            "CREATE INDEX IF NOT EXISTS idx_cherry_pick_ledger_audit_target "
            "ON cherry_pick_ledger_audit(target_branch_uid,created_at)")
        self.db.exec(
            "CREATE TRIGGER IF NOT EXISTS trg_cherry_pick_ledger_audit_immutable_update "
            "BEFORE UPDATE ON cherry_pick_ledger_audit BEGIN "
            "SELECT RAISE(ABORT,'Ledger cherry-pick audit is append-only'); END")
        self.db.exec(
            "CREATE TRIGGER IF NOT EXISTS trg_cherry_pick_ledger_audit_immutable_delete "
            "BEFORE DELETE ON cherry_pick_ledger_audit BEGIN "
            "SELECT RAISE(ABORT,'Ledger cherry-pick audit is append-only'); END")

    def _mig_0110(self):
        """Branch-local freeform manuscript documents, immutable candidates and acceptance."""
        statements = [
            """CREATE TABLE IF NOT EXISTS writing_freeform_documents (
                document_uid TEXT PRIMARY KEY,
                story_uid TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS writing_freeform_drafts (
                draft_uid TEXT PRIMARY KEY,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                document_uid TEXT NOT NULL REFERENCES writing_freeform_documents(document_uid) ON DELETE RESTRICT,
                version_no INTEGER NOT NULL CHECK(version_no>=1),
                content TEXT NOT NULL CHECK(length(content)>0),
                content_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'candidate'
                    CHECK(status IN ('candidate','review','accepted','rejected','archived')),
                source_type TEXT NOT NULL DEFAULT 'manual'
                    CHECK(source_type IN ('generation','manual','revision','import')),
                source_message_uid TEXT, source_swipe_uid TEXT,
                source_revision INTEGER CHECK(source_revision IS NULL OR source_revision>=1),
                parent_draft_uid TEXT, reason TEXT NOT NULL DEFAULT '',
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL, accepted_at INTEGER,
                UNIQUE(branch_uid,document_uid,version_no),
                UNIQUE(branch_uid,document_uid,draft_uid),
                FOREIGN KEY(branch_uid,document_uid,parent_draft_uid)
                    REFERENCES writing_freeform_drafts(branch_uid,document_uid,draft_uid) ON DELETE RESTRICT
            )""",
            """CREATE TABLE IF NOT EXISTS writing_freeform_state (
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                document_uid TEXT NOT NULL REFERENCES writing_freeform_documents(document_uid) ON DELETE RESTRICT,
                status TEXT NOT NULL DEFAULT 'drafting'
                    CHECK(status IN ('drafting','review','accepted','archived')),
                accepted_draft_uid TEXT,
                metadata TEXT NOT NULL DEFAULT '{}',
                updated_at INTEGER NOT NULL,
                PRIMARY KEY(branch_uid,document_uid),
                FOREIGN KEY(branch_uid,document_uid,accepted_draft_uid)
                    REFERENCES writing_freeform_drafts(branch_uid,document_uid,draft_uid) ON DELETE RESTRICT
            )""",
            """CREATE TABLE IF NOT EXISTS writing_freeform_audit (
                audit_uid TEXT PRIMARY KEY,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                document_uid TEXT NOT NULL REFERENCES writing_freeform_documents(document_uid) ON DELETE RESTRICT,
                draft_uid TEXT,
                action TEXT NOT NULL CHECK(action IN
                    ('document_created','candidate_created','patch_created','reviewed','rejected','accepted','fork_baseline')),
                before_hash TEXT, after_hash TEXT, reason TEXT NOT NULL DEFAULT '',
                actor TEXT NOT NULL DEFAULT 'user',
                source_message_uid TEXT, source_swipe_uid TEXT, source_revision INTEGER,
                is_baseline INTEGER NOT NULL DEFAULT 0 CHECK(is_baseline IN (0,1)),
                created_at INTEGER NOT NULL,
                FOREIGN KEY(branch_uid,document_uid,draft_uid)
                    REFERENCES writing_freeform_drafts(branch_uid,document_uid,draft_uid) ON DELETE RESTRICT
            )""",
            "CREATE INDEX IF NOT EXISTS idx_freeform_drafts_branch_document ON writing_freeform_drafts(branch_uid,document_uid,version_no)",
            "CREATE INDEX IF NOT EXISTS idx_freeform_audit_branch_document ON writing_freeform_audit(branch_uid,document_uid,created_at)",
            """CREATE TRIGGER IF NOT EXISTS trg_freeform_draft_owner_insert BEFORE INSERT ON writing_freeform_drafts BEGIN
                SELECT CASE WHEN NOT EXISTS (
                    SELECT 1 FROM writing_freeform_documents d JOIN branches b ON b.branch_uid=NEW.branch_uid
                    WHERE d.document_uid=NEW.document_uid AND d.story_uid=b.story_uid)
                THEN RAISE(ABORT,'freeform document does not belong to branch story') END;
            END""",
            """CREATE TRIGGER IF NOT EXISTS trg_freeform_state_owner_insert BEFORE INSERT ON writing_freeform_state BEGIN
                SELECT CASE WHEN NOT EXISTS (
                    SELECT 1 FROM writing_freeform_documents d JOIN branches b ON b.branch_uid=NEW.branch_uid
                    WHERE d.document_uid=NEW.document_uid AND d.story_uid=b.story_uid)
                THEN RAISE(ABORT,'freeform document does not belong to branch story') END;
            END""",
            """CREATE TRIGGER IF NOT EXISTS trg_freeform_draft_immutable BEFORE UPDATE OF
                draft_uid,branch_uid,document_uid,version_no,content,content_hash,source_type,
                source_message_uid,source_swipe_uid,source_revision,parent_draft_uid,reason,metadata,created_at
                ON writing_freeform_drafts BEGIN
                SELECT RAISE(ABORT,'freeform draft version content is immutable');
            END""",
            """CREATE TRIGGER IF NOT EXISTS trg_freeform_audit_immutable_update BEFORE UPDATE ON writing_freeform_audit BEGIN
                SELECT RAISE(ABORT,'freeform audit is append-only');
            END""",
            """CREATE TRIGGER IF NOT EXISTS trg_freeform_audit_immutable_delete BEFORE DELETE ON writing_freeform_audit BEGIN
                SELECT RAISE(ABORT,'freeform audit is append-only');
            END"""
        ]
        for statement in statements:
            self.db.exec(statement)


    # ---------- ветки ----------


    def _mig_0111(self):
        """Explicit Canon Proposal review/application with append-only proposal audit."""
        statements = [
            """CREATE TABLE IF NOT EXISTS writing_canon_proposals (
                proposal_uid TEXT PRIMARY KEY,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                target_type TEXT NOT NULL CHECK(target_type IN ('freeform','scene','chapter')),
                target_uid TEXT NOT NULL,
                source_draft_uid TEXT NOT NULL,
                source_hash TEXT NOT NULL,
                proposed_record TEXT NOT NULL,
                rationale TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending','approved','rejected','applied')),
                created_by TEXT NOT NULL DEFAULT 'user',
                created_at INTEGER NOT NULL,
                reviewed_by TEXT,
                review_reason TEXT NOT NULL DEFAULT '',
                reviewed_at INTEGER,
                applied_record_uid TEXT,
                applied_at INTEGER,
                UNIQUE(branch_uid,source_draft_uid,source_hash)
            )""",
            """CREATE TABLE IF NOT EXISTS writing_canon_proposal_audit (
                audit_uid TEXT PRIMARY KEY,
                proposal_uid TEXT NOT NULL REFERENCES writing_canon_proposals(proposal_uid) ON DELETE RESTRICT,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                action TEXT NOT NULL CHECK(action IN ('created','approved','rejected','applied')),
                actor TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL
            )""",
            "CREATE INDEX IF NOT EXISTS idx_canon_proposals_branch_status ON writing_canon_proposals(branch_uid,status,created_at)",
            "CREATE INDEX IF NOT EXISTS idx_canon_proposals_source ON writing_canon_proposals(branch_uid,source_draft_uid)",
            """CREATE TRIGGER IF NOT EXISTS trg_canon_proposal_immutable BEFORE UPDATE OF
                proposal_uid,branch_uid,target_type,target_uid,source_draft_uid,source_hash,
                proposed_record,rationale,created_by,created_at ON writing_canon_proposals BEGIN
                SELECT RAISE(ABORT,'Canon Proposal source and payload are immutable');
            END""",
            """CREATE TRIGGER IF NOT EXISTS trg_canon_proposal_status BEFORE UPDATE OF status ON writing_canon_proposals
            WHEN NOT ((OLD.status='pending' AND NEW.status IN ('approved','rejected')) OR
                      (OLD.status='approved' AND NEW.status='applied'))
            BEGIN SELECT RAISE(ABORT,'invalid Canon Proposal status transition'); END""",
            """CREATE TRIGGER IF NOT EXISTS trg_canon_proposal_no_delete BEFORE DELETE ON writing_canon_proposals BEGIN
                SELECT RAISE(ABORT,'Canon Proposals are retained for audit');
            END""",
            """CREATE TRIGGER IF NOT EXISTS trg_canon_proposal_audit_immutable_update
                BEFORE UPDATE ON writing_canon_proposal_audit BEGIN
                SELECT RAISE(ABORT,'Canon Proposal audit is append-only');
            END""",
            """CREATE TRIGGER IF NOT EXISTS trg_canon_proposal_audit_immutable_delete
                BEFORE DELETE ON writing_canon_proposal_audit BEGIN
                SELECT RAISE(ABORT,'Canon Proposal audit is append-only');
            END"""
        ]
        for statement in statements:
            self.db.exec(statement)

    def _mig_0112(self):
        """Add immutable branch-scoped Agent Reports; reports are not manuscript or Canon state."""
        statements = [
            """CREATE TABLE IF NOT EXISTS agent_reports (
                report_uid TEXT PRIMARY KEY,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                role_id TEXT NOT NULL CHECK(role_id IN ('planner','continuity_editor','line_editor','reader')),
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                request_uid TEXT NOT NULL UNIQUE,
                branch_state_version INTEGER NOT NULL CHECK(branch_state_version >= 0),
                target_type TEXT CHECK(target_type IS NULL OR target_type IN ('freeform','scene','chapter')),
                target_uid TEXT,
                source_draft_uid TEXT,
                source_version_no INTEGER,
                source_content_hash TEXT,
                prompt_text TEXT NOT NULL CHECK(length(prompt_text) BETWEEN 1 AND 20000),
                prompt_hash TEXT NOT NULL CHECK(length(prompt_hash)=64),
                context_source_refs TEXT NOT NULL DEFAULT '[]',
                context_stats TEXT NOT NULL DEFAULT '{}',
                report_text TEXT NOT NULL CHECK(length(report_text) BETWEEN 1 AND 300000),
                report_hash TEXT NOT NULL CHECK(length(report_hash)=64),
                created_at INTEGER NOT NULL,
                CHECK((source_draft_uid IS NULL AND source_version_no IS NULL AND source_content_hash IS NULL)
                   OR (source_draft_uid IS NOT NULL AND source_version_no IS NOT NULL
                       AND source_content_hash IS NOT NULL AND target_type IS NOT NULL AND target_uid IS NOT NULL))
            )""",
            "CREATE INDEX IF NOT EXISTS idx_agent_reports_branch_created ON agent_reports(branch_uid,created_at DESC)",
            "CREATE INDEX IF NOT EXISTS idx_agent_reports_branch_role_created ON agent_reports(branch_uid,role_id,created_at DESC)",
            """CREATE TRIGGER IF NOT EXISTS trg_agent_reports_immutable_update BEFORE UPDATE ON agent_reports
               BEGIN SELECT RAISE(ABORT,'Agent Reports are immutable'); END""",
            """CREATE TRIGGER IF NOT EXISTS trg_agent_reports_immutable_delete BEFORE DELETE ON agent_reports
               BEGIN SELECT RAISE(ABORT,'Agent Reports are retained for audit'); END"""
        ]
        for statement in statements:
            self.db.exec(statement)

    def _mig_0113(self):
        """Bring Freeform drafts to parity with scene/chapter drafts (defense-in-depth).

        Adds no-delete, a strict status machine and accepted-pointer validation so
        freeform candidates cannot be deleted or accepted from a rejected state and
        the accepted pointer always resolves to an accepted draft.
        """
        statements = [
            """CREATE TRIGGER IF NOT EXISTS trg_freeform_draft_no_delete BEFORE DELETE ON writing_freeform_drafts
               BEGIN SELECT RAISE(ABORT,'freeform draft versions cannot be deleted'); END""",
            """CREATE TRIGGER IF NOT EXISTS trg_freeform_draft_status_transition BEFORE UPDATE OF status ON writing_freeform_drafts
               WHEN NEW.status<>OLD.status BEGIN
               SELECT CASE WHEN NOT ((OLD.status='candidate' AND NEW.status IN ('review','accepted','rejected'))
                   OR (OLD.status='review' AND NEW.status IN ('accepted','rejected'))
                   OR (OLD.status='accepted' AND NEW.status='archived'))
                   THEN RAISE(ABORT,'invalid freeform draft status transition') END;
               SELECT CASE WHEN NEW.status='archived' AND EXISTS
                   (SELECT 1 FROM writing_freeform_state WHERE accepted_draft_uid=OLD.draft_uid)
                   THEN RAISE(ABORT,'cannot archive the currently accepted freeform draft') END;
               SELECT CASE WHEN NEW.status='accepted' AND NEW.accepted_at IS NULL
                   THEN RAISE(ABORT,'accepted freeform draft requires accepted_at') END;
               END""",
            """CREATE TRIGGER IF NOT EXISTS trg_writing_accept_freeform_insert BEFORE INSERT ON writing_freeform_state
               WHEN NEW.accepted_draft_uid IS NOT NULL BEGIN
               SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_freeform_drafts d WHERE d.branch_uid=NEW.branch_uid
                   AND d.document_uid=NEW.document_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
               THEN RAISE(ABORT,'accepted freeform draft pointer mismatch') END; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_writing_accept_freeform_update BEFORE UPDATE OF accepted_draft_uid,branch_uid,document_uid
               ON writing_freeform_state WHEN NEW.accepted_draft_uid IS NOT NULL BEGIN
               SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_freeform_drafts d WHERE d.branch_uid=NEW.branch_uid
                   AND d.document_uid=NEW.document_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
               THEN RAISE(ABORT,'accepted freeform draft pointer mismatch') END; END""",
        ]
        for statement in statements:
            self.db.exec(statement)

    def _mig_0114(self):
        """Full-text narrative index (FTS5) with branch/lifecycle-scoped sync triggers.

        The index is derived state: it never participates in integrity hashing and
        its triggers only touch fts_narrative, never branches.state_version. POV ACL
        is enforced at query time in SearchMixin, not in SQL.
        """
        statements = [
            """CREATE VIRTUAL TABLE IF NOT EXISTS fts_narrative USING fts5(
                branch_uid UNINDEXED,
                source_kind UNINDEXED,
                source_uid UNINDEXED,
                parent_uid UNINDEXED,
                title,
                body,
                tokenize = 'unicode61 remove_diacritics 2'
            )""",
            # scene drafts
            """CREATE TRIGGER IF NOT EXISTS trg_fts_scene_draft_insert AFTER INSERT ON writing_scene_drafts
               WHEN NEW.status='accepted' BEGIN
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               VALUES(NEW.branch_uid,'scene_draft',NEW.draft_uid,NEW.scene_uid,'',NEW.content);
               END""",
            """CREATE TRIGGER IF NOT EXISTS trg_fts_scene_draft_update AFTER UPDATE OF status ON writing_scene_drafts
               WHEN NEW.status='accepted' OR OLD.status='accepted' BEGIN
               DELETE FROM fts_narrative WHERE source_kind='scene_draft' AND source_uid=NEW.draft_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'scene_draft',NEW.draft_uid,NEW.scene_uid,'',NEW.content
               WHERE NEW.status='accepted';
               END""",
            # chapter drafts
            """CREATE TRIGGER IF NOT EXISTS trg_fts_chapter_draft_insert AFTER INSERT ON writing_chapter_drafts
               WHEN NEW.status='accepted' BEGIN
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               VALUES(NEW.branch_uid,'chapter_draft',NEW.draft_uid,NEW.chapter_uid,'',NEW.content);
               END""",
            """CREATE TRIGGER IF NOT EXISTS trg_fts_chapter_draft_update AFTER UPDATE OF status ON writing_chapter_drafts
               WHEN NEW.status='accepted' OR OLD.status='accepted' BEGIN
               DELETE FROM fts_narrative WHERE source_kind='chapter_draft' AND source_uid=NEW.draft_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'chapter_draft',NEW.draft_uid,NEW.chapter_uid,'',NEW.content
               WHERE NEW.status='accepted';
               END""",
            # freeform drafts
            """CREATE TRIGGER IF NOT EXISTS trg_fts_freeform_draft_insert AFTER INSERT ON writing_freeform_drafts
               WHEN NEW.status='accepted' BEGIN
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               VALUES(NEW.branch_uid,'freeform_draft',NEW.draft_uid,NEW.document_uid,'',NEW.content);
               END""",
            """CREATE TRIGGER IF NOT EXISTS trg_fts_freeform_draft_update AFTER UPDATE OF status ON writing_freeform_drafts
               WHEN NEW.status='accepted' OR OLD.status='accepted' BEGIN
               DELETE FROM fts_narrative WHERE source_kind='freeform_draft' AND source_uid=NEW.draft_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'freeform_draft',NEW.draft_uid,NEW.document_uid,'',NEW.content
               WHERE NEW.status='accepted';
               END""",
            # scene notes
            """CREATE TRIGGER IF NOT EXISTS trg_fts_scene_note_insert AFTER INSERT ON writing_scene_notes
               WHEN NEW.lifecycle_state='active' BEGIN
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               VALUES(NEW.branch_uid,'scene_note',NEW.note_uid,NEW.scene_uid,NEW.note_type,NEW.content);
               END""",
            """CREATE TRIGGER IF NOT EXISTS trg_fts_scene_note_update AFTER UPDATE OF lifecycle_state,content ON writing_scene_notes
               BEGIN
               DELETE FROM fts_narrative WHERE source_kind='scene_note' AND source_uid=NEW.note_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'scene_note',NEW.note_uid,NEW.scene_uid,NEW.note_type,NEW.content
               WHERE NEW.lifecycle_state='active';
               END""",
            # ledger
            """CREATE TRIGGER IF NOT EXISTS trg_fts_ledger_insert AFTER INSERT ON ledger
               WHEN NEW.lifecycle_state='active' AND NEW.assertion_status='active' BEGIN
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               VALUES(NEW.branch_uid,'ledger',NEW.record_uid,NEW.rec_type,NEW.field_path,NEW.now_value);
               END""",
            """CREATE TRIGGER IF NOT EXISTS trg_fts_ledger_update AFTER UPDATE OF lifecycle_state,assertion_status,now_value ON ledger
               BEGIN
               DELETE FROM fts_narrative WHERE source_kind='ledger' AND source_uid=NEW.record_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'ledger',NEW.record_uid,NEW.rec_type,NEW.field_path,NEW.now_value
               WHERE NEW.lifecycle_state='active' AND NEW.assertion_status='active';
               END""",
        ]
        for statement in statements:
            self.db.exec(statement)
        # One-time backfill so existing databases get a populated index.
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'scene_draft',draft_uid,scene_uid,'',content FROM writing_scene_drafts WHERE status='accepted'")
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'chapter_draft',draft_uid,chapter_uid,'',content FROM writing_chapter_drafts WHERE status='accepted'")
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'freeform_draft',draft_uid,document_uid,'',content FROM writing_freeform_drafts WHERE status='accepted'")
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'scene_note',note_uid,scene_uid,note_type,content FROM writing_scene_notes WHERE lifecycle_state='active'")
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'ledger',record_uid,rec_type,field_path,now_value FROM ledger "
            "WHERE lifecycle_state='active' AND assertion_status='active'")

    def _mig_0115(self):
        """Harden the FTS index: prefix index for speed and AFTER DELETE sync for purge.

        Rebuilds fts_narrative with ``prefix='2 3 4'`` so short-prefix queries do
        not scan the whole term B-tree, and adds AFTER DELETE triggers so a future
        physical purge of inactive rows also cleans the index (soft-delete is
        already covered by the AFTER UPDATE triggers from _mig_0114).
        """
        self.db.exec("DROP TABLE IF EXISTS fts_narrative")
        self.db.exec(
            "CREATE VIRTUAL TABLE fts_narrative USING fts5("
            "branch_uid UNINDEXED, source_kind UNINDEXED, source_uid UNINDEXED, parent_uid UNINDEXED, "
            "title, body, tokenize = 'unicode61 remove_diacritics 2', prefix='2 3 4')")
        statements = [
            """CREATE TRIGGER IF NOT EXISTS trg_fts_scene_draft_delete AFTER DELETE ON writing_scene_drafts
               BEGIN DELETE FROM fts_narrative WHERE source_kind='scene_draft' AND source_uid=OLD.draft_uid; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_fts_chapter_draft_delete AFTER DELETE ON writing_chapter_drafts
               BEGIN DELETE FROM fts_narrative WHERE source_kind='chapter_draft' AND source_uid=OLD.draft_uid; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_fts_freeform_draft_delete AFTER DELETE ON writing_freeform_drafts
               BEGIN DELETE FROM fts_narrative WHERE source_kind='freeform_draft' AND source_uid=OLD.draft_uid; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_fts_scene_note_delete AFTER DELETE ON writing_scene_notes
               BEGIN DELETE FROM fts_narrative WHERE source_kind='scene_note' AND source_uid=OLD.note_uid; END""",
            """CREATE TRIGGER IF NOT EXISTS trg_fts_ledger_delete AFTER DELETE ON ledger
               BEGIN DELETE FROM fts_narrative WHERE source_kind='ledger' AND source_uid=OLD.record_uid; END""",
        ]
        for statement in statements:
            self.db.exec(statement)
        # Repopulate the rebuilt index from current active/accepted rows.
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'scene_draft',draft_uid,scene_uid,'',content FROM writing_scene_drafts WHERE status='accepted'")
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'chapter_draft',draft_uid,chapter_uid,'',content FROM writing_chapter_drafts WHERE status='accepted'")
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'freeform_draft',draft_uid,document_uid,'',content FROM writing_freeform_drafts WHERE status='accepted'")
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'scene_note',note_uid,scene_uid,note_type,content FROM writing_scene_notes WHERE lifecycle_state='active'")
        self.db.exec(
            "INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body) "
            "SELECT branch_uid,'ledger',record_uid,rec_type,field_path,now_value FROM ledger "
            "WHERE lifecycle_state='active' AND assertion_status='active'")

    def _mig_0116(self):
        """Widen the writing_audit action CHECK with scene_split/scene_merge.

        Phase 7 slice 5 (Split/Merge Scene) audits structural scene surgery
        through writing_audit. SQLite cannot ALTER a CHECK constraint, so the
        table is rebuilt inside the migration transaction. SQLite ignores
        PRAGMA foreign_keys changes while a transaction is active; enforcement
        therefore remains ON. This table has no inbound foreign-key references
        (covered by the migration regression), and foreign_key_check remains
        the mandatory post-rebuild integrity gate.
        """
        try:
            self.db.exec("DROP INDEX IF EXISTS idx_writing_audit_branch_object")
            self.db.exec("DROP TRIGGER IF EXISTS trg_writing_audit_owner_insert")
            self.db.exec("DROP TRIGGER IF EXISTS trg_writing_audit_immutable_update")
            self.db.exec("DROP TRIGGER IF EXISTS trg_writing_audit_immutable_delete")
            self.db.exec(
                "CREATE TABLE writing_audit_new ("
                "audit_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,"
                " object_type TEXT NOT NULL CHECK(object_type IN ('scene','chapter')), object_uid TEXT NOT NULL,"
                " draft_uid TEXT, action TEXT NOT NULL CHECK(action IN"
                " ('candidate_created','patch_created','reviewed','rejected','accepted','fork_baseline','scene_split','scene_merge')),"
                " before_hash TEXT, after_hash TEXT, reason TEXT NOT NULL DEFAULT '',"
                " actor TEXT NOT NULL DEFAULT 'user', source_message_uid TEXT, source_swipe_uid TEXT,"
                " source_revision INTEGER, is_baseline INTEGER NOT NULL DEFAULT 0 CHECK(is_baseline IN (0,1)),"
                " created_at INTEGER NOT NULL)")
            self.db.exec(
                "INSERT INTO writing_audit_new "
                "SELECT * FROM writing_audit")
            self.db.exec("DROP TABLE writing_audit")
            self.db.exec("ALTER TABLE writing_audit_new RENAME TO writing_audit")
            self.db.exec(
                "CREATE INDEX IF NOT EXISTS idx_writing_audit_branch_object "
                "ON writing_audit(branch_uid,object_type,object_uid,created_at)")
            self.db.exec(
                "CREATE TRIGGER IF NOT EXISTS trg_writing_audit_owner_insert BEFORE INSERT ON writing_audit BEGIN "
                "SELECT CASE "
                "WHEN NEW.object_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid "
                "JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid "
                "JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.object_uid AND p.story_uid=br.story_uid) "
                "THEN RAISE(ABORT,'audit scene does not belong to branch story') "
                "WHEN NEW.object_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid "
                "JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid "
                "WHERE c.chapter_uid=NEW.object_uid AND p.story_uid=br.story_uid) "
                "THEN RAISE(ABORT,'audit chapter does not belong to branch story') END; END")
            self.db.exec(
                "CREATE TRIGGER IF NOT EXISTS trg_writing_audit_immutable_update "
                "BEFORE UPDATE ON writing_audit BEGIN SELECT RAISE(ABORT,'writing audit is append-only'); END")
            self.db.exec(
                "CREATE TRIGGER IF NOT EXISTS trg_writing_audit_immutable_delete "
                "BEFORE DELETE ON writing_audit BEGIN SELECT RAISE(ABORT,'writing audit is append-only'); END")
            fk_errors = self.db.query("PRAGMA foreign_key_check")
            if fk_errors:
                raise StorageError("foreign_key_check failed after writing_audit rebuild: %d violation(s)" % len(fk_errors))
        finally:
            self.db.exec("PRAGMA foreign_keys=ON")

    def _mig_0117(self):
        """Widen the writing_audit action CHECK with chapter_moved/scene_moved.

        Phase 8 slice 8.1 (Nested Tree DnD) extends the closed action CHECK.
        The rebuild runs inside the migration transaction; SQLite ignores
        PRAGMA foreign_keys changes while a transaction is active, so FK
        enforcement remains ON. Schema-wide inbound-reference coverage proves
        writing_audit has no referencing tables, and foreign_key_check remains
        the mandatory post-rebuild integrity gate.
        """
        try:
            self.db.exec("DROP INDEX IF EXISTS idx_writing_audit_branch_object")
            self.db.exec("DROP TRIGGER IF EXISTS trg_writing_audit_owner_insert")
            self.db.exec("DROP TRIGGER IF EXISTS trg_writing_audit_immutable_update")
            self.db.exec("DROP TRIGGER IF EXISTS trg_writing_audit_immutable_delete")
            self.db.exec(
                "CREATE TABLE writing_audit_new ("
                "audit_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,"
                " object_type TEXT NOT NULL CHECK(object_type IN ('scene','chapter')), object_uid TEXT NOT NULL,"
                " draft_uid TEXT, action TEXT NOT NULL CHECK(action IN"
                " ('candidate_created','patch_created','reviewed','rejected','accepted','fork_baseline','scene_split','scene_merge','chapter_moved','scene_moved')),"
                " before_hash TEXT, after_hash TEXT, reason TEXT NOT NULL DEFAULT '',"
                " actor TEXT NOT NULL DEFAULT 'user', source_message_uid TEXT, source_swipe_uid TEXT,"
                " source_revision INTEGER, is_baseline INTEGER NOT NULL DEFAULT 0 CHECK(is_baseline IN (0,1)),"
                " created_at INTEGER NOT NULL)")
            self.db.exec(
                "INSERT INTO writing_audit_new "
                "SELECT * FROM writing_audit")
            self.db.exec("DROP TABLE writing_audit")
            self.db.exec("ALTER TABLE writing_audit_new RENAME TO writing_audit")
            self.db.exec(
                "CREATE INDEX IF NOT EXISTS idx_writing_audit_branch_object "
                "ON writing_audit(branch_uid,object_type,object_uid,created_at)")
            self.db.exec(
                "CREATE TRIGGER IF NOT EXISTS trg_writing_audit_owner_insert BEFORE INSERT ON writing_audit BEGIN "
                "SELECT CASE "
                "WHEN NEW.object_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid "
                "JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid "
                "JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.object_uid AND p.story_uid=br.story_uid) "
                "THEN RAISE(ABORT,'audit scene does not belong to branch story') "
                "WHEN NEW.object_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid "
                "JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid "
                "WHERE c.chapter_uid=NEW.object_uid AND p.story_uid=br.story_uid) "
                "THEN RAISE(ABORT,'audit chapter does not belong to branch story') END; END")
            self.db.exec(
                "CREATE TRIGGER IF NOT EXISTS trg_writing_audit_immutable_update "
                "BEFORE UPDATE ON writing_audit BEGIN SELECT RAISE(ABORT,'writing audit is append-only'); END")
            self.db.exec(
                "CREATE TRIGGER IF NOT EXISTS trg_writing_audit_immutable_delete "
                "BEFORE DELETE ON writing_audit BEGIN SELECT RAISE(ABORT,'writing audit is append-only'); END")
            fk_errors = self.db.query("PRAGMA foreign_key_check")
            if fk_errors:
                raise StorageError("foreign_key_check failed after writing_audit rebuild: %d violation(s)" % len(fk_errors))
        finally:
            self.db.exec("PRAGMA foreign_keys=ON")


    def _mig_0121(self):
        """Add append-only audit for branch-versioned Ledger dependency edges."""
        self.db.exec(
            "CREATE TABLE IF NOT EXISTS record_dep_audit ("
            "audit_uid TEXT PRIMARY KEY,"
            "branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,"
            "parent_record_uid TEXT NOT NULL REFERENCES ledger(record_uid) ON DELETE RESTRICT,"
            "child_record_uid TEXT NOT NULL REFERENCES ledger(record_uid) ON DELETE RESTRICT,"
            "action TEXT NOT NULL CHECK(action='insert'),"
            "expected_version INTEGER NOT NULL CHECK(expected_version>=0),"
            "resulting_version INTEGER NOT NULL CHECK(resulting_version=expected_version+1),"
            "reason TEXT NOT NULL CHECK(length(trim(reason))>0),"
            "created_at INTEGER NOT NULL,"
            "UNIQUE(parent_record_uid,child_record_uid,action))")
        self.db.exec("CREATE INDEX IF NOT EXISTS idx_record_dep_audit_branch_time ON record_dep_audit(branch_uid,created_at)")
        self.db.exec("CREATE TRIGGER IF NOT EXISTS trg_record_dep_audit_immutable_update BEFORE UPDATE ON record_dep_audit BEGIN SELECT RAISE(ABORT,'Ledger dependency audit is append-only'); END")
        self.db.exec("CREATE TRIGGER IF NOT EXISTS trg_record_dep_audit_immutable_delete BEFORE DELETE ON record_dep_audit BEGIN SELECT RAISE(ABORT,'Ledger dependency audit is append-only'); END")


    def _mig_0122(self):
        """Add branch-leading indexes for bounded cross-domain graph lookups."""
        statements = (
            "CREATE INDEX IF NOT EXISTS idx_entities_branch_name "
            "ON entities(branch_uid,normalized_name,entity_uid)",
            "CREATE INDEX IF NOT EXISTS idx_ledger_branch_entity_lifecycle "
            "ON ledger(branch_uid,lifecycle_state,entity_uid,record_uid)",
            "CREATE INDEX IF NOT EXISTS idx_ledger_branch_event_lifecycle "
            "ON ledger(branch_uid,lifecycle_state,ref_event_uid,record_uid)",
            "CREATE INDEX IF NOT EXISTS idx_init_branch_entity_lifecycle "
            "ON init_cards(branch_uid,lifecycle_state,entity_id,card_uid)",
            "CREATE INDEX IF NOT EXISTS idx_record_deps_child_parent "
            "ON record_deps(child_record_uid,parent_record_uid)",
        )
        for statement in statements:
            self.db.exec(statement)


    def _mig_0124(self):
        """Add immutable provider pin identity to durable memory tasks."""
        columns = {row["name"] for row in self.db.query("PRAGMA table_info(memory_outbox)")}
        for name, declaration in (
            ("provider_id", "TEXT NOT NULL DEFAULT ''"),
            ("provider_type", "TEXT NOT NULL DEFAULT ''"),
            ("model_id", "TEXT NOT NULL DEFAULT ''"),
            ("config_fingerprint", "TEXT NOT NULL DEFAULT ''"),
            ("provider_config_version", "INTEGER NOT NULL DEFAULT 0"),
            ("pin_policy", "TEXT NOT NULL DEFAULT 'legacy_unpinned'"),
        ):
            if name not in columns:
                self.db.exec("ALTER TABLE memory_outbox ADD COLUMN %s %s" % (name, declaration))
        self.db.exec("DROP TRIGGER IF EXISTS trg_memory_outbox_identity_immutable")
        self.db.exec("""CREATE TRIGGER trg_memory_outbox_identity_immutable
            BEFORE UPDATE OF task_uid,replay_of_task_uid,replay_actor,branch_uid,source_message_uid,source_swipe_uid,source_revision,
            source_content_hash,source_state_version,task_type,task_schema_version,result_schema_version,
            target_type,target_uid,source_draft_uid,source_draft_hash,profile_id,profile_version,
            provider_id,provider_type,model_id,config_fingerprint,provider_config_version,pin_policy,
            idempotency_key,input_payload,input_hash,created_at ON memory_outbox
            BEGIN SELECT RAISE(ABORT,'memory outbox task identity is immutable'); END""")


    def _mig_0125(self):
        """Add branch-scoped one-line and detailed summary projections."""
        self.db.exec("""CREATE TABLE IF NOT EXISTS memory_summaries (
            summary_uid TEXT PRIMARY KEY,
            branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
            target_type TEXT NOT NULL CHECK(target_type IN ('scene','chapter')),
            target_uid TEXT NOT NULL CHECK(length(trim(target_uid)) BETWEEN 1 AND 200),
            summary_kind TEXT NOT NULL CHECK(summary_kind IN ('one_line','detailed')),
            source_draft_uid TEXT NOT NULL,
            source_content_hash TEXT NOT NULL CHECK(length(source_content_hash)=64),
            source_state_version INTEGER NOT NULL CHECK(source_state_version>=0),
            generator_version TEXT NOT NULL CHECK(length(generator_version) BETWEEN 1 AND 80),
            profile_version TEXT NOT NULL CHECK(length(profile_version) BETWEEN 1 AND 80),
            summary_text TEXT NOT NULL CHECK(length(trim(summary_text)) BETWEEN 1 AND 24000),
            status TEXT NOT NULL DEFAULT 'ready' CHECK(status IN ('ready','stale','failed')),
            created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,
            UNIQUE(branch_uid,target_type,target_uid,summary_kind,source_draft_uid,source_content_hash)
        )""")
        self.db.exec("CREATE INDEX IF NOT EXISTS idx_memory_summaries_lookup ON memory_summaries(branch_uid,target_type,target_uid,status,summary_kind)")
        self.db.exec("""CREATE TABLE IF NOT EXISTS memory_summary_lineage (
            parent_summary_uid TEXT NOT NULL REFERENCES memory_summaries(summary_uid) ON DELETE RESTRICT,
            child_summary_uid TEXT NOT NULL REFERENCES memory_summaries(summary_uid) ON DELETE RESTRICT,
            created_at INTEGER NOT NULL,
            PRIMARY KEY(parent_summary_uid,child_summary_uid),
            CHECK(parent_summary_uid<>child_summary_uid)
        )""")
        self.db.exec("CREATE INDEX IF NOT EXISTS idx_memory_summary_lineage_child ON memory_summary_lineage(child_summary_uid,parent_summary_uid)")

    def _mig_0126(self):
        """Rebuild the outbox for typed Candidate and accepted-Draft Summary tasks."""
        for name in ("trg_memory_outbox_source_owner_insert","trg_memory_outbox_identity_immutable",
                     "trg_memory_outbox_status_transition","trg_memory_outbox_terminal_immutable"):
            self.db.exec("DROP TRIGGER IF EXISTS " + name)
        for name in ("idx_memory_outbox_claim","idx_memory_outbox_lease","idx_memory_outbox_source",
                     "idx_memory_outbox_branch_status","idx_memory_outbox_replay"):
            self.db.exec("DROP INDEX IF EXISTS " + name)
        self.db.exec("PRAGMA defer_foreign_keys=ON")
        self.db.exec("ALTER TABLE memory_outbox RENAME TO memory_outbox_0125")
        self.db.exec("""CREATE TABLE memory_outbox (
            task_uid TEXT PRIMARY KEY,
            replay_of_task_uid TEXT REFERENCES memory_outbox(task_uid) ON DELETE RESTRICT,
            replay_actor TEXT NOT NULL DEFAULT '',
            branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
            source_message_uid TEXT REFERENCES messages(message_uid) ON DELETE RESTRICT,
            source_swipe_uid TEXT CHECK(source_swipe_uid IS NULL OR length(trim(source_swipe_uid)) BETWEEN 1 AND 200),
            source_revision INTEGER CHECK(source_revision IS NULL OR source_revision>=1),
            source_content_hash TEXT NOT NULL CHECK(length(source_content_hash)=64),
            source_state_version INTEGER NOT NULL CHECK(source_state_version>=0),
            task_type TEXT NOT NULL CHECK(task_type IN ('extract_proposals_from_candidate','generate_summary')),
            task_schema_version INTEGER NOT NULL DEFAULT 1 CHECK(task_schema_version=1),
            result_schema_version INTEGER NOT NULL DEFAULT 1 CHECK(result_schema_version=1),
            target_type TEXT NOT NULL CHECK(target_type IN ('freeform','scene','chapter')),
            target_uid TEXT NOT NULL CHECK(length(trim(target_uid)) BETWEEN 1 AND 200),
            source_draft_uid TEXT NOT NULL CHECK(length(trim(source_draft_uid)) BETWEEN 1 AND 200),
            source_draft_hash TEXT NOT NULL CHECK(length(source_draft_hash)=64),
            profile_id TEXT NOT NULL CHECK(length(trim(profile_id)) BETWEEN 1 AND 120),
            profile_version TEXT NOT NULL CHECK(length(trim(profile_version)) BETWEEN 1 AND 80),
            idempotency_key TEXT NOT NULL UNIQUE CHECK(length(idempotency_key)=64),
            input_payload TEXT NOT NULL CHECK(json_valid(input_payload)=1 AND length(CAST(input_payload AS BLOB))<=262144),
            input_hash TEXT NOT NULL CHECK(length(input_hash)=64),
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','leased','retry_wait','completed','cancelled','quarantined')),
            attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 5),
            max_attempts INTEGER NOT NULL DEFAULT 5 CHECK(max_attempts=5),
            available_at INTEGER NOT NULL, lease_token TEXT, lease_expires_at INTEGER,
            hard_deadline_at INTEGER, heartbeat_at INTEGER,
            result_payload TEXT CHECK(result_payload IS NULL OR (json_valid(result_payload)=1 AND length(CAST(result_payload AS BLOB))<=131072)),
            result_hash TEXT CHECK(result_hash IS NULL OR length(result_hash)=64),
            last_error TEXT NOT NULL DEFAULT '', quarantine_reason TEXT NOT NULL DEFAULT '',
            provider_id TEXT NOT NULL DEFAULT '', provider_type TEXT NOT NULL DEFAULT '',
            model_id TEXT NOT NULL DEFAULT '', config_fingerprint TEXT NOT NULL DEFAULT '',
            provider_config_version INTEGER NOT NULL DEFAULT 0, pin_policy TEXT NOT NULL DEFAULT 'legacy_unpinned',
            created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, completed_at INTEGER, cancelled_at INTEGER,
            CHECK(replay_of_task_uid IS NULL OR replay_of_task_uid<>task_uid),
            CHECK((replay_of_task_uid IS NULL AND replay_actor='') OR (replay_of_task_uid IS NOT NULL AND length(trim(replay_actor))>0)),
            CHECK((task_type='extract_proposals_from_candidate' AND source_message_uid IS NOT NULL AND source_swipe_uid IS NOT NULL AND source_revision IS NOT NULL)
               OR (task_type='generate_summary' AND source_message_uid IS NULL AND source_swipe_uid IS NULL AND source_revision IS NULL AND target_type IN ('scene','chapter'))),
            CHECK((status='leased' AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL AND hard_deadline_at IS NOT NULL AND heartbeat_at IS NOT NULL AND lease_expires_at<=hard_deadline_at)
               OR (status<>'leased' AND lease_token IS NULL AND lease_expires_at IS NULL AND hard_deadline_at IS NULL AND heartbeat_at IS NULL)),
            CHECK((result_payload IS NULL AND result_hash IS NULL) OR (result_payload IS NOT NULL AND result_hash IS NOT NULL)),
            CHECK(status<>'completed' OR (result_payload IS NOT NULL AND result_hash IS NOT NULL AND completed_at IS NOT NULL)),
            CHECK(status<>'cancelled' OR cancelled_at IS NOT NULL),
            CHECK(status<>'quarantined' OR length(trim(quarantine_reason))>0)
        )""")
        cols = ("task_uid,replay_of_task_uid,replay_actor,branch_uid,source_message_uid,source_swipe_uid,source_revision,"
                "source_content_hash,source_state_version,task_type,task_schema_version,result_schema_version,target_type,"
                "target_uid,source_draft_uid,source_draft_hash,profile_id,profile_version,idempotency_key,input_payload,"
                "input_hash,status,attempts,max_attempts,available_at,lease_token,lease_expires_at,hard_deadline_at,heartbeat_at,"
                "result_payload,result_hash,last_error,quarantine_reason,provider_id,provider_type,model_id,config_fingerprint,"
                "provider_config_version,pin_policy,created_at,updated_at,completed_at,cancelled_at")
        self.db.exec("INSERT INTO memory_outbox ("+cols+") SELECT "+cols+" FROM memory_outbox_0125")
        self.db.exec("DROP TABLE memory_outbox_0125")
        for sql in (
            "CREATE INDEX idx_memory_outbox_claim ON memory_outbox(status,available_at,created_at,task_uid)",
            "CREATE INDEX idx_memory_outbox_lease ON memory_outbox(status,lease_expires_at)",
            "CREATE INDEX idx_memory_outbox_source ON memory_outbox(branch_uid,source_message_uid,source_swipe_uid,source_revision,status)",
            "CREATE INDEX idx_memory_outbox_branch_status ON memory_outbox(branch_uid,status,created_at)",
            "CREATE INDEX idx_memory_outbox_replay ON memory_outbox(replay_of_task_uid,created_at)"):
            self.db.exec(sql)
        self.db.exec("""CREATE TRIGGER trg_memory_outbox_source_owner_insert BEFORE INSERT ON memory_outbox BEGIN
            SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM branches b WHERE b.branch_uid=NEW.branch_uid AND b.state_version=NEW.source_state_version)
                THEN RAISE(ABORT,'outbox source branch state version is stale') END;
            SELECT CASE WHEN NEW.task_type='extract_proposals_from_candidate' AND NOT EXISTS (
                SELECT 1 FROM messages m WHERE m.message_uid=NEW.source_message_uid AND m.branch_uid=NEW.branch_uid
                AND m.current_revision=NEW.source_revision AND m.current_swipe_uid=NEW.source_swipe_uid AND m.content_hash=NEW.source_content_hash)
                THEN RAISE(ABORT,'outbox source message does not belong to branch') END;
            SELECT CASE WHEN NEW.task_type='extract_proposals_from_candidate' AND (
                (NEW.target_type='freeform' AND NOT EXISTS (SELECT 1 FROM writing_freeform_drafts d WHERE d.draft_uid=NEW.source_draft_uid
                 AND d.branch_uid=NEW.branch_uid AND d.document_uid=NEW.target_uid AND d.status<>'rejected'
                 AND d.source_message_uid=NEW.source_message_uid AND d.source_swipe_uid=NEW.source_swipe_uid
                 AND d.source_revision=NEW.source_revision AND d.content_hash=NEW.source_draft_hash))
                OR (NEW.target_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scene_drafts d WHERE d.draft_uid=NEW.source_draft_uid
                 AND d.branch_uid=NEW.branch_uid AND d.scene_uid=NEW.target_uid AND d.status<>'rejected'
                 AND d.source_message_uid=NEW.source_message_uid AND d.source_swipe_uid=NEW.source_swipe_uid
                 AND d.source_revision=NEW.source_revision AND d.content_hash=NEW.source_draft_hash))
                OR (NEW.target_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapter_drafts d WHERE d.draft_uid=NEW.source_draft_uid
                 AND d.branch_uid=NEW.branch_uid AND d.chapter_uid=NEW.target_uid AND d.status<>'rejected'
                 AND d.source_message_uid=NEW.source_message_uid AND d.source_swipe_uid=NEW.source_swipe_uid
                 AND d.source_revision=NEW.source_revision AND d.content_hash=NEW.source_draft_hash)))
                THEN RAISE(ABORT,'outbox Candidate does not match branch, target and hash') END;
            SELECT CASE WHEN NEW.task_type='generate_summary' AND NOT (
                (NEW.target_type='scene' AND EXISTS (SELECT 1 FROM writing_scene_drafts d JOIN writing_object_state s
                 ON s.branch_uid=d.branch_uid AND s.object_type='scene' AND s.object_uid=d.scene_uid
                 WHERE d.draft_uid=NEW.source_draft_uid AND d.branch_uid=NEW.branch_uid AND d.scene_uid=NEW.target_uid
                 AND d.status='accepted' AND d.content_hash=NEW.source_draft_hash AND s.accepted_draft_uid=d.draft_uid AND s.lifecycle_state='active'))
                OR (NEW.target_type='chapter' AND EXISTS (SELECT 1 FROM writing_chapter_drafts d JOIN writing_object_state s
                 ON s.branch_uid=d.branch_uid AND s.object_type='chapter' AND s.object_uid=d.chapter_uid
                 WHERE d.draft_uid=NEW.source_draft_uid AND d.branch_uid=NEW.branch_uid AND d.chapter_uid=NEW.target_uid
                 AND d.status='accepted' AND d.content_hash=NEW.source_draft_hash AND s.accepted_draft_uid=d.draft_uid AND s.lifecycle_state='active')))
                THEN RAISE(ABORT,'outbox Summary source is not current accepted Draft') END;
        END""")
        self.db.exec("""CREATE TRIGGER trg_memory_outbox_identity_immutable BEFORE UPDATE OF
            task_uid,replay_of_task_uid,replay_actor,branch_uid,source_message_uid,source_swipe_uid,source_revision,
            source_content_hash,source_state_version,task_type,task_schema_version,result_schema_version,target_type,target_uid,
            source_draft_uid,source_draft_hash,profile_id,profile_version,provider_id,provider_type,model_id,config_fingerprint,
            provider_config_version,pin_policy,idempotency_key,input_payload,input_hash,created_at ON memory_outbox
            BEGIN SELECT RAISE(ABORT,'memory outbox task identity is immutable'); END""")
        self.db.exec("""CREATE TRIGGER trg_memory_outbox_status_transition BEFORE UPDATE OF status ON memory_outbox
            WHEN NEW.status<>OLD.status BEGIN SELECT CASE WHEN NOT (
            (OLD.status='pending' AND NEW.status IN ('leased','cancelled','quarantined')) OR
            (OLD.status='retry_wait' AND NEW.status IN ('leased','cancelled','quarantined')) OR
            (OLD.status='leased' AND NEW.status IN ('retry_wait','completed','cancelled','quarantined')))
            THEN RAISE(ABORT,'invalid memory outbox status transition') END; END""")
        self.db.exec("""CREATE TRIGGER trg_memory_outbox_terminal_immutable BEFORE UPDATE ON memory_outbox
            WHEN OLD.status IN ('completed','cancelled','quarantined')
            BEGIN SELECT RAISE(ABORT,'terminal memory outbox task is immutable'); END""")
        fk_errors = self.db.query("PRAGMA foreign_key_check")
        if fk_errors: raise StorageError("foreign_key_check failed after memory outbox 0.1.26 rebuild: %d violation(s)" % len(fk_errors))


    def _mig_0127(self):
        """Allow a distinct multi-scene Chapter Summary rollup task shape."""
        for name in ("trg_memory_outbox_source_owner_insert", "trg_memory_outbox_identity_immutable",
                     "trg_memory_outbox_status_transition", "trg_memory_outbox_terminal_immutable"):
            self.db.exec("DROP TRIGGER IF EXISTS " + name)
        for name in ("idx_memory_outbox_claim", "idx_memory_outbox_lease", "idx_memory_outbox_source",
                     "idx_memory_outbox_branch_status", "idx_memory_outbox_replay"):
            self.db.exec("DROP INDEX IF EXISTS " + name)
        self.db.exec("PRAGMA defer_foreign_keys=ON")
        self.db.exec("ALTER TABLE memory_outbox RENAME TO memory_outbox_0126")
        self.db.exec("""CREATE TABLE memory_outbox (
            task_uid TEXT PRIMARY KEY,
            replay_of_task_uid TEXT REFERENCES memory_outbox(task_uid) ON DELETE RESTRICT,
            replay_actor TEXT NOT NULL DEFAULT '',
            branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
            source_message_uid TEXT REFERENCES messages(message_uid) ON DELETE RESTRICT,
            source_swipe_uid TEXT CHECK(source_swipe_uid IS NULL OR length(trim(source_swipe_uid)) BETWEEN 1 AND 200),
            source_revision INTEGER CHECK(source_revision IS NULL OR source_revision>=1),
            source_content_hash TEXT NOT NULL CHECK(length(source_content_hash)=64),
            source_state_version INTEGER NOT NULL CHECK(source_state_version>=0),
            task_type TEXT NOT NULL CHECK(task_type IN ('extract_proposals_from_candidate','generate_summary','generate_chapter_summary_rollup')),
            task_schema_version INTEGER NOT NULL DEFAULT 1 CHECK(task_schema_version=1),
            result_schema_version INTEGER NOT NULL DEFAULT 1 CHECK(result_schema_version=1),
            target_type TEXT NOT NULL CHECK(target_type IN ('freeform','scene','chapter')),
            target_uid TEXT NOT NULL CHECK(length(trim(target_uid)) BETWEEN 1 AND 200),
            source_draft_uid TEXT CHECK(source_draft_uid IS NULL OR length(trim(source_draft_uid)) BETWEEN 1 AND 200),
            source_draft_hash TEXT CHECK(source_draft_hash IS NULL OR length(source_draft_hash)=64),
            profile_id TEXT NOT NULL CHECK(length(trim(profile_id)) BETWEEN 1 AND 120),
            profile_version TEXT NOT NULL CHECK(length(trim(profile_version)) BETWEEN 1 AND 80),
            idempotency_key TEXT NOT NULL UNIQUE CHECK(length(idempotency_key)=64),
            input_payload TEXT NOT NULL CHECK(json_valid(input_payload)=1 AND length(CAST(input_payload AS BLOB))<=262144),
            input_hash TEXT NOT NULL CHECK(length(input_hash)=64),
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','leased','retry_wait','completed','cancelled','quarantined')),
            attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 5),
            max_attempts INTEGER NOT NULL DEFAULT 5 CHECK(max_attempts=5),
            available_at INTEGER NOT NULL, lease_token TEXT, lease_expires_at INTEGER,
            hard_deadline_at INTEGER, heartbeat_at INTEGER,
            result_payload TEXT CHECK(result_payload IS NULL OR (json_valid(result_payload)=1 AND length(CAST(result_payload AS BLOB))<=131072)),
            result_hash TEXT CHECK(result_hash IS NULL OR length(result_hash)=64),
            last_error TEXT NOT NULL DEFAULT '', quarantine_reason TEXT NOT NULL DEFAULT '',
            provider_id TEXT NOT NULL DEFAULT '', provider_type TEXT NOT NULL DEFAULT '',
            model_id TEXT NOT NULL DEFAULT '', config_fingerprint TEXT NOT NULL DEFAULT '',
            provider_config_version INTEGER NOT NULL DEFAULT 0, pin_policy TEXT NOT NULL DEFAULT 'legacy_unpinned',
            created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, completed_at INTEGER, cancelled_at INTEGER,
            CHECK(replay_of_task_uid IS NULL OR replay_of_task_uid<>task_uid),
            CHECK((replay_of_task_uid IS NULL AND replay_actor='') OR (replay_of_task_uid IS NOT NULL AND length(trim(replay_actor))>0)),
            CHECK((task_type='extract_proposals_from_candidate' AND source_message_uid IS NOT NULL AND source_swipe_uid IS NOT NULL AND source_revision IS NOT NULL AND source_draft_uid IS NOT NULL AND source_draft_hash IS NOT NULL)
               OR (task_type='generate_summary' AND source_message_uid IS NULL AND source_swipe_uid IS NULL AND source_revision IS NULL AND target_type IN ('scene','chapter') AND source_draft_uid IS NOT NULL AND source_draft_hash IS NOT NULL)
               OR (task_type='generate_chapter_summary_rollup' AND source_message_uid IS NULL AND source_swipe_uid IS NULL AND source_revision IS NULL AND target_type='chapter' AND source_draft_uid IS NULL AND source_draft_hash IS NULL)),
            CHECK((status='leased' AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL AND hard_deadline_at IS NOT NULL AND heartbeat_at IS NOT NULL AND lease_expires_at<=hard_deadline_at)
               OR (status<>'leased' AND lease_token IS NULL AND lease_expires_at IS NULL AND hard_deadline_at IS NULL AND heartbeat_at IS NULL)),
            CHECK((result_payload IS NULL AND result_hash IS NULL) OR (result_payload IS NOT NULL AND result_hash IS NOT NULL)),
            CHECK(status<>'completed' OR (result_payload IS NOT NULL AND result_hash IS NOT NULL AND completed_at IS NOT NULL)),
            CHECK(status<>'cancelled' OR cancelled_at IS NOT NULL),
            CHECK(status<>'quarantined' OR length(trim(quarantine_reason))>0)
        )""")
        cols = ("task_uid,replay_of_task_uid,replay_actor,branch_uid,source_message_uid,source_swipe_uid,source_revision,"
                "source_content_hash,source_state_version,task_type,task_schema_version,result_schema_version,target_type,"
                "target_uid,source_draft_uid,source_draft_hash,profile_id,profile_version,idempotency_key,input_payload,"
                "input_hash,status,attempts,max_attempts,available_at,lease_token,lease_expires_at,hard_deadline_at,heartbeat_at,"
                "result_payload,result_hash,last_error,quarantine_reason,provider_id,provider_type,model_id,config_fingerprint,"
                "provider_config_version,pin_policy,created_at,updated_at,completed_at,cancelled_at")
        self.db.exec("INSERT INTO memory_outbox (" + cols + ") SELECT " + cols + " FROM memory_outbox_0126")
        self.db.exec("DROP TABLE memory_outbox_0126")
        for sql in (
            "CREATE INDEX idx_memory_outbox_claim ON memory_outbox(status,available_at,created_at,task_uid)",
            "CREATE INDEX idx_memory_outbox_lease ON memory_outbox(status,lease_expires_at)",
            "CREATE INDEX idx_memory_outbox_source ON memory_outbox(branch_uid,source_message_uid,source_swipe_uid,source_revision,status)",
            "CREATE INDEX idx_memory_outbox_branch_status ON memory_outbox(branch_uid,status,created_at)",
            "CREATE INDEX idx_memory_outbox_replay ON memory_outbox(replay_of_task_uid,created_at)"):
            self.db.exec(sql)
        self.db.exec("""CREATE TRIGGER trg_memory_outbox_source_owner_insert BEFORE INSERT ON memory_outbox BEGIN
            SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM branches b WHERE b.branch_uid=NEW.branch_uid AND b.state_version=NEW.source_state_version)
                THEN RAISE(ABORT,'outbox source branch state version is stale') END;
            SELECT CASE WHEN NEW.task_type='extract_proposals_from_candidate' AND NOT EXISTS (
                SELECT 1 FROM messages m WHERE m.message_uid=NEW.source_message_uid AND m.branch_uid=NEW.branch_uid
                AND m.current_revision=NEW.source_revision AND m.current_swipe_uid=NEW.source_swipe_uid AND m.content_hash=NEW.source_content_hash)
                THEN RAISE(ABORT,'outbox source message does not belong to branch') END;
            SELECT CASE WHEN NEW.task_type='extract_proposals_from_candidate' AND (
                (NEW.target_type='freeform' AND NOT EXISTS (SELECT 1 FROM writing_freeform_drafts d WHERE d.draft_uid=NEW.source_draft_uid
                 AND d.branch_uid=NEW.branch_uid AND d.document_uid=NEW.target_uid AND d.status<>'rejected'
                 AND d.source_message_uid=NEW.source_message_uid AND d.source_swipe_uid=NEW.source_swipe_uid
                 AND d.source_revision=NEW.source_revision AND d.content_hash=NEW.source_draft_hash))
                OR (NEW.target_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scene_drafts d WHERE d.draft_uid=NEW.source_draft_uid
                 AND d.branch_uid=NEW.branch_uid AND d.scene_uid=NEW.target_uid AND d.status<>'rejected'
                 AND d.source_message_uid=NEW.source_message_uid AND d.source_swipe_uid=NEW.source_swipe_uid
                 AND d.source_revision=NEW.source_revision AND d.content_hash=NEW.source_draft_hash))
                OR (NEW.target_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapter_drafts d WHERE d.draft_uid=NEW.source_draft_uid
                 AND d.branch_uid=NEW.branch_uid AND d.chapter_uid=NEW.target_uid AND d.status<>'rejected'
                 AND d.source_message_uid=NEW.source_message_uid AND d.source_swipe_uid=NEW.source_swipe_uid
                 AND d.source_revision=NEW.source_revision AND d.content_hash=NEW.source_draft_hash)))
                THEN RAISE(ABORT,'outbox Candidate does not match branch, target and hash') END;
            SELECT CASE WHEN NEW.task_type='generate_summary' AND NOT (
                (NEW.target_type='scene' AND EXISTS (SELECT 1 FROM writing_scene_drafts d JOIN writing_object_state s
                 ON s.branch_uid=d.branch_uid AND s.object_type='scene' AND s.object_uid=d.scene_uid
                 WHERE d.draft_uid=NEW.source_draft_uid AND d.branch_uid=NEW.branch_uid AND d.scene_uid=NEW.target_uid
                 AND d.status='accepted' AND d.content_hash=NEW.source_draft_hash AND s.accepted_draft_uid=d.draft_uid AND s.lifecycle_state='active'))
                OR (NEW.target_type='chapter' AND EXISTS (SELECT 1 FROM writing_chapter_drafts d JOIN writing_object_state s
                 ON s.branch_uid=d.branch_uid AND s.object_type='chapter' AND s.object_uid=d.chapter_uid
                 WHERE d.draft_uid=NEW.source_draft_uid AND d.branch_uid=NEW.branch_uid AND d.chapter_uid=NEW.target_uid
                 AND d.status='accepted' AND d.content_hash=NEW.source_draft_hash AND s.accepted_draft_uid=d.draft_uid AND s.lifecycle_state='active')))
                THEN RAISE(ABORT,'outbox Summary source is not current accepted Draft') END;
            SELECT CASE WHEN NEW.task_type='generate_chapter_summary_rollup' AND (
                json_extract(NEW.input_payload,'$.manifest.manifest_version') IS NOT 2
                OR json_extract(NEW.input_payload,'$.manifest.policy') IS NOT 'scene_summary_rollup'
                OR json_extract(NEW.input_payload,'$.manifest.branch_uid') IS NOT NEW.branch_uid
                OR json_extract(NEW.input_payload,'$.manifest.chapter_uid') IS NOT NEW.target_uid
                OR json_extract(NEW.input_payload,'$.manifest_hash') IS NOT NEW.source_content_hash
                OR json_extract(NEW.input_payload,'$.mode') IS NOT 'scene_summary_rollup'
                OR json_extract(NEW.input_payload,'$.model_call_required') IS NOT 1
                OR json_extract(NEW.input_payload,'$.chapter_projection_created') IS NOT 0
                OR (json_array_length(json_extract(NEW.input_payload,'$.manifest.scenes')) IS NULL OR json_array_length(json_extract(NEW.input_payload,'$.manifest.scenes'))<2))
                THEN RAISE(ABORT,'outbox Chapter Summary rollup manifest identity mismatch') END;
        END""")
        self.db.exec("""CREATE TRIGGER trg_memory_outbox_identity_immutable BEFORE UPDATE OF
            task_uid,replay_of_task_uid,replay_actor,branch_uid,source_message_uid,source_swipe_uid,source_revision,
            source_content_hash,source_state_version,task_type,task_schema_version,result_schema_version,target_type,target_uid,
            source_draft_uid,source_draft_hash,profile_id,profile_version,provider_id,provider_type,model_id,config_fingerprint,
            provider_config_version,pin_policy,idempotency_key,input_payload,input_hash,created_at ON memory_outbox
            BEGIN SELECT RAISE(ABORT,'memory outbox task identity is immutable'); END""")
        self.db.exec("""CREATE TRIGGER trg_memory_outbox_status_transition BEFORE UPDATE OF status ON memory_outbox
            WHEN NEW.status<>OLD.status BEGIN SELECT CASE WHEN NOT (
            (OLD.status='pending' AND NEW.status IN ('leased','cancelled','quarantined')) OR
            (OLD.status='retry_wait' AND NEW.status IN ('leased','cancelled','quarantined')) OR
            (OLD.status='leased' AND NEW.status IN ('retry_wait','completed','cancelled','quarantined')))
            THEN RAISE(ABORT,'invalid memory outbox status transition') END; END""")
        self.db.exec("""CREATE TRIGGER trg_memory_outbox_terminal_immutable BEFORE UPDATE ON memory_outbox
            WHEN OLD.status IN ('completed','cancelled','quarantined')
            BEGIN SELECT RAISE(ABORT,'terminal memory outbox task is immutable'); END""")
        fk_errors = self.db.query("PRAGMA foreign_key_check")
        if fk_errors:
            raise StorageError("foreign_key_check failed after memory outbox 0.1.27 rebuild: %d violation(s)" % len(fk_errors))

    def _mig_027(self):
        """Durable branch-level Summary taint after author-only Ledger purge."""
        self.db.exec("""
            CREATE TABLE IF NOT EXISTS branch_summary_taint (
                branch_uid TEXT PRIMARY KEY REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                generation INTEGER NOT NULL CHECK(generation>=1),
                active INTEGER NOT NULL CHECK(active IN (0,1)),
                taint_state_version INTEGER NOT NULL CHECK(taint_state_version>=0),
                tainted_at INTEGER NOT NULL,
                cleared_at INTEGER,
                cleared_by TEXT NOT NULL DEFAULT '',
                clear_reason TEXT NOT NULL DEFAULT '',
                updated_at INTEGER NOT NULL,
                CHECK((active=1 AND cleared_at IS NULL AND cleared_by='' AND clear_reason='') OR
                      (active=0 AND cleared_at IS NOT NULL AND length(trim(cleared_by))>0 AND length(trim(clear_reason))>0))
            ) WITHOUT ROWID
        """)
        self.db.exec("""
            CREATE TABLE IF NOT EXISTS branch_summary_taint_audit (
                audit_uid TEXT PRIMARY KEY,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                generation INTEGER NOT NULL CHECK(generation>=1),
                action TEXT NOT NULL CHECK(action IN ('author_only_purge','trusted_rebuild')),
                source_record_uid TEXT NOT NULL DEFAULT '',
                source_content_hash TEXT NOT NULL DEFAULT '',
                actor TEXT NOT NULL CHECK(length(trim(actor))>0),
                reason TEXT NOT NULL CHECK(length(trim(reason))>0),
                expected_state_version INTEGER NOT NULL CHECK(expected_state_version>=0),
                resulting_state_version INTEGER NOT NULL CHECK(resulting_state_version=expected_state_version+1),
                created_at INTEGER NOT NULL,
                CHECK(source_content_hash='' OR length(source_content_hash)=64)
            ) WITHOUT ROWID
        """)
        self.db.exec("""CREATE TRIGGER IF NOT EXISTS trg_summary_taint_audit_no_update
            BEFORE UPDATE ON branch_summary_taint_audit BEGIN
            SELECT RAISE(ABORT,'Summary taint audit is append-only'); END""")
        self.db.exec("""CREATE TRIGGER IF NOT EXISTS trg_summary_taint_audit_no_delete
            BEFORE DELETE ON branch_summary_taint_audit BEGIN
            SELECT RAISE(ABORT,'Summary taint audit is append-only'); END""")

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
