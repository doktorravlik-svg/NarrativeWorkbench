"""Staged 0.2.0 placement backfill primitives; caller owns the transaction."""
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
WIDTH = 10
CAPACITY = len(ALPHABET) ** WIDTH


def evenly_spaced_keys(count):
    if type(count) is not int or count < 0 or count >= CAPACITY - 1:
        raise ValueError("invalid placement count")
    step = (CAPACITY - 1) // (count + 1)
    def encode(value):
        chars = []
        for _ in range(WIDTH):
            value, digit = divmod(value, len(ALPHABET))
            chars.append(ALPHABET[digit])
        return "".join(reversed(chars))
    return [encode(step * i) for i in range(1, count + 1)]


def backfill_placements(db):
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
    for group in groups.values():
        for row,key in zip(group,evenly_spaced_keys(len(group))):
            db.exec("""INSERT INTO writing_scene_placements
                (branch_uid,scene_uid,chapter_uid,sort_key,visibility_state,updated_at)
                VALUES (?,?,?,?,?,?)""",
                (row["branch_uid"],row["scene_uid"],row["chapter_uid"],key,
                 "tombstoned" if row["lifecycle_state"]=="tombstoned" else
                 "archived" if row["status"]=="archived" else
                 "active" if row["lifecycle_state"]=="active" else "inactive",
                 row["updated_at"]))
    return len(rows)


def prepare_placement_table(db):
    """Create and populate the 0.2.0 projection inside the caller's write transaction.

    This is intentionally not an automatic schema-version migration yet: legacy
    readers still use writing_scenes for ordering and must switch first.
    """
    db.exec("""
        CREATE TABLE IF NOT EXISTS writing_scene_placements (
            branch_uid TEXT NOT NULL REFERENCES branches(branch_uid) ON DELETE RESTRICT,
            scene_uid TEXT NOT NULL REFERENCES writing_scenes(scene_uid) ON DELETE RESTRICT,
            chapter_uid TEXT NOT NULL REFERENCES writing_chapters(chapter_uid) ON DELETE RESTRICT,
            sort_key TEXT COLLATE BINARY NOT NULL CHECK (
                length(sort_key) = 10 AND sort_key NOT GLOB '*[^0-9A-Za-z]*'
            ),
            visibility_state TEXT NOT NULL CHECK (
                visibility_state IN ('active','inactive','archived','tombstoned')
            ),
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (branch_uid, scene_uid),
            UNIQUE (branch_uid, chapter_uid, sort_key)
        )
    """)
    existing = db.query("SELECT COUNT(*) AS n FROM writing_scene_placements")[0]["n"]
    if existing:
        raise ValueError("placement projection already populated; explicit verification required")
    count = backfill_placements(db)
    actual = db.query("SELECT COUNT(*) AS n FROM writing_scene_placements")[0]["n"]
    if actual != count:
        raise ValueError("placement backfill cardinality mismatch")
    violations = db.query("PRAGMA foreign_key_check(writing_scene_placements)")
    if violations:
        raise ValueError("placement foreign key check failed")
    return count
