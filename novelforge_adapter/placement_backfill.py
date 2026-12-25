"""Staged 0.2.0 placement backfill primitives; caller owns the transaction."""
from .ordering import DIGITS as ALPHABET, generate_key_between, generate_n_keys_between, validate_key

# Safety cap for untrusted legacy data, not a fixed-width key space.
CAPACITY = 1_000_001
REBALANCE_KEY_LENGTH = 32


def evenly_spaced_keys(count):
    if type(count) is not int or count < 0 or count >= CAPACITY - 1:
        raise ValueError("invalid placement count")
    return generate_n_keys_between(None, None, count)


def expected_placements(db):
    """Materialize explicitly owned scene states; reject missing/foreign owners.

    The caller MUST hold the migration write transaction. No commit here.
    """
    rows = db.query("""
        SELECT s.scene_uid,s.chapter_uid,s.order_index,o.branch_uid,
               o.status,o.lifecycle_state,o.updated_at
        FROM writing_scenes s
        JOIN writing_object_state o ON o.object_uid=s.scene_uid
            AND o.object_type='scene'
        JOIN branches b ON b.branch_uid=o.branch_uid
        JOIN writing_chapters c ON c.chapter_uid=s.chapter_uid
        JOIN writing_books bk ON bk.book_uid=c.book_uid
        JOIN writing_projects p ON p.project_uid=bk.project_uid
        WHERE p.story_uid=b.story_uid
        ORDER BY o.branch_uid,s.chapter_uid,s.order_index,s.scene_uid
    """)
    owned = db.query("SELECT COUNT(*) AS n FROM writing_object_state WHERE object_type='scene'")[0]["n"]
    if len(rows) != owned:
        raise ValueError("ambiguous, missing or foreign scene placement owner")
    orphaned = db.query("""
        SELECT COUNT(*) AS n FROM writing_scenes s
        WHERE NOT EXISTS (
            SELECT 1 FROM writing_object_state o
            WHERE o.object_type='scene' AND o.object_uid=s.scene_uid
        )
    """)[0]["n"]
    if orphaned:
        raise ValueError("scene without explicit branch placement owner")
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
    """Verify exact legacy parity before accepting an existing projection."""
    expected = expected_placements(db)
    fields = ("branch_uid", "scene_uid", "chapter_uid", "sort_key",
              "visibility_state", "updated_at")
    actual = db.query("""SELECT branch_uid,scene_uid,chapter_uid,sort_key,
        visibility_state,updated_at FROM writing_scene_placements
        ORDER BY branch_uid,scene_uid""")
    if [tuple(row[k] for k in fields) for row in actual] != expected:
        raise ValueError("placement projection differs from legacy state")
    if db.query("PRAGMA foreign_key_check(writing_scene_placements)"):
        raise ValueError("placement foreign key check failed")
    return len(expected)


def prepare_placement_table(db):
    """Create and populate the 0.2.0 projection inside the caller's write transaction.

    This is intentionally not an automatic schema-version migration yet: legacy
    readers still use writing_scenes for ordering and must switch first.
    """
    existed = bool(db.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='writing_scene_placements'"))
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


def audit_placement_ownership(db):
    """Read-only migration preflight; report blockers without creating DDL."""
    checks = {
        "orphan_scenes": """
            SELECT COUNT(*) AS n FROM writing_scenes s WHERE NOT EXISTS (
                SELECT 1 FROM writing_object_state o
                WHERE o.object_type='scene' AND o.object_uid=s.scene_uid)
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
    """Read staged branch-local placements without legacy fallback.

    Caller owns the read transaction when combining this with other queries.
    Not wired into production before the transactional cutover.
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
    Includes hidden placements to preserve their relative positions explicitly.
    The caller rolls back on any exception; this helper never commits.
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
    temporary = generate_n_keys_between(None, keys[0], len(keys))    for uid, key in zip(desired, temporary):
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
    """Staged cross-chapter move. Caller must hold serialized write transaction.

    Legacy writing_scenes is deliberately untouched; not a production cutover.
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


def rebalance_branch_placements(db, branch_uid, chapter_uid, *, updated_at):
    """Rebalance staged keys only when a key exceeds the soft threshold.

    Caller holds the serialized write transaction. No production cutover implied.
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
