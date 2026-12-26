"""Staged 0.2.0 placement backfill primitives; caller owns the transaction."""
from .ordering import DIGITS as ALPHABET, generate_key_between, generate_n_keys_between, validate_key

# Safety cap for untrusted legacy data, not a fixed-width key space.
CAPACITY = 1_000_001
REBALANCE_KEY_LENGTH = 32
MAX_SCENE_SORT_KEY_LENGTH = REBALANCE_KEY_LENGTH


def evenly_spaced_keys(count):
    if type(count) is not int or count < 0 or count >= CAPACITY - 1:
        raise ValueError("invalid placement count")
    return generate_n_keys_between(None, None, count)


def expected_placements(db):
    """Build one branch-local placement for every story-visible scene.

    writing_scenes remains the story-shared identity catalog in 0.1.x. A
    branch may legitimately lack a writing_object_state row for a scene, so
    absence of that optional state must not make the scene disappear during
    migration. Explicit branch state overrides default visibility/status.
    Caller holds the migration write transaction.
    """
    audit = audit_placement_ownership(db)
    if not audit["safe_to_backfill"]:
        raise ValueError("ambiguous scene placement ownership: " + repr(audit))
    rows = db.query("""
        SELECT b.branch_uid,s.scene_uid,s.chapter_uid,s.order_index,
               COALESCE(o.status,s.status) AS status,
               COALESCE(o.lifecycle_state,'active') AS lifecycle_state,
               COALESCE(o.updated_at,s.updated_at) AS updated_at
        FROM writing_scenes s
        JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid
        JOIN writing_books bk ON bk.book_uid=c.book_uid
        JOIN writing_projects p ON p.project_uid=bk.project_uid
        JOIN branches b ON b.story_uid=p.story_uid
        LEFT JOIN writing_object_state o ON o.branch_uid=b.branch_uid
            AND o.object_type='scene' AND o.object_uid=s.scene_uid
        ORDER BY b.branch_uid,s.chapter_uid,s.order_index,s.scene_uid
    """)
    groups = {}
    for row in rows:
        groups.setdefault((row["branch_uid"],row["chapter_uid"]),[]).append(row)
    expected = []
    for group in groups.values():
        for row,key in zip(group,evenly_spaced_keys(len(group))):
            expected.append((row["branch_uid"], row["scene_uid"], row["chapter_uid"], key,
                 "tombstoned" if row["lifecycle_state"]=="tombstoned" else
                 "archived" if row["status"]=="archived" else
                 "active" if row["lifecycle_state"]=="active" else "inactive",
                 row["updated_at"]))
    return sorted(expected)


def backfill_placements(db):
    """Insert the complete projection; caller owns the transaction."""
    expected = expected_placements(db)
    for placement in expected:
        db.exec("""INSERT INTO writing_scene_placements
            (branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at)
            VALUES (?,?,?,?,?,?)""", placement)
    return len(expected)


def verify_placements(db):
    """Verify projection integrity without comparing branch-local order to legacy indices.

    Once a branch has moved a scene, writing_scenes.chapter_uid/order_index are
    historical identity metadata, not an ordering source. Re-running migration
    verification must therefore validate ownership, cardinality, Base62 keys,
    visibility and foreign keys, never demand parity with the old shared order.
    """
    counts = db.query("""
        SELECT
          (SELECT COUNT(*) FROM writing_scene_placements) AS actual_count,
          (SELECT COUNT(*) FROM writing_scenes s
             JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid
             JOIN writing_books bk ON bk.book_uid=c.book_uid
             JOIN writing_projects p ON p.project_uid=bk.project_uid
             JOIN branches b ON b.story_uid=p.story_uid) AS expected_count
    """)[0]
    if counts["actual_count"] != counts["expected_count"]:
        raise ValueError("placement projection cardinality mismatch")
    invalid_owners = db.query("""
        SELECT COUNT(*) AS n
        FROM writing_scene_placements pl
        JOIN writing_scenes s ON s.scene_uid=pl.scene_uid
        JOIN writing_chapters source_c ON source_c.chapter_uid=s.chapter_uid
        JOIN writing_books source_bk ON source_bk.book_uid=source_c.book_uid
        JOIN writing_projects source_p ON source_p.project_uid=source_bk.project_uid
        JOIN writing_chapters target_c ON target_c.chapter_uid=pl.chapter_uid
        JOIN writing_books target_bk ON target_bk.book_uid=target_c.book_uid
        JOIN writing_projects target_p ON target_p.project_uid=target_bk.project_uid
        JOIN branches b ON b.branch_uid=pl.branch_uid
        WHERE source_p.story_uid<>target_p.story_uid
           OR source_p.story_uid<>b.story_uid
           OR target_p.story_uid<>b.story_uid
    """)[0]["n"]
    if invalid_owners:
        raise ValueError("placement scene/chapter does not belong to branch story")
    rows = db.query("""
        SELECT pl.branch_uid,pl.scene_uid,pl.sort_key,pl.visibility_state,
               COALESCE(o.status,s.status) AS object_status,
               COALESCE(o.lifecycle_state,'active') AS lifecycle_state
        FROM writing_scene_placements pl
        JOIN writing_scenes s ON s.scene_uid=pl.scene_uid
        LEFT JOIN writing_object_state o ON o.branch_uid=pl.branch_uid
          AND o.object_type='scene' AND o.object_uid=pl.scene_uid
    """)
    for row in rows:
        key = row["sort_key"]
        if not isinstance(key,str) or len(key)>256:
            raise ValueError("invalid placement sort key length")
        try:
            validate_key(key)
        except (TypeError,ValueError) as exc:
            raise ValueError("invalid fractional placement key") from exc
        expected_visibility = (
            "tombstoned" if row["lifecycle_state"]=="tombstoned" else
            "archived" if row["object_status"]=="archived" else
            "active" if row["lifecycle_state"]=="active" else "inactive")
        if row["visibility_state"] not in VISIBILITY_STATES:
            raise ValueError("invalid placement visibility")
        if row["visibility_state"] != expected_visibility:
            raise ValueError("placement visibility differs from branch object lifecycle")
    if db.query("PRAGMA foreign_key_check(writing_scene_placements)"):
        raise ValueError("placement foreign key check failed")
    return counts["actual_count"]


def audit_legacy_shared_order_mutations(db):
    """Find old global-order edits that cannot be reconstructed per branch.

    If a sibling branch already existed when the old operation ran, changing
    the shared scene order may have changed both branches. New placement-aware
    operations use the branch-local actor marker and are intentionally excluded.
    NULL actor is historical unknown provenance, never evidence of a local write.
    """
    if not db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_audit'"):
        return {"safe_to_migrate":True,"ambiguous":[]}
    rows = db.query("""
        SELECT a.branch_uid,a.object_uid,a.action,a.created_at,b.story_uid
        FROM writing_audit a JOIN branches b ON b.branch_uid=a.branch_uid
        WHERE a.object_type='scene'
          AND a.action IN ('scene_moved','scene_split','scene_merge')
          AND (a.actor IS NULL OR a.actor NOT LIKE 'branch-local:%')
        ORDER BY a.created_at,a.audit_uid
    """)
    ambiguous = []
    for row in rows:
        siblings = db.query("""
            SELECT branch_uid FROM branches
            WHERE story_uid=? AND branch_uid<>? AND created_at<=?
            ORDER BY branch_uid
        """, (row["story_uid"],row["branch_uid"],row["created_at"]))
        if siblings:
            ambiguous.append({
                "branch_uid":row["branch_uid"],"scene_uid":row["object_uid"],
                "action":row["action"],"created_at":row["created_at"],
                "sibling_branches":[item["branch_uid"] for item in siblings]})
    return {"safe_to_migrate":not ambiguous,"ambiguous":ambiguous}


def upgrade_fixed_width_placement_table(db):
    """Convert the early fixed-width staging table without losing branch order.

    Caller owns the write transaction. Existing local order is preserved;
    missing branch/scene pairs from the first optional-state backfill are
    appended to their legacy chapter in deterministic order.
    """
    definitions = db.query(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'")
    if not definitions:
        return 0
    sql = "".join(str(definitions[0]["sql"] or "").lower().split())
    if "length(sort_key)=10" not in sql:
        return 0
    if db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements_fixed_legacy'"):
        raise ValueError("legacy placement conversion table already exists")
    current = [dict(row) for row in db.query("""
        SELECT branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at
        FROM writing_scene_placements
        ORDER BY branch_uid,chapter_uid,sort_key COLLATE BINARY,scene_uid
    """)]
    known = {(row["branch_uid"],row["scene_uid"]) for row in current}
    expected = expected_placements(db)
    expected_pairs = {(row[0],row[1]) for row in expected}
    if known - expected_pairs:
        raise ValueError("legacy placement table contains foreign scene owner")
    missing = db.query("""
        SELECT b.branch_uid,s.scene_uid,s.chapter_uid,s.order_index,
               COALESCE(o.status,s.status) AS status,
               COALESCE(o.lifecycle_state,'active') AS lifecycle_state,
               COALESCE(o.updated_at,s.updated_at) AS updated_at
        FROM writing_scenes s
        JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid
        JOIN writing_books bk ON bk.book_uid=c.book_uid
        JOIN writing_projects p ON p.project_uid=bk.project_uid
        JOIN branches b ON b.story_uid=p.story_uid
        LEFT JOIN writing_object_state o ON o.branch_uid=b.branch_uid
            AND o.object_type='scene' AND o.object_uid=s.scene_uid
        WHERE NOT EXISTS (SELECT 1 FROM writing_scene_placements pl
            WHERE pl.branch_uid=b.branch_uid AND pl.scene_uid=s.scene_uid)
        ORDER BY b.branch_uid,s.chapter_uid,s.order_index,s.scene_uid
    """)
    groups = {}
    for row in current:
        groups.setdefault((row["branch_uid"],row["chapter_uid"]),[]).append({
            "branch_uid":row["branch_uid"],"scene_uid":row["scene_uid"],
            "chapter_uid":row["chapter_uid"],"old_sort_key":row["sort_key"],
            "visibility_state":row["visibility_state"],"updated_at":row["updated_at"],
            "missing":False})
    for row in missing:
        lifecycle = row["lifecycle_state"]
        visibility = ("tombstoned" if lifecycle=="tombstoned" else
                      "archived" if row["status"]=="archived" else
                      "active" if lifecycle=="active" else "inactive")
        groups.setdefault((row["branch_uid"],row["chapter_uid"]),[]).append({
            "branch_uid":row["branch_uid"],"scene_uid":row["scene_uid"],
            "chapter_uid":row["chapter_uid"],"old_sort_key":None,
            "visibility_state":visibility,"updated_at":row["updated_at"],
            "missing":True,"legacy_order":row["order_index"]})
    db.exec("ALTER TABLE writing_scene_placements RENAME TO writing_scene_placements_fixed_legacy")
    db.exec("""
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
        )
    """)
    converted = 0
    for group in groups.values():
        group.sort(key=lambda row: (
            1 if row["missing"] else 0,
            row.get("legacy_order",0) if row["missing"] else row["old_sort_key"],
            row["scene_uid"]))
        keys = evenly_spaced_keys(len(group))
        for row,key in zip(group,keys):
            db.exec("""INSERT INTO writing_scene_placements
                (branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at)
                VALUES (?,?,?,?,?,?)""",
                (row["branch_uid"],row["scene_uid"],row["chapter_uid"],key,
                 row["visibility_state"],row["updated_at"]))
            converted += 1
    db.exec("DROP TABLE writing_scene_placements_fixed_legacy")
    return converted


def prepare_placement_table(db):
    """Create, convert and verify the canonical placement projection.

    The caller owns the write transaction. Production schema upgrades call this
    from _mig_020; explicit callers in migration tests must use the same
    serialized transaction boundary. Existing projections are verified, never
    silently rebuilt from legacy global order.
    """
    existed = bool(db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"))
    if existed:
        upgrade_fixed_width_placement_table(db)
    db.exec("""
        CREATE TABLE IF NOT EXISTS writing_scene_placements (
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
        )
    """)
    # Existing empty projections must be verified, not silently reconstructed.
    if existed:
        return verify_placements(db)
    count = backfill_placements(db)
    actual = db.query("SELECT COUNT(*) AS n FROM writing_scene_placements")[0]["n"]
    if actual != count:
        raise ValueError("placement backfill cardinality mismatch")
    return verify_placements(db)


def initialize_branch_placements(db, branch_uid, source_branch_uid=None):
    """Initialize a new branch from legacy order or an exact parent snapshot.

    Caller owns the branch-creation transaction. Forks preserve parent keys and
    visibility. Root branches use story-shared legacy order. Existing non-empty
    targets are verified; they are never silently overwritten.
    """
    branches = db.query("SELECT story_uid FROM branches WHERE branch_uid=?", (branch_uid,))
    if not branches:
        raise ValueError("unknown target branch")
    target_story = branches[0]["story_uid"]
    existing = [dict(r) for r in db.query(
        "SELECT * FROM writing_scene_placements WHERE branch_uid=? "
        "ORDER BY chapter_uid,sort_key COLLATE BINARY,scene_uid", (branch_uid,))]
    if source_branch_uid is not None:
        source = db.query("SELECT story_uid FROM branches WHERE branch_uid=?", (source_branch_uid,))
        if not source or source[0]["story_uid"] != target_story:
            raise ValueError("source branch does not belong to target story")
        source_rows = [dict(r) for r in db.query(
            "SELECT chapter_uid,scene_uid,sort_key,visibility_state,updated_at "
            "FROM writing_scene_placements WHERE branch_uid=? "
            "ORDER BY chapter_uid,sort_key COLLATE BINARY,scene_uid", (source_branch_uid,))]
        if existing:
            comparable = [(r["chapter_uid"],r["scene_uid"],r["sort_key"],r["visibility_state"],r["updated_at"])
                          for r in existing]
            expected = [(r["chapter_uid"],r["scene_uid"],r["sort_key"],r["visibility_state"],r["updated_at"])
                        for r in source_rows]
            if comparable != expected:
                raise ValueError("existing fork placements differ from parent snapshot")
            return len(existing)
        for row in source_rows:
            db.exec("""INSERT INTO writing_scene_placements
                (branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at)
                VALUES (?,?,?,?,?,?)""",
                (branch_uid,row["scene_uid"],row["chapter_uid"],row["sort_key"],
                 row["visibility_state"],row["updated_at"]))
        return len(source_rows)

    expected = [row for row in expected_placements(db) if row[0] == branch_uid]
    if existing:
        verify_placements(db)
        return len(existing)
    for row in expected:
        db.exec("""INSERT INTO writing_scene_placements
            (branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at)
            VALUES (?,?,?,?,?,?)""", row)
    return len(expected)


def audit_placement_ownership(db):
    """Read-only migration preflight; report blockers without creating DDL."""
    checks = {
        "orphan_scenes": """
            SELECT COUNT(*) AS n FROM writing_scenes s
            JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid
            JOIN writing_books bk ON bk.book_uid=c.book_uid
            JOIN writing_projects p ON p.project_uid=bk.project_uid
            WHERE NOT EXISTS (SELECT 1 FROM branches b WHERE b.story_uid=p.story_uid)
        """,
        "unresolved_owners": """
            SELECT COUNT(*) AS n FROM writing_object_state o
            WHERE o.object_type='scene' AND NOT EXISTS (
                SELECT 1 FROM writing_scenes s
                JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid
                JOIN writing_books bk ON bk.book_uid=c.book_uid
                JOIN writing_projects p ON p.project_uid=bk.project_uid
                JOIN branches b ON b.branch_uid=o.branch_uid AND b.story_uid=p.story_uid
                WHERE s.scene_uid=o.object_uid)
        """,
        "duplicate_branch_scene": """
            SELECT COUNT(*) AS n FROM (
                SELECT branch_uid,object_uid FROM writing_object_state
                WHERE object_type='scene' GROUP BY branch_uid,object_uid HAVING COUNT(*)>1)
        """,
        "legacy_order_collisions": """
            SELECT COUNT(*) AS n FROM (
                SELECT o.branch_uid,s.chapter_uid,s.order_index FROM writing_scenes s
                JOIN writing_object_state o ON o.object_uid=s.scene_uid AND o.object_type='scene'
                GROUP BY o.branch_uid,s.chapter_uid,s.order_index HAVING COUNT(*)>1)
        """,
    }
    result = {name: db.query(sql)[0]["n"] for name, sql in checks.items()}
    result["safe_to_backfill"] = not any(result.values())
    return result


def read_staged_chapter_placements(db, branch_uid, chapter_uid, include_archived=False):
    """Explicit opt-in projection reader; never falls back to global scene order."""
    if type(include_archived) is not bool:
        raise ValueError("include_archived must be boolean")
    ownership = db.query("""
        SELECT 1 FROM writing_chapters c
        JOIN writing_books bk ON bk.book_uid=c.book_uid
        JOIN writing_projects p ON p.project_uid=bk.project_uid
        JOIN branches b ON b.story_uid=p.story_uid
        WHERE b.branch_uid=? AND c.chapter_uid=?
    """, (branch_uid, chapter_uid))
    if not ownership:
        raise ValueError("chapter does not belong to branch story")
    return [dict(row) for row in db.query("""
        SELECT scene_uid,chapter_uid,sort_key,visibility_state,updated_at
        FROM writing_scene_placements
        WHERE branch_uid=? AND chapter_uid=?
          AND (visibility_state='active' OR (?=1 AND visibility_state='archived'))
        ORDER BY sort_key COLLATE BINARY,scene_uid
    """, (branch_uid, chapter_uid, int(include_archived)))]

VISIBILITY_STATES = frozenset(("active", "inactive", "archived", "tombstoned"))


def read_branch_placements(db, branch_uid, chapter_uid, *, visibility=("active",),
                           after_key=None, limit=None):
    """Read canonical branch-local placements without legacy fallback.

    Caller owns the read/write transaction when combining this with other
    queries. This reader is shared by production hierarchy, Summary and
    branch-local writer paths; it never falls back to global scene order.
    """
    if not isinstance(branch_uid, str) or not branch_uid or not isinstance(chapter_uid, str) or not chapter_uid:
        raise ValueError("branch_uid and chapter_uid are required")
    if isinstance(visibility, str):
        raise ValueError("visibility must be a collection")
    states = tuple(visibility)
    if not states or any(not isinstance(s, str) or s not in VISIBILITY_STATES for s in states):
        raise ValueError("invalid placement visibility")
    if after_key is not None:
        validate_key(after_key)
    if limit is not None and (type(limit) is not int or not 1 <= limit <= 1000):
        raise ValueError("limit must be between 1 and 1000")
    if not db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"):
        raise RuntimeError("placement projection is not prepared")
    ownership = db.query("""
        SELECT 1 FROM branches b
        JOIN writing_chapters c ON c.chapter_uid=?
        JOIN writing_books bk ON bk.book_uid=c.book_uid
        JOIN writing_projects p ON p.project_uid=bk.project_uid
        WHERE b.branch_uid=? AND b.story_uid=p.story_uid
    """, (chapter_uid, branch_uid))
    if not ownership:
        raise ValueError("chapter does not belong to branch story")
    marks = ",".join("?" for _ in states)
    sql = """SELECT branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at
        FROM writing_scene_placements WHERE branch_uid=? AND chapter_uid=?
        AND visibility_state IN (""" + marks + ")"
    args = [branch_uid, chapter_uid, *states]
    if after_key is not None:
        sql += " AND sort_key COLLATE BINARY > ?"
        args.append(after_key)
    sql += " ORDER BY sort_key COLLATE BINARY"
    if limit is not None:
        sql += " LIMIT ?"
        args.append(limit)
    return db.query(sql, tuple(args))


def reorder_branch_placements(db, branch_uid, chapter_uid, scene_uids, *,
                              expected_order, updated_at):
    """Reorder all placements in one branch/chapter under a caller write transaction.

    BEGIN IMMEDIATE (or equivalent serialized write ownership) is required.
    Production move/reorder code includes hidden placements to preserve their
    relative slots. The caller rolls back on any exception; this helper never
    begins or commits a transaction itself.
    """
    if not isinstance(branch_uid, str) or not branch_uid or not isinstance(chapter_uid, str) or not chapter_uid:
        raise ValueError("branch_uid and chapter_uid are required")
    if type(updated_at) is not int or updated_at < 0:
        raise ValueError("invalid placement timestamp")
    if isinstance(scene_uids, (str, bytes)) or isinstance(expected_order, (str, bytes)):
        raise ValueError("scene orders must be sequences")
    desired, expected = list(scene_uids), list(expected_order)
    for order in (desired, expected):
        if any(not isinstance(uid, str) or not uid for uid in order) or len(set(order)) != len(order):
            raise ValueError("invalid or duplicate scene uid")
    rows = read_branch_placements(db, branch_uid, chapter_uid,
        visibility=("active", "inactive", "archived", "tombstoned"))
    current = [row["scene_uid"] for row in rows]
    if current != expected:
        raise ValueError("stale placement order")
    if len(desired) != len(current) or set(desired) != set(current):
        raise ValueError("reorder must contain exactly the chapter placements")
    if desired == current:
        return False
    keys = [row["sort_key"] for row in rows]
    # Valid fractional keys below the existing minimum form a disjoint
    # temporary namespace, avoiding UNIQUE collisions during permutation.
    temporary = generate_n_keys_between(None, keys[0], len(keys))
    for uid, key in zip(desired, temporary):
        db.exec("""UPDATE writing_scene_placements SET sort_key=?
            WHERE branch_uid=? AND chapter_uid=? AND scene_uid=?""",
            (key, branch_uid, chapter_uid, uid))
    for uid, key in zip(desired, keys):
        db.exec("""UPDATE writing_scene_placements SET sort_key=?,updated_at=?
            WHERE branch_uid=? AND chapter_uid=? AND scene_uid=?""",
            (key, updated_at, branch_uid, chapter_uid, uid))
    final = read_branch_placements(db, branch_uid, chapter_uid,
        visibility=("active", "inactive", "archived", "tombstoned"))
    if [row["scene_uid"] for row in final] != desired:
        raise RuntimeError("placement reorder verification failed")
    return True


def move_branch_placement(db, branch_uid, scene_uid, source_chapter_uid,
                          target_chapter_uid, *, expected_source, expected_target,
                          target_index, updated_at):
    """Move a placement between chapters without mutating shared scene identity.

    Caller must hold the serialized write transaction. The legacy
    writing_scenes.chapter_uid/order_index columns remain identity-era
    metadata; production readers use this branch-local placement instead.
    """
    if source_chapter_uid == target_chapter_uid:
        raise ValueError("use reorder for same-chapter movement")
    states = ("active", "inactive", "archived", "tombstoned")
    source = read_branch_placements(db, branch_uid, source_chapter_uid, visibility=states)
    target = read_branch_placements(db, branch_uid, target_chapter_uid, visibility=states)
    source_ids = [r["scene_uid"] for r in source]
    target_ids = [r["scene_uid"] for r in target]
    if source_ids != list(expected_source) or target_ids != list(expected_target):
        raise ValueError("stale placement order")
    if scene_uid not in source_ids:
        raise ValueError("scene not in source chapter")
    if type(target_index) is not int or not 0 <= target_index <= len(target_ids):
        raise ValueError("invalid target index")
    if type(updated_at) is not int or updated_at < 0:
        raise ValueError("invalid placement timestamp")
    temporary = generate_key_between(target[-1]["sort_key"] if target else None, None)
    db.exec("""UPDATE writing_scene_placements
        SET chapter_uid=?,sort_key=?,updated_at=?
        WHERE branch_uid=? AND scene_uid=? AND chapter_uid=?""",
        (target_chapter_uid, temporary, updated_at, branch_uid, scene_uid, source_chapter_uid))
    desired = target_ids[:target_index] + [scene_uid] + target_ids[target_index:]
    reorder_branch_placements(db, branch_uid, target_chapter_uid, desired,
        expected_order=target_ids + [scene_uid], updated_at=updated_at)
    actual_source = read_branch_placements(db, branch_uid, source_chapter_uid, visibility=states)
    if [r["scene_uid"] for r in actual_source] != [uid for uid in source_ids if uid != scene_uid]:
        raise RuntimeError("source placement verification failed")
    return True


def insert_scene_placements_all_branches(db, scene_uid, physical_chapter_uid, *,
                                        updated_at, after_scene_uid=None):
    """Insert a new story-shared scene into every branch's local chapter order.

    Existing branch layouts may have moved the anchor to different chapters;
    the new scene follows that anchor independently in each branch. Caller
    owns the write transaction. This keeps legacy scene identity shared while
    preventing one branch's sequence numbers from mutating another branch.
    """
    if type(updated_at) is not int or updated_at < 0:
        raise ValueError("invalid placement timestamp")
    scene_rows = db.query("""
        SELECT s.status,p.story_uid FROM writing_scenes s
        JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid
        JOIN writing_books bk ON bk.book_uid=c.book_uid
        JOIN writing_projects p ON p.project_uid=bk.project_uid
        WHERE s.scene_uid=? AND c.chapter_uid=?
    """, (scene_uid, physical_chapter_uid))
    if len(scene_rows) != 1:
        raise ValueError("scene does not belong to physical chapter")
    story_uid = scene_rows[0]["story_uid"]
    branches = db.query("SELECT branch_uid FROM branches WHERE story_uid=? ORDER BY branch_uid",
                        (story_uid,))
    if not branches:
        raise ValueError("scene story has no branches")
    results = []
    for branch in branches:
        branch_uid = branch["branch_uid"]
        if db.query("SELECT 1 FROM writing_scene_placements WHERE branch_uid=? AND scene_uid=?",
                    (branch_uid, scene_uid)):
            raise ValueError("scene placement already exists")
        if after_scene_uid is None:
            chapter_uid = physical_chapter_uid
            anchor = None
        else:
            anchors = db.query("""
                SELECT chapter_uid,sort_key FROM writing_scene_placements
                WHERE branch_uid=? AND scene_uid=?
            """, (branch_uid, after_scene_uid))
            if len(anchors) != 1:
                raise ValueError("split anchor placement missing or ambiguous")
            chapter_uid = anchors[0]["chapter_uid"]
            anchor = dict(anchors[0])
        rows = db.query("""
            SELECT scene_uid,sort_key FROM writing_scene_placements
            WHERE branch_uid=? AND chapter_uid=?
            ORDER BY sort_key COLLATE BINARY,scene_uid
        """, (branch_uid, chapter_uid))
        if anchor is None:
            left = rows[-1]["sort_key"] if rows else None
            right = None
        else:
            positions = [i for i,row in enumerate(rows) if row["scene_uid"] == after_scene_uid]
            if len(positions) != 1:
                raise ValueError("split anchor is not in its branch chapter")
            pos = positions[0]
            left = rows[pos]["sort_key"]
            right = rows[pos+1]["sort_key"] if pos+1 < len(rows) else None
        key = generate_key_between(left, right)
        state = db.query("""
            SELECT status,lifecycle_state FROM writing_object_state
            WHERE branch_uid=? AND object_type='scene' AND object_uid=?
        """, (branch_uid,scene_uid))
        status = state[0]["status"] if state else scene_rows[0]["status"]
        lifecycle = state[0]["lifecycle_state"] if state else "active"
        visibility = ("tombstoned" if lifecycle == "tombstoned" else
                      "archived" if status == "archived" else
                      "active" if lifecycle == "active" else "inactive")
        db.exec("""INSERT INTO writing_scene_placements
            (branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at)
            VALUES (?,?,?,?,?,?)""",
            (branch_uid,scene_uid,chapter_uid,key,visibility,updated_at))
        if len(key) > REBALANCE_KEY_LENGTH:
            rebalance_branch_placements(db,branch_uid,chapter_uid,updated_at=updated_at)
        results.append({"branch_uid":branch_uid,"chapter_uid":chapter_uid,"sort_key":key})
    return results


def set_branch_placement_visibility(db, branch_uid, scene_uid, visibility_state, updated_at):
    if visibility_state not in VISIBILITY_STATES:
        raise ValueError("invalid placement visibility")
    if type(updated_at) is not int or updated_at < 0:
        raise ValueError("invalid placement timestamp")
    cur = db.exec("""UPDATE writing_scene_placements SET visibility_state=?,updated_at=?
        WHERE branch_uid=? AND scene_uid=?""",
        (visibility_state,updated_at,branch_uid,scene_uid))
    if getattr(cur,"rowcount",0) != 1:
        raise ValueError("branch scene placement missing or ambiguous")
    return True


def rebalance_branch_placements(db, branch_uid, chapter_uid, *, updated_at):
    """Rebalance production fractional keys only when one exceeds the soft limit.

    Caller holds the serialized write transaction. Existing visible and hidden
    relative ordering is preserved; the helper never commits independently.
    """
    if type(updated_at) is not int or updated_at < 0:
        raise ValueError("invalid placement timestamp")
    states = ("active", "inactive", "archived", "tombstoned")
    rows = read_branch_placements(db, branch_uid, chapter_uid, visibility=states)
    old = [r["sort_key"] for r in rows]
    if not any(len(k) > REBALANCE_KEY_LENGTH for k in old):
        return False
    fresh = generate_n_keys_between(None, None, len(old))
    # Temporary keys must be disjoint from both old and final key sets.
    temporary = generate_n_keys_between(None, min(old[0], fresh[0]), len(old))
    # Fresh keys can overlap old keys, but all rows move out first.
    for row, key in zip(rows, temporary):
        db.exec("UPDATE writing_scene_placements SET sort_key=? WHERE branch_uid=? AND scene_uid=?",
                (key, branch_uid, row["scene_uid"]))
    for row, key in zip(rows, fresh):
        db.exec("UPDATE writing_scene_placements SET sort_key=?,updated_at=? WHERE branch_uid=? AND scene_uid=?",
                (key, updated_at, branch_uid, row["scene_uid"]))
    final = read_branch_placements(db, branch_uid, chapter_uid, visibility=states)
    if [r["scene_uid"] for r in final] != [r["scene_uid"] for r in rows]:
        raise RuntimeError("placement rebalance verification failed")
    return True
