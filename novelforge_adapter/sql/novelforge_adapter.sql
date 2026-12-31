-- novelforge_adapter.sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE branches (
    branch_uid TEXT PRIMARY KEY,
    story_uid TEXT NOT NULL,
    chat_uid TEXT NOT NULL,
    parent_branch_uid TEXT,
    created_at INTEGER NOT NULL,
    state_version INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE branch_snapshots (
    snapshot_uid TEXT PRIMARY KEY,
    child_branch_uid TEXT NOT NULL UNIQUE REFERENCES branches(branch_uid),
    parent_branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
    parent_state_version INTEGER NOT NULL,
    payload TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE messages (
    message_uid TEXT PRIMARY KEY,
    branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
    send_date INTEGER,
    content_hash TEXT,
    current_revision INTEGER NOT NULL DEFAULT 1,
    current_swipe_uid TEXT,
    FOREIGN KEY (branch_uid) REFERENCES branches(branch_uid)
);

CREATE TABLE entities (
    entity_uid TEXT PRIMARY KEY,
    branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
    entity_type TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    UNIQUE (branch_uid, entity_type, normalized_name)
);

CREATE TABLE events (
    event_uid TEXT PRIMARY KEY,
    branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
    seq INTEGER NOT NULL,
    when_day INTEGER, when_clock TEXT,
    actors TEXT, action TEXT, outcome TEXT, consequence TEXT,
    priority TEXT, offscreen INTEGER DEFAULT 0, channel TEXT,
    source_message_uid TEXT REFERENCES messages(message_uid),
    source_swipe_uid TEXT,
    source_revision INTEGER,
    source_state_version INTEGER,
    content_hash TEXT NOT NULL,
    lifecycle_state TEXT NOT NULL DEFAULT 'active',
    UNIQUE (branch_uid, seq)
);

CREATE TABLE ledger (
    record_uid TEXT PRIMARY KEY,
    branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
    entity_uid TEXT REFERENCES entities(entity_uid),
    idempotency_key TEXT NOT NULL,
    rec_type TEXT NOT NULL,
    field_path TEXT NOT NULL,
    scope TEXT NOT NULL,
    ref_event_uid TEXT REFERENCES events(event_uid),
    was_value TEXT, now_value TEXT,
    cause TEXT NOT NULL,
    when_day INTEGER, when_clock TEXT,
    certainty TEXT NOT NULL,
    assertion_status TEXT NOT NULL DEFAULT 'active',
    lifecycle_state TEXT NOT NULL DEFAULT 'active',
    known_by TEXT, links TEXT, source TEXT, reveal_condition TEXT,
    visibility TEXT NOT NULL DEFAULT 'character' CHECK(visibility IN ('character','author_only')),
    epistemic_role TEXT NOT NULL DEFAULT 'unspecified'
        CHECK(epistemic_role IN ('unspecified','world_fact','character_belief','rumor','author_knowledge')),
    record_version INTEGER NOT NULL DEFAULT 1,
    source_message_uid TEXT REFERENCES messages(message_uid),
    source_swipe_uid TEXT,
    source_revision INTEGER NOT NULL DEFAULT 1,
    source_state_version INTEGER,
    content_hash TEXT NOT NULL,
    UNIQUE (branch_uid, idempotency_key)
);

CREATE TABLE record_deps (
    parent_record_uid TEXT NOT NULL REFERENCES ledger(record_uid),
    child_record_uid TEXT NOT NULL REFERENCES ledger(record_uid),
    PRIMARY KEY (parent_record_uid, child_record_uid)
);

CREATE TABLE record_dep_audit (audit_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT, parent_record_uid TEXT NOT NULL REFERENCES ledger(record_uid) ON DELETE RESTRICT, child_record_uid TEXT NOT NULL REFERENCES ledger(record_uid) ON DELETE RESTRICT, action TEXT NOT NULL CHECK(action='insert'), expected_version INTEGER NOT NULL CHECK(expected_version>=0), resulting_version INTEGER NOT NULL CHECK(resulting_version=expected_version+1), reason TEXT NOT NULL CHECK(length(trim(reason))>0), created_at INTEGER NOT NULL, UNIQUE(parent_record_uid,child_record_uid,action));

CREATE TABLE wal (
    txid TEXT NOT NULL,
    seq INTEGER NOT NULL,
    state TEXT NOT NULL,  -- prepared|applied|verified|committed|rolled_back|needs_manual
    branch_uid TEXT,
    payload TEXT NOT NULL,  -- JSON: pre_image, staged
    created_at INTEGER NOT NULL,
    PRIMARY KEY (txid, seq)
);

CREATE TABLE quarantine (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reason TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE TABLE summaries (
    summary_uid TEXT PRIMARY KEY,
    branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
    kind TEXT NOT NULL,  -- chapter|arc|global
    span_start INTEGER, span_end INTEGER,
    last_event_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    lifecycle_state TEXT NOT NULL DEFAULT 'active',
    source_message_uid TEXT REFERENCES messages(message_uid),
    source_swipe_uid TEXT,
    source_revision INTEGER,
    source_state_version INTEGER,
    content_hash TEXT,
    UNIQUE (branch_uid, kind, span_start, span_end)
);

CREATE TABLE init_cards (
    card_uid TEXT PRIMARY KEY,
    branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
    card_type TEXT NOT NULL,  -- character|location
    entity_id TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    payload TEXT NOT NULL,    -- JSON of parsed fields
    lifecycle_state TEXT NOT NULL DEFAULT 'active',
    source_message_uid TEXT REFERENCES messages(message_uid),
    source_swipe_uid TEXT,
    source_revision INTEGER,
    source_state_version INTEGER,
    UNIQUE (branch_uid, card_type, entity_id)
);

CREATE TABLE scene_state (
    scene_uid TEXT PRIMARY KEY,
    branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
    message_uid TEXT REFERENCES messages(message_uid),
    region TEXT NOT NULL,
    location TEXT NOT NULL,
    when_day TEXT NOT NULL,
    weather TEXT,
    present TEXT,      -- JSON array of participants
    goal TEXT NOT NULL,
    unfinished TEXT,   -- JSON array
    intents TEXT,      -- JSON array
    hooks TEXT,        -- JSON array
    payload TEXT NOT NULL,  -- full JSON of parsed scene
    updated_at INTEGER NOT NULL,
    lifecycle_state TEXT NOT NULL DEFAULT 'active',
    source_swipe_uid TEXT,
    source_revision INTEGER,
    source_state_version INTEGER,
    content_hash TEXT,
    UNIQUE (branch_uid)
);

CREATE TABLE message_revisions (
    message_uid TEXT NOT NULL REFERENCES messages(message_uid),
    branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
    swipe_uid TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    source_state_version INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    parsed_payload TEXT NOT NULL,
    lifecycle_state TEXT NOT NULL DEFAULT 'active'
        CHECK (lifecycle_state IN ('active','inactive','invalidated','tombstoned','quarantined')),
    created_at INTEGER NOT NULL,
    PRIMARY KEY (message_uid, swipe_uid, revision)
);

CREATE TABLE writing_projects (
    project_uid TEXT PRIMARY KEY,
    story_uid TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL CHECK(length(trim(title)) > 0),
    description TEXT NOT NULL DEFAULT '',
    metadata TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE writing_series (
    series_uid TEXT PRIMARY KEY,
    project_uid TEXT NOT NULL REFERENCES writing_projects(project_uid) ON DELETE RESTRICT,
    title TEXT NOT NULL CHECK(length(trim(title)) > 0),
    order_index INTEGER NOT NULL CHECK(order_index >= 0),
    metadata TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    UNIQUE(series_uid, project_uid)
);

CREATE TABLE writing_books (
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
);

CREATE TABLE writing_arcs (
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
);

CREATE TABLE writing_chapters (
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
);

CREATE TABLE writing_scenes (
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
);

CREATE TABLE writing_scene_notes (
 note_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
 scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
 note_type TEXT NOT NULL DEFAULT 'general' CHECK(length(trim(note_type))>0),
 content TEXT NOT NULL CHECK(length(trim(content))>0), order_index INTEGER NOT NULL CHECK(order_index>=0),
 lifecycle_state TEXT NOT NULL DEFAULT 'active' CHECK(lifecycle_state IN ('active','inactive','tombstoned')),
 created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL
);

CREATE TABLE writing_scene_beats (
 beat_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
 scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
 beat_order INTEGER NOT NULL CHECK(beat_order>=0), beat_type TEXT NOT NULL DEFAULT 'custom' CHECK(length(trim(beat_type))>0),
 content TEXT NOT NULL CHECK(length(trim(content))>0), is_optional INTEGER NOT NULL DEFAULT 1 CHECK(is_optional IN (0,1)),
 status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned','in_progress','completed','skipped')),
 lifecycle_state TEXT NOT NULL DEFAULT 'active' CHECK(lifecycle_state IN ('active','inactive','tombstoned')),
 created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL
);

CREATE TABLE writing_scene_drafts (
    draft_uid TEXT PRIMARY KEY,
    branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
    scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
    version_no INTEGER NOT NULL CHECK(version_no>=1),
    content TEXT NOT NULL CHECK(length(content)>0),
    content_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'candidate' CHECK(status IN ('candidate','review','accepted','rejected','archived')),
    source_type TEXT NOT NULL DEFAULT 'manual' CHECK(source_type IN ('generation','manual','revision','import')),
    source_message_uid TEXT, source_swipe_uid TEXT,
    source_revision INTEGER CHECK(source_revision IS NULL OR source_revision>=1),
    parent_draft_uid TEXT, reason TEXT NOT NULL DEFAULT '', metadata TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL, accepted_at INTEGER,
    UNIQUE(branch_uid,scene_uid,version_no), UNIQUE(branch_uid,scene_uid,draft_uid),
    FOREIGN KEY(branch_uid,scene_uid,parent_draft_uid)
        REFERENCES writing_scene_drafts(branch_uid,scene_uid,draft_uid) ON DELETE RESTRICT
);

CREATE TABLE writing_chapter_drafts (
    draft_uid TEXT PRIMARY KEY,
    branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
    chapter_uid TEXT NOT NULL REFERENCES writing_chapters(chapter_uid) ON DELETE RESTRICT,
    version_no INTEGER NOT NULL CHECK(version_no>=1),
    content TEXT NOT NULL CHECK(length(content)>0),
    content_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'candidate' CHECK(status IN ('candidate','review','accepted','rejected','archived')),
    source_type TEXT NOT NULL DEFAULT 'manual' CHECK(source_type IN ('generation','manual','revision','import')),
    source_message_uid TEXT, source_swipe_uid TEXT,
    source_revision INTEGER CHECK(source_revision IS NULL OR source_revision>=1),
    parent_draft_uid TEXT, reason TEXT NOT NULL DEFAULT '', metadata TEXT NOT NULL DEFAULT '{}',
    created_at INTEGER NOT NULL, accepted_at INTEGER,
    UNIQUE(branch_uid,chapter_uid,version_no), UNIQUE(branch_uid,chapter_uid,draft_uid),
    FOREIGN KEY(branch_uid,chapter_uid,parent_draft_uid)
        REFERENCES writing_chapter_drafts(branch_uid,chapter_uid,draft_uid) ON DELETE RESTRICT
);

CREATE TABLE writing_freeform_documents (
                document_uid TEXT PRIMARY KEY,
                story_uid TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );

CREATE TABLE writing_freeform_drafts (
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
            );

CREATE TABLE writing_freeform_state (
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
            );

CREATE TABLE writing_canon_proposals (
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
            );

CREATE TABLE writing_canon_proposal_audit (
                audit_uid TEXT PRIMARY KEY,
                proposal_uid TEXT NOT NULL REFERENCES writing_canon_proposals(proposal_uid) ON DELETE RESTRICT,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                action TEXT NOT NULL CHECK(action IN ('created','approved','rejected','applied')),
                actor TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL
            );

CREATE TABLE agent_reports (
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
            );

CREATE VIRTUAL TABLE fts_narrative USING fts5(branch_uid UNINDEXED, source_kind UNINDEXED, source_uid UNINDEXED, parent_uid UNINDEXED, title, body, tokenize = 'unicode61 remove_diacritics 2', prefix='2 3 4');

CREATE TABLE "writing_audit" (audit_uid TEXT PRIMARY KEY, branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT, object_type TEXT NOT NULL CHECK(object_type IN ('scene','chapter')), object_uid TEXT NOT NULL, draft_uid TEXT, action TEXT NOT NULL CHECK(action IN ('candidate_created','patch_created','reviewed','rejected','accepted','fork_baseline','scene_split','scene_merge','chapter_moved','scene_moved')), before_hash TEXT, after_hash TEXT, reason TEXT NOT NULL DEFAULT '', actor TEXT NOT NULL DEFAULT 'user', source_message_uid TEXT, source_swipe_uid TEXT, source_revision INTEGER, is_baseline INTEGER NOT NULL DEFAULT 0 CHECK(is_baseline IN (0,1)), created_at INTEGER NOT NULL);

CREATE TABLE writing_character_arcs (branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,character_uid TEXT NOT NULL CHECK(length(trim(character_uid)) BETWEEN 1 AND 200),ghost TEXT NOT NULL DEFAULT '', lie TEXT NOT NULL DEFAULT '', truth TEXT NOT NULL DEFAULT '',want TEXT NOT NULL DEFAULT '', need TEXT NOT NULL DEFAULT '',scope TEXT NOT NULL DEFAULT 'mutable' CHECK(scope='mutable'),provenance TEXT NOT NULL DEFAULT 'author' CHECK(provenance IN ('author','imported')),version INTEGER NOT NULL DEFAULT 1 CHECK(version>=1),lifecycle_state TEXT NOT NULL DEFAULT 'active' CHECK(lifecycle_state IN ('active','inactive')),created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL,PRIMARY KEY(branch_uid,character_uid));

CREATE TABLE "writing_freeform_audit" (audit_uid TEXT PRIMARY KEY,branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,document_uid TEXT NOT NULL REFERENCES writing_freeform_documents(document_uid) ON DELETE RESTRICT,draft_uid TEXT,action TEXT NOT NULL CHECK(action IN ('document_created','candidate_created','patch_created','reviewed','rejected','accepted','fork_baseline','archived','restored')),before_hash TEXT, after_hash TEXT, reason TEXT NOT NULL DEFAULT '',actor TEXT NOT NULL DEFAULT 'user',source_message_uid TEXT, source_swipe_uid TEXT, source_revision INTEGER,is_baseline INTEGER NOT NULL DEFAULT 0 CHECK(is_baseline IN (0,1)),created_at INTEGER NOT NULL,FOREIGN KEY(branch_uid,document_uid,draft_uid) REFERENCES writing_freeform_drafts(branch_uid,document_uid,draft_uid) ON DELETE RESTRICT);

CREATE TABLE cherry_pick_ledger_audit (audit_uid TEXT PRIMARY KEY,source_branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,target_branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,source_record_uid TEXT NOT NULL,target_record_uid TEXT NOT NULL,source_component_hash TEXT NOT NULL,target_record_map TEXT NOT NULL,reason TEXT NOT NULL CHECK(length(trim(reason))>0),created_at INTEGER NOT NULL,UNIQUE(source_branch_uid,target_branch_uid,source_record_uid));

CREATE TABLE memory_summaries (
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
        );

CREATE TABLE memory_summary_lineage (
            parent_summary_uid TEXT NOT NULL REFERENCES memory_summaries(summary_uid) ON DELETE RESTRICT,
            child_summary_uid TEXT NOT NULL REFERENCES memory_summaries(summary_uid) ON DELETE RESTRICT,
            created_at INTEGER NOT NULL,
            PRIMARY KEY(parent_summary_uid,child_summary_uid),
            CHECK(parent_summary_uid<>child_summary_uid)
        );

CREATE TABLE memory_outbox (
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
        );

CREATE TABLE chapter_rollup_projections (
                projection_uid TEXT PRIMARY KEY,
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                chapter_uid TEXT NOT NULL REFERENCES writing_chapters(chapter_uid) ON DELETE RESTRICT,
                summary_kind TEXT NOT NULL CHECK(summary_kind IN ('one_line','detailed')),
                source_state_version INTEGER NOT NULL CHECK(source_state_version>=0),
                manifest_hash TEXT NOT NULL CHECK(length(manifest_hash)=64),
                manifest_json TEXT NOT NULL CHECK(json_valid(manifest_json)),
                source_content TEXT NOT NULL CHECK(length(trim(source_content))>0),
                created_at INTEGER NOT NULL,
                UNIQUE(branch_uid,chapter_uid,summary_kind,manifest_hash));

CREATE TABLE chapter_rollup_sources (
                projection_uid TEXT NOT NULL REFERENCES chapter_rollup_projections(projection_uid) ON DELETE RESTRICT,
                position INTEGER NOT NULL CHECK(position>=0),
                scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
                order_index INTEGER NOT NULL,
                draft_uid TEXT NOT NULL REFERENCES writing_scene_drafts(draft_uid) ON DELETE RESTRICT,
                draft_hash TEXT NOT NULL CHECK(length(draft_hash)=64),
                summary_uid TEXT NOT NULL REFERENCES memory_summaries(summary_uid) ON DELETE RESTRICT,
                summary_hash TEXT NOT NULL CHECK(length(summary_hash)=64),
                PRIMARY KEY(projection_uid,position), UNIQUE(projection_uid,scene_uid));

CREATE TABLE writing_scene_placements (
            branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
            scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
            chapter_uid TEXT NOT NULL REFERENCES writing_chapters(chapter_uid) ON DELETE RESTRICT,
            sort_key TEXT COLLATE BINARY NOT NULL CHECK (
                length(sort_key) BETWEEN 2 AND 256 AND sort_key NOT GLOB '*[^0-9A-Za-z]*'
            ),
            visibility_state TEXT NOT NULL CHECK (
                visibility_state IN ('active','inactive','archived','tombstoned')
            ),
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (branch_uid, scene_uid),
            UNIQUE (branch_uid, chapter_uid, sort_key)
        );

CREATE TABLE writing_source_policy_audit (
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid),
                source_kind TEXT NOT NULL,
                source_uid TEXT NOT NULL,
                policy_revision INTEGER NOT NULL,
                source_hash TEXT NOT NULL CHECK(length(source_hash)=64),
                visibility TEXT NOT NULL,
                epistemic_role TEXT NOT NULL,
                known_by TEXT NOT NULL CHECK(json_valid(known_by) AND json_type(known_by)='array'),
                changed_by TEXT NOT NULL,
                changed_at TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '',
                PRIMARY KEY(branch_uid,source_kind,source_uid,policy_revision)
            ) WITHOUT ROWID
        ;

CREATE TABLE branch_summary_taint (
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
        ;

CREATE TABLE branch_summary_taint_audit (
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
        ;

CREATE TABLE "writing_source_policies" (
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
        ;

CREATE TABLE event_actor_resolutions (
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
        ;

CREATE TABLE event_actor_resolution_audit (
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
        ;

CREATE TABLE "writing_object_state" (
                branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
                object_type TEXT NOT NULL CHECK(object_type IN ('book','chapter','scene')),
                object_uid TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'planned' CHECK(status IN ('planned','drafting','review','accepted','archived')),
                outline_text TEXT NOT NULL DEFAULT '', accepted_draft_uid TEXT,
                metadata TEXT NOT NULL DEFAULT '{}', content_hash TEXT NOT NULL DEFAULT '',
                lifecycle_state TEXT NOT NULL DEFAULT 'active' CHECK(lifecycle_state IN ('active','inactive','tombstoned')),
                updated_at INTEGER NOT NULL,
                PRIMARY KEY(branch_uid,object_type,object_uid)
            );

CREATE TABLE scene_delete_receipts (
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
        ;

CREATE INDEX idx_branch_snapshots_parent
    ON branch_snapshots(parent_branch_uid, parent_state_version);
CREATE INDEX idx_record_dep_audit_branch_time ON record_dep_audit(branch_uid,created_at);
CREATE INDEX idx_ledger_branch ON ledger(branch_uid, lifecycle_state);
CREATE INDEX idx_ledger_entity ON ledger(entity_uid);
CREATE INDEX idx_events_branch ON events(branch_uid, seq);
CREATE INDEX idx_messages_branch ON messages(branch_uid);
CREATE INDEX idx_message_revisions_branch ON message_revisions(branch_uid, lifecycle_state);
CREATE INDEX idx_events_source ON events(source_message_uid, source_swipe_uid, source_revision);
CREATE INDEX idx_ledger_source ON ledger(source_message_uid, source_swipe_uid, source_revision);
CREATE INDEX idx_init_source ON init_cards(source_message_uid, source_swipe_uid, source_revision);
CREATE INDEX idx_summaries_source ON summaries(source_message_uid, source_swipe_uid, source_revision);
CREATE INDEX idx_scene_source ON scene_state(message_uid, source_swipe_uid, source_revision);
CREATE UNIQUE INDEX idx_writing_series_project_order ON writing_series(project_uid, order_index);
CREATE UNIQUE INDEX idx_writing_books_series_order ON writing_books(series_uid, order_index) WHERE series_uid IS NOT NULL;
CREATE UNIQUE INDEX idx_writing_books_standalone_order ON writing_books(project_uid, order_index) WHERE series_uid IS NULL;
CREATE UNIQUE INDEX idx_writing_arcs_book_order ON writing_arcs(book_uid, order_index);
CREATE UNIQUE INDEX idx_writing_chapters_book_order ON writing_chapters(book_uid, order_index);
CREATE UNIQUE INDEX idx_writing_chapters_book_number ON writing_chapters(book_uid, chapter_number);
CREATE UNIQUE INDEX idx_writing_scenes_chapter_order ON writing_scenes(chapter_uid, order_index);
CREATE UNIQUE INDEX idx_writing_scenes_chapter_number ON writing_scenes(chapter_uid, scene_number);
CREATE INDEX idx_writing_books_project ON writing_books(project_uid);
CREATE INDEX idx_writing_arcs_book ON writing_arcs(book_uid);
CREATE INDEX idx_writing_chapters_book ON writing_chapters(book_uid, arc_uid);
CREATE INDEX idx_writing_scenes_chapter ON writing_scenes(chapter_uid);
CREATE UNIQUE INDEX idx_writing_notes_scene_order ON writing_scene_notes(branch_uid,scene_uid,order_index) WHERE lifecycle_state='active';
CREATE INDEX idx_writing_notes_branch_scene ON writing_scene_notes(branch_uid,scene_uid,lifecycle_state);
CREATE UNIQUE INDEX idx_writing_beats_scene_order ON writing_scene_beats(branch_uid,scene_uid,beat_order) WHERE lifecycle_state='active';
CREATE INDEX idx_writing_beats_branch_scene ON writing_scene_beats(branch_uid,scene_uid,lifecycle_state);
CREATE UNIQUE INDEX idx_scene_drafts_version ON writing_scene_drafts(branch_uid,scene_uid,version_no);
CREATE INDEX idx_scene_drafts_branch_object ON writing_scene_drafts(branch_uid,scene_uid,status,version_no);
CREATE UNIQUE INDEX idx_chapter_drafts_version ON writing_chapter_drafts(branch_uid,chapter_uid,version_no);
CREATE INDEX idx_chapter_drafts_branch_object ON writing_chapter_drafts(branch_uid,chapter_uid,status,version_no);
CREATE INDEX idx_freeform_drafts_branch_document ON writing_freeform_drafts(branch_uid,document_uid,version_no);
CREATE INDEX idx_canon_proposals_branch_status ON writing_canon_proposals(branch_uid,status,created_at);
CREATE INDEX idx_canon_proposals_source ON writing_canon_proposals(branch_uid,source_draft_uid);
CREATE INDEX idx_agent_reports_branch_created ON agent_reports(branch_uid,created_at DESC);
CREATE INDEX idx_agent_reports_branch_role_created ON agent_reports(branch_uid,role_id,created_at DESC);
CREATE INDEX idx_writing_audit_branch_object ON writing_audit(branch_uid,object_type,object_uid,created_at);
CREATE INDEX idx_writing_character_arcs_branch ON writing_character_arcs(branch_uid,lifecycle_state,character_uid);
CREATE INDEX idx_freeform_audit_branch_document ON writing_freeform_audit(branch_uid,document_uid,created_at);
CREATE INDEX idx_cherry_pick_ledger_audit_target ON cherry_pick_ledger_audit(target_branch_uid,created_at);
CREATE INDEX idx_entities_branch_name ON entities(branch_uid,normalized_name,entity_uid);
CREATE INDEX idx_ledger_branch_entity_lifecycle ON ledger(branch_uid,lifecycle_state,entity_uid,record_uid);
CREATE INDEX idx_ledger_branch_event_lifecycle ON ledger(branch_uid,lifecycle_state,ref_event_uid,record_uid);
CREATE INDEX idx_init_branch_entity_lifecycle ON init_cards(branch_uid,lifecycle_state,entity_id,card_uid);
CREATE INDEX idx_record_deps_child_parent ON record_deps(child_record_uid,parent_record_uid);
CREATE INDEX idx_memory_summaries_lookup ON memory_summaries(branch_uid,target_type,target_uid,status,summary_kind);
CREATE INDEX idx_memory_summary_lineage_child ON memory_summary_lineage(child_summary_uid,parent_summary_uid);
CREATE INDEX idx_memory_outbox_claim ON memory_outbox(status,available_at,created_at,task_uid);
CREATE INDEX idx_memory_outbox_lease ON memory_outbox(status,lease_expires_at);
CREATE INDEX idx_memory_outbox_source ON memory_outbox(branch_uid,source_message_uid,source_swipe_uid,source_revision,status);
CREATE INDEX idx_memory_outbox_branch_status ON memory_outbox(branch_uid,status,created_at);
CREATE INDEX idx_memory_outbox_replay ON memory_outbox(replay_of_task_uid,created_at);
CREATE INDEX idx_rollup_lookup ON chapter_rollup_projections(branch_uid,chapter_uid,summary_kind,manifest_hash);
CREATE INDEX idx_writing_scene_placements_branch_chapter_order ON writing_scene_placements(branch_uid,chapter_uid,sort_key COLLATE BINARY,scene_uid);
CREATE INDEX idx_writing_object_state_lookup ON writing_object_state(branch_uid,object_type,lifecycle_state);

CREATE TRIGGER trg_branch_snapshots_immutable_update
BEFORE UPDATE ON branch_snapshots
BEGIN
    SELECT RAISE(ABORT, 'branch snapshots are immutable');
END;
CREATE TRIGGER trg_branch_snapshots_immutable_delete
BEFORE DELETE ON branch_snapshots
BEGIN
    SELECT RAISE(ABORT, 'branch snapshots are immutable');
END;
CREATE TRIGGER trg_record_dep_audit_immutable_update BEFORE UPDATE ON record_dep_audit BEGIN SELECT RAISE(ABORT,'Ledger dependency audit is append-only'); END;
CREATE TRIGGER trg_record_dep_audit_immutable_delete BEFORE DELETE ON record_dep_audit BEGIN SELECT RAISE(ABORT,'Ledger dependency audit is append-only'); END;
CREATE TRIGGER trg_writing_scene_notes_owner_insert BEFORE INSERT ON writing_scene_notes BEGIN
 SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.scene_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing note scene does not belong to branch story') END;
END;
CREATE TRIGGER trg_writing_scene_notes_owner_update BEFORE UPDATE OF branch_uid,scene_uid ON writing_scene_notes BEGIN
 SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.scene_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing note scene does not belong to branch story') END;
END;
CREATE TRIGGER trg_writing_scene_beats_owner_insert BEFORE INSERT ON writing_scene_beats BEGIN
 SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.scene_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing beat scene does not belong to branch story') END;
END;
CREATE TRIGGER trg_writing_scene_beats_owner_update BEFORE UPDATE OF branch_uid,scene_uid ON writing_scene_beats BEGIN
 SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.scene_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing beat scene does not belong to branch story') END;
END;
CREATE TRIGGER trg_wsn_state_ai AFTER INSERT ON writing_scene_notes BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid; END;
CREATE TRIGGER trg_wsn_state_au AFTER UPDATE ON writing_scene_notes WHEN OLD.note_uid IS NOT NEW.note_uid OR OLD.branch_uid IS NOT NEW.branch_uid OR OLD.scene_uid IS NOT NEW.scene_uid OR OLD.note_type IS NOT NEW.note_type OR OLD.content IS NOT NEW.content OR OLD.order_index IS NOT NEW.order_index OR OLD.lifecycle_state IS NOT NEW.lifecycle_state OR OLD.created_at IS NOT NEW.created_at OR OLD.updated_at IS NOT NEW.updated_at BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid AND NEW.branch_uid<>OLD.branch_uid; END;
CREATE TRIGGER trg_wsn_state_ad AFTER DELETE ON writing_scene_notes BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; END;
CREATE TRIGGER trg_wsb_state_ai AFTER INSERT ON writing_scene_beats BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid; END;
CREATE TRIGGER trg_wsb_state_au AFTER UPDATE ON writing_scene_beats WHEN OLD.beat_uid IS NOT NEW.beat_uid OR OLD.branch_uid IS NOT NEW.branch_uid OR OLD.scene_uid IS NOT NEW.scene_uid OR OLD.beat_order IS NOT NEW.beat_order OR OLD.beat_type IS NOT NEW.beat_type OR OLD.content IS NOT NEW.content OR OLD.is_optional IS NOT NEW.is_optional OR OLD.status IS NOT NEW.status OR OLD.lifecycle_state IS NOT NEW.lifecycle_state OR OLD.created_at IS NOT NEW.created_at OR OLD.updated_at IS NOT NEW.updated_at BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid AND NEW.branch_uid<>OLD.branch_uid; END;
CREATE TRIGGER trg_wsb_state_ad AFTER DELETE ON writing_scene_beats BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; END;
CREATE TRIGGER trg_scene_draft_owner_insert BEFORE INSERT ON writing_scene_drafts BEGIN
 SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid
  JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid
  JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.scene_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'scene draft does not belong to branch story') END;
END;
CREATE TRIGGER trg_chapter_draft_owner_insert BEFORE INSERT ON writing_chapter_drafts BEGIN
 SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid
  JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid
  WHERE c.chapter_uid=NEW.chapter_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'chapter draft does not belong to branch story') END;
END;
CREATE TRIGGER trg_scene_draft_immutable BEFORE UPDATE OF
 draft_uid,branch_uid,scene_uid,version_no,content,content_hash,source_type,source_message_uid,
 source_swipe_uid,source_revision,parent_draft_uid,reason,metadata,created_at ON writing_scene_drafts
 BEGIN SELECT RAISE(ABORT,'scene draft version content is immutable'); END;
CREATE TRIGGER trg_chapter_draft_immutable BEFORE UPDATE OF
 draft_uid,branch_uid,chapter_uid,version_no,content,content_hash,source_type,source_message_uid,
 source_swipe_uid,source_revision,parent_draft_uid,reason,metadata,created_at ON writing_chapter_drafts
 BEGIN SELECT RAISE(ABORT,'chapter draft version content is immutable'); END;
CREATE TRIGGER trg_scene_draft_no_delete BEFORE DELETE ON writing_scene_drafts
 BEGIN SELECT RAISE(ABORT,'scene draft versions cannot be deleted'); END;
CREATE TRIGGER trg_chapter_draft_no_delete BEFORE DELETE ON writing_chapter_drafts
 BEGIN SELECT RAISE(ABORT,'chapter draft versions cannot be deleted'); END;
CREATE TRIGGER trg_scene_draft_status_transition BEFORE UPDATE OF status ON writing_scene_drafts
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
END;
CREATE TRIGGER trg_chapter_draft_status_transition BEFORE UPDATE OF status ON writing_chapter_drafts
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
END;
CREATE TRIGGER trg_freeform_draft_owner_insert BEFORE INSERT ON writing_freeform_drafts BEGIN
                SELECT CASE WHEN NOT EXISTS (
                    SELECT 1 FROM writing_freeform_documents d JOIN branches b ON b.branch_uid=NEW.branch_uid
                    WHERE d.document_uid=NEW.document_uid AND d.story_uid=b.story_uid)
                THEN RAISE(ABORT,'freeform document does not belong to branch story') END;
            END;
CREATE TRIGGER trg_freeform_state_owner_insert BEFORE INSERT ON writing_freeform_state BEGIN
                SELECT CASE WHEN NOT EXISTS (
                    SELECT 1 FROM writing_freeform_documents d JOIN branches b ON b.branch_uid=NEW.branch_uid
                    WHERE d.document_uid=NEW.document_uid AND d.story_uid=b.story_uid)
                THEN RAISE(ABORT,'freeform document does not belong to branch story') END;
            END;
CREATE TRIGGER trg_freeform_draft_immutable BEFORE UPDATE OF
                draft_uid,branch_uid,document_uid,version_no,content,content_hash,source_type,
                source_message_uid,source_swipe_uid,source_revision,parent_draft_uid,reason,metadata,created_at
                ON writing_freeform_drafts BEGIN
                SELECT RAISE(ABORT,'freeform draft version content is immutable');
            END;
CREATE TRIGGER trg_canon_proposal_immutable BEFORE UPDATE OF
                proposal_uid,branch_uid,target_type,target_uid,source_draft_uid,source_hash,
                proposed_record,rationale,created_by,created_at ON writing_canon_proposals BEGIN
                SELECT RAISE(ABORT,'Canon Proposal source and payload are immutable');
            END;
CREATE TRIGGER trg_canon_proposal_status BEFORE UPDATE OF status ON writing_canon_proposals
            WHEN NOT ((OLD.status='pending' AND NEW.status IN ('approved','rejected')) OR
                      (OLD.status='approved' AND NEW.status='applied'))
            BEGIN SELECT RAISE(ABORT,'invalid Canon Proposal status transition'); END;
CREATE TRIGGER trg_canon_proposal_no_delete BEFORE DELETE ON writing_canon_proposals BEGIN
                SELECT RAISE(ABORT,'Canon Proposals are retained for audit');
            END;
CREATE TRIGGER trg_canon_proposal_audit_immutable_update
                BEFORE UPDATE ON writing_canon_proposal_audit BEGIN
                SELECT RAISE(ABORT,'Canon Proposal audit is append-only');
            END;
CREATE TRIGGER trg_canon_proposal_audit_immutable_delete
                BEFORE DELETE ON writing_canon_proposal_audit BEGIN
                SELECT RAISE(ABORT,'Canon Proposal audit is append-only');
            END;
CREATE TRIGGER trg_agent_reports_immutable_update BEFORE UPDATE ON agent_reports
               BEGIN SELECT RAISE(ABORT,'Agent Reports are immutable'); END;
CREATE TRIGGER trg_agent_reports_immutable_delete BEFORE DELETE ON agent_reports
               BEGIN SELECT RAISE(ABORT,'Agent Reports are retained for audit'); END;
CREATE TRIGGER trg_freeform_draft_no_delete BEFORE DELETE ON writing_freeform_drafts
               BEGIN SELECT RAISE(ABORT,'freeform draft versions cannot be deleted'); END;
CREATE TRIGGER trg_writing_accept_freeform_insert BEFORE INSERT ON writing_freeform_state
               WHEN NEW.accepted_draft_uid IS NOT NULL BEGIN
               SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_freeform_drafts d WHERE d.branch_uid=NEW.branch_uid
                   AND d.document_uid=NEW.document_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
               THEN RAISE(ABORT,'accepted freeform draft pointer mismatch') END; END;
CREATE TRIGGER trg_writing_accept_freeform_update BEFORE UPDATE OF accepted_draft_uid,branch_uid,document_uid
               ON writing_freeform_state WHEN NEW.accepted_draft_uid IS NOT NULL BEGIN
               SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_freeform_drafts d WHERE d.branch_uid=NEW.branch_uid
                   AND d.document_uid=NEW.document_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
               THEN RAISE(ABORT,'accepted freeform draft pointer mismatch') END; END;
CREATE TRIGGER trg_fts_scene_draft_insert AFTER INSERT ON writing_scene_drafts
               WHEN NEW.status='accepted' BEGIN
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               VALUES(NEW.branch_uid,'scene_draft',NEW.draft_uid,NEW.scene_uid,'',NEW.content);
               END;
CREATE TRIGGER trg_fts_scene_draft_update AFTER UPDATE OF status ON writing_scene_drafts
               WHEN NEW.status='accepted' OR OLD.status='accepted' BEGIN
               DELETE FROM fts_narrative WHERE source_kind='scene_draft' AND source_uid=NEW.draft_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'scene_draft',NEW.draft_uid,NEW.scene_uid,'',NEW.content
               WHERE NEW.status='accepted';
               END;
CREATE TRIGGER trg_fts_chapter_draft_insert AFTER INSERT ON writing_chapter_drafts
               WHEN NEW.status='accepted' BEGIN
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               VALUES(NEW.branch_uid,'chapter_draft',NEW.draft_uid,NEW.chapter_uid,'',NEW.content);
               END;
CREATE TRIGGER trg_fts_chapter_draft_update AFTER UPDATE OF status ON writing_chapter_drafts
               WHEN NEW.status='accepted' OR OLD.status='accepted' BEGIN
               DELETE FROM fts_narrative WHERE source_kind='chapter_draft' AND source_uid=NEW.draft_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'chapter_draft',NEW.draft_uid,NEW.chapter_uid,'',NEW.content
               WHERE NEW.status='accepted';
               END;
CREATE TRIGGER trg_fts_freeform_draft_insert AFTER INSERT ON writing_freeform_drafts
               WHEN NEW.status='accepted' BEGIN
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               VALUES(NEW.branch_uid,'freeform_draft',NEW.draft_uid,NEW.document_uid,'',NEW.content);
               END;
CREATE TRIGGER trg_fts_freeform_draft_update AFTER UPDATE OF status ON writing_freeform_drafts
               WHEN NEW.status='accepted' OR OLD.status='accepted' BEGIN
               DELETE FROM fts_narrative WHERE source_kind='freeform_draft' AND source_uid=NEW.draft_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'freeform_draft',NEW.draft_uid,NEW.document_uid,'',NEW.content
               WHERE NEW.status='accepted';
               END;
CREATE TRIGGER trg_fts_scene_note_insert AFTER INSERT ON writing_scene_notes
               WHEN NEW.lifecycle_state='active' BEGIN
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               VALUES(NEW.branch_uid,'scene_note',NEW.note_uid,NEW.scene_uid,NEW.note_type,NEW.content);
               END;
CREATE TRIGGER trg_fts_ledger_insert AFTER INSERT ON ledger
               WHEN NEW.lifecycle_state='active' AND NEW.assertion_status='active' BEGIN
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               VALUES(NEW.branch_uid,'ledger',NEW.record_uid,NEW.rec_type,NEW.field_path,NEW.now_value);
               END;
CREATE TRIGGER trg_fts_scene_draft_delete AFTER DELETE ON writing_scene_drafts
               BEGIN DELETE FROM fts_narrative WHERE source_kind='scene_draft' AND source_uid=OLD.draft_uid; END;
CREATE TRIGGER trg_fts_chapter_draft_delete AFTER DELETE ON writing_chapter_drafts
               BEGIN DELETE FROM fts_narrative WHERE source_kind='chapter_draft' AND source_uid=OLD.draft_uid; END;
CREATE TRIGGER trg_fts_freeform_draft_delete AFTER DELETE ON writing_freeform_drafts
               BEGIN DELETE FROM fts_narrative WHERE source_kind='freeform_draft' AND source_uid=OLD.draft_uid; END;
CREATE TRIGGER trg_fts_scene_note_delete AFTER DELETE ON writing_scene_notes
               BEGIN DELETE FROM fts_narrative WHERE source_kind='scene_note' AND source_uid=OLD.note_uid; END;
CREATE TRIGGER trg_fts_ledger_delete AFTER DELETE ON ledger
               BEGIN DELETE FROM fts_narrative WHERE source_kind='ledger' AND source_uid=OLD.record_uid; END;
CREATE TRIGGER trg_writing_audit_owner_insert BEFORE INSERT ON writing_audit BEGIN SELECT CASE WHEN NEW.object_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.object_uid AND p.story_uid=br.story_uid) THEN RAISE(ABORT,'audit scene does not belong to branch story') WHEN NEW.object_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE c.chapter_uid=NEW.object_uid AND p.story_uid=br.story_uid) THEN RAISE(ABORT,'audit chapter does not belong to branch story') END; END;
CREATE TRIGGER trg_writing_audit_immutable_update BEFORE UPDATE ON writing_audit BEGIN SELECT RAISE(ABORT,'writing audit is append-only'); END;
CREATE TRIGGER trg_writing_audit_immutable_delete BEFORE DELETE ON writing_audit BEGIN SELECT RAISE(ABORT,'writing audit is append-only'); END;
CREATE TRIGGER trg_freeform_audit_immutable_update BEFORE UPDATE ON writing_freeform_audit BEGIN SELECT RAISE(ABORT,'freeform audit is append-only'); END;
CREATE TRIGGER trg_freeform_audit_immutable_delete BEFORE DELETE ON writing_freeform_audit BEGIN SELECT RAISE(ABORT,'freeform audit is append-only'); END;
CREATE TRIGGER trg_freeform_draft_status_transition BEFORE UPDATE OF status ON writing_freeform_drafts WHEN NEW.status<>OLD.status BEGIN SELECT CASE WHEN NOT ((OLD.status='candidate' AND NEW.status IN ('review','accepted','rejected','archived')) OR (OLD.status='review' AND NEW.status IN ('accepted','rejected','archived')) OR (OLD.status='accepted' AND NEW.status='archived') OR (OLD.status='archived' AND NEW.status='candidate')) THEN RAISE(ABORT,'invalid freeform draft status transition') END; SELECT CASE WHEN NEW.status='archived' AND EXISTS (SELECT 1 FROM writing_freeform_state WHERE accepted_draft_uid=OLD.draft_uid) THEN RAISE(ABORT,'cannot archive the currently accepted freeform draft') END; SELECT CASE WHEN OLD.status IN ('candidate','review') AND NEW.status='archived' AND COALESCE((SELECT action FROM writing_freeform_audit WHERE draft_uid=OLD.draft_uid ORDER BY created_at DESC,audit_uid DESC LIMIT 1),'')<>'archived' THEN RAISE(ABORT,'archive requires an append-only archive audit event') END; SELECT CASE WHEN OLD.status='archived' AND NEW.status='candidate' AND COALESCE((SELECT action FROM writing_freeform_audit WHERE draft_uid=OLD.draft_uid ORDER BY created_at DESC,audit_uid DESC LIMIT 1),'')<>'restored' THEN RAISE(ABORT,'restore requires an append-only restore audit event') END; SELECT CASE WHEN NEW.status='accepted' AND NEW.accepted_at IS NULL THEN RAISE(ABORT,'accepted freeform draft requires accepted_at') END; END;
CREATE TRIGGER trg_cherry_pick_ledger_audit_immutable_update BEFORE UPDATE ON cherry_pick_ledger_audit BEGIN SELECT RAISE(ABORT,'Ledger cherry-pick audit is append-only'); END;
CREATE TRIGGER trg_cherry_pick_ledger_audit_immutable_delete BEFORE DELETE ON cherry_pick_ledger_audit BEGIN SELECT RAISE(ABORT,'Ledger cherry-pick audit is append-only'); END;
CREATE TRIGGER trg_memory_outbox_source_owner_insert BEFORE INSERT ON memory_outbox BEGIN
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
        END;
CREATE TRIGGER trg_memory_outbox_identity_immutable BEFORE UPDATE OF
            task_uid,replay_of_task_uid,replay_actor,branch_uid,source_message_uid,source_swipe_uid,source_revision,
            source_content_hash,source_state_version,task_type,task_schema_version,result_schema_version,target_type,target_uid,
            source_draft_uid,source_draft_hash,profile_id,profile_version,provider_id,provider_type,model_id,config_fingerprint,
            provider_config_version,pin_policy,idempotency_key,input_payload,input_hash,created_at ON memory_outbox
            BEGIN SELECT RAISE(ABORT,'memory outbox task identity is immutable'); END;
CREATE TRIGGER trg_memory_outbox_status_transition BEFORE UPDATE OF status ON memory_outbox
            WHEN NEW.status<>OLD.status BEGIN SELECT CASE WHEN NOT (
            (OLD.status='pending' AND NEW.status IN ('leased','cancelled','quarantined')) OR
            (OLD.status='retry_wait' AND NEW.status IN ('leased','cancelled','quarantined')) OR
            (OLD.status='leased' AND NEW.status IN ('retry_wait','completed','cancelled','quarantined')))
            THEN RAISE(ABORT,'invalid memory outbox status transition') END; END;
CREATE TRIGGER trg_memory_outbox_terminal_immutable BEFORE UPDATE ON memory_outbox
            WHEN OLD.status IN ('completed','cancelled','quarantined')
            BEGIN SELECT RAISE(ABORT,'terminal memory outbox task is immutable'); END;
CREATE TRIGGER chapter_rollup_projections_no_update BEFORE UPDATE ON chapter_rollup_projections BEGIN SELECT RAISE(ABORT,'Chapter rollup archive is immutable'); END;
CREATE TRIGGER chapter_rollup_projections_no_delete BEFORE DELETE ON chapter_rollup_projections BEGIN SELECT RAISE(ABORT,'Chapter rollup archive is immutable'); END;
CREATE TRIGGER chapter_rollup_sources_no_update BEFORE UPDATE ON chapter_rollup_sources BEGIN SELECT RAISE(ABORT,'Chapter rollup archive is immutable'); END;
CREATE TRIGGER chapter_rollup_sources_no_delete BEFORE DELETE ON chapter_rollup_sources BEGIN SELECT RAISE(ABORT,'Chapter rollup archive is immutable'); END;
CREATE TRIGGER trg_writing_scene_placement_owner_insert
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
                END;
CREATE TRIGGER trg_writing_scene_placement_owner_update
                BEFORE UPDATE OF chapter_uid ON writing_scene_placements BEGIN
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
                END;
CREATE TRIGGER trg_writing_scene_placement_identity_immutable
                BEFORE UPDATE OF branch_uid,scene_uid ON writing_scene_placements
                WHEN NEW.branch_uid<>OLD.branch_uid OR NEW.scene_uid<>OLD.scene_uid
                BEGIN SELECT RAISE(ABORT,'scene placement identity is immutable'); END;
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
            END;
CREATE TRIGGER trg_source_policy_audit_no_update
            BEFORE UPDATE ON writing_source_policy_audit BEGIN
            SELECT RAISE(ABORT,'source policy audit is append-only'); END;
CREATE TRIGGER trg_source_policy_audit_no_delete
            BEFORE DELETE ON writing_source_policy_audit BEGIN
            SELECT RAISE(ABORT,'source policy audit is append-only'); END;
CREATE TRIGGER trg_summary_taint_audit_no_update
            BEFORE UPDATE ON branch_summary_taint_audit BEGIN
            SELECT RAISE(ABORT,'Summary taint audit is append-only'); END;
CREATE TRIGGER trg_summary_taint_audit_no_delete
            BEFORE DELETE ON branch_summary_taint_audit BEGIN
            SELECT RAISE(ABORT,'Summary taint audit is append-only'); END;
CREATE TRIGGER trg_event_actor_resolution_audit_no_update
            BEFORE UPDATE ON event_actor_resolution_audit BEGIN
            SELECT RAISE(ABORT,'event actor resolution audit is append-only'); END;
CREATE TRIGGER trg_event_actor_resolution_audit_no_delete
            BEFORE DELETE ON event_actor_resolution_audit BEGIN
            SELECT RAISE(ABORT,'event actor resolution audit is append-only'); END;
CREATE TRIGGER trg_writing_object_state_owner_insert BEFORE INSERT ON writing_object_state BEGIN
 SELECT CASE
 WHEN NEW.object_type='book' AND NOT EXISTS (SELECT 1 FROM writing_books b JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE b.book_uid=NEW.object_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing book does not belong to branch story')
 WHEN NEW.object_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE c.chapter_uid=NEW.object_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing chapter does not belong to branch story')
 WHEN NEW.object_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.object_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing scene does not belong to branch story') END;
END;
CREATE TRIGGER trg_writing_object_state_owner_update BEFORE UPDATE OF branch_uid,object_type,object_uid ON writing_object_state BEGIN
 SELECT CASE
 WHEN NEW.object_type='book' AND NOT EXISTS (SELECT 1 FROM writing_books b JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE b.book_uid=NEW.object_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing book does not belong to branch story')
 WHEN NEW.object_type='chapter' AND NOT EXISTS (SELECT 1 FROM writing_chapters c JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE c.chapter_uid=NEW.object_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing chapter does not belong to branch story')
 WHEN NEW.object_type='scene' AND NOT EXISTS (SELECT 1 FROM writing_scenes s JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid JOIN writing_books b ON b.book_uid=c.book_uid JOIN writing_projects p ON p.project_uid=b.project_uid JOIN branches br ON br.branch_uid=NEW.branch_uid WHERE s.scene_uid=NEW.object_uid AND p.story_uid=br.story_uid)
 THEN RAISE(ABORT,'writing scene does not belong to branch story') END;
END;
CREATE TRIGGER trg_wos_state_ai AFTER INSERT ON writing_object_state BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid; END;
CREATE TRIGGER trg_wos_state_au AFTER UPDATE ON writing_object_state WHEN OLD.branch_uid IS NOT NEW.branch_uid OR OLD.object_type IS NOT NEW.object_type OR OLD.object_uid IS NOT NEW.object_uid OR OLD.status IS NOT NEW.status OR OLD.outline_text IS NOT NEW.outline_text OR OLD.accepted_draft_uid IS NOT NEW.accepted_draft_uid OR OLD.metadata IS NOT NEW.metadata OR OLD.content_hash IS NOT NEW.content_hash OR OLD.lifecycle_state IS NOT NEW.lifecycle_state OR OLD.updated_at IS NOT NEW.updated_at BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; UPDATE branches SET state_version=state_version+1 WHERE branch_uid=NEW.branch_uid AND NEW.branch_uid<>OLD.branch_uid; END;
CREATE TRIGGER trg_wos_state_ad AFTER DELETE ON writing_object_state BEGIN UPDATE branches SET state_version=state_version+1 WHERE branch_uid=OLD.branch_uid; END;
CREATE TRIGGER trg_writing_accept_scene_insert BEFORE INSERT ON writing_object_state
 WHEN NEW.accepted_draft_uid IS NOT NULL AND NEW.object_type='scene' BEGIN
 SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scene_drafts d WHERE d.branch_uid=NEW.branch_uid
  AND d.scene_uid=NEW.object_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
 THEN RAISE(ABORT,'accepted scene draft pointer mismatch') END;
END;
CREATE TRIGGER trg_writing_accept_chapter_insert BEFORE INSERT ON writing_object_state
 WHEN NEW.accepted_draft_uid IS NOT NULL AND NEW.object_type='chapter' BEGIN
 SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_chapter_drafts d WHERE d.branch_uid=NEW.branch_uid
  AND d.chapter_uid=NEW.object_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
 THEN RAISE(ABORT,'accepted chapter draft pointer mismatch') END;
END;
CREATE TRIGGER trg_writing_accept_scene_update BEFORE UPDATE OF accepted_draft_uid,branch_uid,object_type,object_uid
 ON writing_object_state WHEN NEW.accepted_draft_uid IS NOT NULL AND NEW.object_type='scene' BEGIN
 SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_scene_drafts d WHERE d.branch_uid=NEW.branch_uid
  AND d.scene_uid=NEW.object_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
 THEN RAISE(ABORT,'accepted scene draft pointer mismatch') END;
END;
CREATE TRIGGER trg_writing_accept_chapter_update BEFORE UPDATE OF accepted_draft_uid,branch_uid,object_type,object_uid
 ON writing_object_state WHEN NEW.accepted_draft_uid IS NOT NULL AND NEW.object_type='chapter' BEGIN
 SELECT CASE WHEN NOT EXISTS (SELECT 1 FROM writing_chapter_drafts d WHERE d.branch_uid=NEW.branch_uid
  AND d.chapter_uid=NEW.object_uid AND d.draft_uid=NEW.accepted_draft_uid AND d.status='accepted')
 THEN RAISE(ABORT,'accepted chapter draft pointer mismatch') END;
END;
CREATE TRIGGER trg_writing_scene_placement_state_ai AFTER INSERT ON writing_object_state WHEN NEW.object_type='scene' BEGIN 
                UPDATE writing_scene_placements
                SET visibility_state=CASE
                    WHEN NEW.lifecycle_state='tombstoned' THEN 'tombstoned'
                    WHEN NEW.status='archived' THEN 'archived'
                    WHEN NEW.lifecycle_state='active' THEN 'active'
                    ELSE 'inactive' END
                WHERE branch_uid=NEW.branch_uid AND scene_uid=NEW.object_uid
            ; END;
CREATE TRIGGER trg_writing_scene_placement_state_au AFTER UPDATE OF status,lifecycle_state ON writing_object_state WHEN NEW.object_type='scene' BEGIN 
                UPDATE writing_scene_placements
                SET visibility_state=CASE
                    WHEN NEW.lifecycle_state='tombstoned' THEN 'tombstoned'
                    WHEN NEW.status='archived' THEN 'archived'
                    WHEN NEW.lifecycle_state='active' THEN 'active'
                    ELSE 'inactive' END
                WHERE branch_uid=NEW.branch_uid AND scene_uid=NEW.object_uid
            ; END;
CREATE TRIGGER trg_scene_delete_receipts_no_update
            BEFORE UPDATE ON scene_delete_receipts BEGIN
            SELECT RAISE(ABORT,'scene delete receipts are append-only'); END;
CREATE TRIGGER trg_scene_delete_receipts_no_delete
            BEFORE DELETE ON scene_delete_receipts BEGIN
            SELECT RAISE(ABORT,'scene delete receipts are append-only'); END;
CREATE TRIGGER trg_fts_scene_note_update AFTER UPDATE OF lifecycle_state,content,note_type ON writing_scene_notes
               BEGIN
               DELETE FROM fts_narrative WHERE source_kind='scene_note' AND source_uid=NEW.note_uid;
               INSERT INTO fts_narrative(branch_uid,source_kind,source_uid,parent_uid,title,body)
               SELECT NEW.branch_uid,'scene_note',NEW.note_uid,NEW.scene_uid,NEW.note_type,NEW.content
               WHERE NEW.lifecycle_state='active';
               END;

-- schema version (squashed bootstrap: 0.2.11 fresh install)
INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', '0.2.11');
