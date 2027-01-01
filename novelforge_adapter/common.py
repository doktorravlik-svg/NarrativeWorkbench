"""NovelForge Runtime Adapter (modular package: novelforge_adapter/).

Детерминированное ядро целостности: sha256-проверки, триггеры БД, оптимистичная
блокировка (state_version), строгий валидатор вывода. Актуальные версии — в
SCHEMA_VERSION / ADAPTER_RELEASE ниже. Тесты: python -m unittest discover -s tests -p "test_*.py"."""
import re, os, json, hashlib, sqlite3, time, uuid, threading, importlib.util
from novelforge_maintenance import MaintenanceLease

SCHEMA_VERSION = "0.2.11"
ADAPTER_RELEASE = "0.2.3.0-rc1"
CORE_COMPAT = ">=2.2.4,<2.3"
ROLLBACK_MAX_RETRIES = 3

# Load the strict raw-output validator relative to this canonical adapter file.
try:
    from novelforge_output_contract import validate_raw_output as _validate_raw_output
except ImportError:
    _contract_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "novelforge_output_contract.py")
    _contract_spec = importlib.util.spec_from_file_location("_novelforge_output_contract", _contract_path)
    if _contract_spec is None or _contract_spec.loader is None:
        raise ImportError("NovelForge strict output validator is missing: " + _contract_path)
    _contract_module = importlib.util.module_from_spec(_contract_spec)
    _contract_spec.loader.exec_module(_contract_module)
    _validate_raw_output = _contract_module.validate_raw_output

SCOPE = {"immutable", "mutable", "transient"}
CERTAINTY = {"confirmed", "inferred", "rumor", "unknown", "disputed", "disproved"}
ASSERTION = {"active", "superseded", "retracted"}
VISIBILITY = {"character", "author_only"}
EPISTEMIC_ROLES = {"unspecified", "world_fact", "character_belief", "rumor", "author_knowledge"}
RESTRICTED_KNOWLEDGE_TYPES = {"secret", "knowledge", "clue"}
LIFECYCLE = {"active", "inactive", "tombstoned", "invalidated"}
RETRIEVAL = {"loaded", "not_loaded"}
RETRIEVAL_REASON = {"pov_filtered", "budget_dropped", "irrelevant", "branch_excluded", "not_active"}
REC_TYPES = {"character","location","item","relationship","secret","knowledge","clue",
             "quest","faction","wound","resource","promise","thread","seed","timeline","parallel"}
REQUIRED_UPDATE = ("type","id","field","scope","ref","was","now","cause","when","certainty","status")
# NEVER_DROP согласован с REC_TYPES (scene не rec_type и убран из множества).
NEVER_DROP = {"promise","thread","secret"}
PRIORITY_RANK = {"P1": 3, "P2": 2, "P3": 1}
INIT_TYPES = {"character", "location"}
SUMMARY_KINDS = {"chapter", "arc", "global"}

def sha256(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def now_ts():
    return int(time.time())


def sqlite_variable_limit(db):
    """Return SQLite host-parameter limit for one connection (fallback 999)."""
    try:
        value = db.conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER)
    except (AttributeError, TypeError):
        value = 999
    value = int(value or 999)
    return max(1, value)


def chunk_size_for_sqlite(db, reserve=2):
    """Safe IN-list chunk size below SQLite host-parameter limit."""
    limit = sqlite_variable_limit(db)
    reserve = max(0, int(reserve))
    return max(1, min(400, (limit - reserve) // 2))

def parse_known(text):
    """known_by как массив. Поддержка JSON-массива, строки через запятую и готового списка."""
    if not text:
        return []
    if isinstance(text, (list, tuple)):
        return [str(x).strip() for x in text if str(x).strip()]
    # Persisted known_by is text; malformed non-text values must not crash
    # an ACL check or accidentally become a character identifier.
    if not isinstance(text, str):
        return []
    text = text.strip()
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        try:
            val = json.loads(text)
            return [str(x) for x in val if str(x).strip()]
        except (ValueError, TypeError):
            # не-JSON массив вида [chr_a, chr_b]
            return [x.strip().strip("'\"") for x in inner.split(",") if x.strip()]
    return [x.strip() for x in text.split(",") if x.strip()]

def dump_known(items):
    return json.dumps(list(items), ensure_ascii=False)


def parse_ledger_entity_id(idempotency_key):
    """Extract the entity id from a ledger idempotency key.

    Expected shape: "<branch>|<type>:<id>|...".
    Returns the parsed id (possibly "") when the entity segment is present,
    or None when the key is malformed/missing that segment. Callers keep their
    own fallback logic.
    """
    parts = str(idempotency_key or "").split("|")
    if len(parts) >= 2 and ":" in parts[1]:
        return parts[1].split(":", 1)[1]
    return None

class ParseError(Exception): pass
class ValidationError(Exception): pass
class StorageError(Exception): pass
class NotFoundError(StorageError): pass
class VersionConflict(Exception): pass
class SceneDeleteBlocked(StorageError):
    """Permanent scene delete refused by protected or shared dependencies."""
    def __init__(self, blockers):
        self.blockers = list(blockers)
        super().__init__("scene permanent delete is blocked: " + ", ".join(self.blockers))
class LedgerPurgeBlocked(StorageError):
    """Author-only Ledger purge refused by dependency history (structured blockers)."""
    def __init__(self, blockers):
        self.blockers = [dict(item) for item in blockers]
        codes = [str(item.get("code", "blocked")) for item in self.blockers]
        super().__init__("author-only Ledger purge is blocked: " + ", ".join(codes))

# ---------- строгий разделитель полей ----------
def split_pipe(s):
    out, buf, i = [], "", 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            if i + 1 >= len(s):
                return None, "trailing backslash"
            nxt = s[i+1]
            if nxt == "|":
                buf += "|"; i += 2
            elif nxt == "\\":
                buf += "\\"; i += 2
            else:
                return None, "invalid escape at %d" % i
        elif c == "|":
            out.append(buf.strip()); buf = ""; i += 1
        elif c == "\n":
            return None, "newline inside field"
        else:
            buf += c; i += 1
    out.append(buf.strip())
    return out, None

# ---------- строгий парсер ----------
class ParseResult:
    def __init__(self):
        self.events = []
        self.updates = []
        self.inits = []       # {card_type, entity_id, fields}
        self.summaries = []   # {kind, span_start, span_end, last_event_id, ...}
        self.scenes = []      # {region, location, when, weather, present, goal, unfinished, intents, hooks}
        self.errors = []
    def add_error(self, block, reason, raw):
        self.errors.append((block, reason, raw))

def parse_event_body(body):
    parts, err = split_pipe(body)
    if err:
        raise ParseError("event split: " + err)
    if len(parts) not in (7, 9):
        raise ParseError("event arity %d" % len(parts))
    if not parts[0].startswith("E") or not parts[0][1:].isdigit():
        raise ParseError("bad seq " + parts[0])
    ev = {"seq": int(parts[0][1:]), "when": parts[1],
          "actors": [a.strip() for a in parts[2].split(",") if a.strip()],
          "action": parts[3], "outcome": parts[4],
          "consequence": parts[5], "priority": parts[6]}
    if ev["priority"] not in ("P1","P2","P3"):
        raise ParseError("priority")
    if len(parts) == 9:
        if parts[7] != "offscreen":
            raise ParseError("offscreen grammar")
        if not parts[8].startswith("channel:"):
            raise ParseError("channel grammar")
        ev["offscreen"] = True
        ev["channel"] = parts[8][len("channel:"):].strip()
    return ev

def parse_update_block(inner):
    if re.search(r"\[(EVENT|TRACKER_UPDATE|INIT:|SUMMARY:|SCENE|CONFLICT)", inner):
        raise ParseError("nested control block")
    records, cur = [], {}
    for raw in inner.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line == "---":
            if cur: records.append(cur); cur = {}
            continue
        if ":" not in line:
            raise ParseError("malformed line: " + line[:40])
        k, v = line.split(":", 1)
        k, v = k.strip(), v.strip()
        if k == "type" and cur:
            raise ParseError("repeated type: without --- separator")
        if k in cur:
            raise ParseError("duplicate field " + k)
        cur[k] = v
    if cur: records.append(cur)
    if not records:
        raise ParseError("empty TRACKER_UPDATE block")
    return records

def parse_scene_block(inner):
    lines = [l for l in inner.splitlines() if l.strip()]
    if not lines:
        raise ParseError("empty SCENE block")
    header = lines[0]
    parts = [p.strip() for p in header.split(" / ")]
    if len(parts) != 4:
        raise ParseError("scene header arity %d" % len(parts))
    scene = {"region": parts[0].strip(), "location": parts[1].strip(),
             "when": parts[2].strip(), "weather": parts[3].strip()}
    for raw in lines[1:]:
        line = raw.strip()
        if ":" not in line:
            raise ParseError("malformed scene line: " + line[:40])
        k, v = line.split(":", 1)
        k, v = k.strip(), v.strip()
        if k in scene:
            raise ParseError("duplicate scene field " + k)
        scene[k] = v
    for req in ("region", "location", "when", "present", "goal"):
        if not scene.get(req):
            raise ParseError("scene missing required field: " + req)
    return scene

def _parse_kv_block(inner):
    fields = {}
    for raw in inner.splitlines():
        line = raw.strip()
        if not line:
            continue
        if ":" not in line:
            raise ParseError("malformed line: " + line[:40])
        k, v = line.split(":", 1)
        k, v = k.strip(), v.strip()
        if k in fields:
            raise ParseError("duplicate field " + k)
        fields[k] = v
    return fields

def parse_message(text, max_size=200000):
    res = ParseResult()
    if len(text) > max_size:
        res.add_error("message", "size limit exceeded", "")
        return res

    for m in re.finditer(r"\[EVENT\|", text):
        start = m.start()
        end = text.find("]", start)
        if end == -1:
            res.add_error("EVENT", "unclosed block", text[start:start+60]); continue
        try:
            res.events.append(parse_event_body(text[m.end():end]))
        except ParseError as e:
            res.add_error("EVENT", str(e), text[m.end():end][:80])

    opens = [m.start() for m in re.finditer(r"\[TRACKER_UPDATE\]", text)]
    closes = [m.start() for m in re.finditer(r"\[/TRACKER_UPDATE\]", text)]
    if len(opens) != len(closes):
        res.add_error("TRACKER_UPDATE", "unbalanced tags: %d open / %d close" % (len(opens), len(closes)), "")
    for o, c in zip(opens, closes):
        if c < o:
            res.add_error("TRACKER_UPDATE", "close before open", ""); continue
        try:
            res.updates.extend(parse_update_block(text[o + len("[TRACKER_UPDATE]"):c]))
        except ParseError as e:
            res.add_error("TRACKER_UPDATE", str(e), text[o + len("[TRACKER_UPDATE]"):c][:80])
    if len(opens) > len(closes):
        res.add_error("TRACKER_UPDATE", "unclosed block", "")

    # INIT:CHARACTER / INIT:LOCATION
    for kind in ("CHARACTER", "LOCATION"):
        tag = "[INIT:%s]" % kind
        for o in [m.start() for m in re.finditer(re.escape(tag), text)]:
            c = text.find("[/INIT:%s]" % kind, o)
            if c == -1:
                res.add_error("INIT:" + kind, "unclosed block", ""); continue
            inner = text[o + len(tag):c]
            try:
                fields = _parse_kv_block(inner)
            except ParseError as e:
                res.add_error("INIT:" + kind, str(e), inner[:80]); continue
            res.inits.append({"card_type": kind.lower(), "fields": fields})

    # SUMMARY:CHAPTER / ARC / GLOBAL
    for kind in ("CHAPTER", "ARC", "GLOBAL"):
        tag = "[SUMMARY:%s" % kind
        for m in re.finditer(re.escape(tag), text):
            start = m.start()
            end = text.find("]", start)
            if end == -1:
                res.add_error("SUMMARY:" + kind, "unclosed block", ""); continue
            body = text[m.end():end]
            if body.startswith("|"):
                body = body[1:]
            parts, err = split_pipe(body)
            if err:
                res.add_error("SUMMARY:" + kind, "split: " + err, body[:80]); continue
            try:
                res.summaries.append(_build_summary(kind.lower(), parts))
            except ParseError as e:
                res.add_error("SUMMARY:" + kind, str(e), body[:80])

    # SCENE (L1 working state)
    for o in [m.start() for m in re.finditer(re.escape("[SCENE]"), text)]:
        c = text.find("[/SCENE]", o)
        if c == -1:
            res.add_error("SCENE", "unclosed block", ""); continue
        inner = text[o + len("[SCENE]"):c]
        try:
            res.scenes.append(parse_scene_block(inner))
        except ParseError as e:
            res.add_error("SCENE", str(e), inner[:80])
    return res

def _build_summary(kind, parts):
    if kind == "chapter":
        if len(parts) != 7:
            raise ParseError("chapter arity %d" % len(parts))
        n, span, last_event_id = parts[0], parts[1], parts[2]
        if not re.match(r"^E\d+-E\d+$", span):
            raise ParseError("chapter span")
        if not last_event_id.isdigit():
            raise ParseError("chapter last_event_id must be numeric")
        s, e = span[1:].split("-")
        return {"kind": "chapter", "n": int(n), "span_start": int(s),
                "span_end": int(e[1:]), "last_event_id": int(last_event_id),
                "key_events": parts[3], "state_delta": parts[4],
                "open_threads": parts[5], "unpaid_seeds": parts[6]}
    if kind == "arc":
        if len(parts) != 5:
            raise ParseError("arc arity %d" % len(parts))
        if not parts[2].isdigit():
            raise ParseError("arc last_event_id must be numeric")
        return {"kind": "arc", "name": parts[0], "chapters": parts[1],
                "last_event_id": int(parts[2]), "resolved": parts[3], "unresolved": parts[4]}
    if kind == "global":
        if len(parts) != 4:
            raise ParseError("global arity %d" % len(parts))
        if not parts[3].isdigit():
            raise ParseError("global last_event_id must be numeric")
        return {"kind": "global", "synopsis": parts[0], "current_stakes": parts[1],
                "active_threads": parts[2], "last_event_id": int(parts[3])}
    raise ParseError("bad summary kind")

# ---------- реестр полей ----------
class FieldRegistry:
    def __init__(self, registry_dict):
        self.fields = registry_dict.get("fields", {})
        self.dynamic = registry_dict.get("dynamic_path_rules", [])
        self.default_policy = registry_dict.get("default_scope_policy", "quarantine")

    def resolve(self, rec_type, field_path):
        full = rec_type + "." + field_path
        if full in self.fields:
            return self.fields[full], full
        actual_parts = full.split(".")
        for rule in self.dynamic:
            pattern_parts = str(rule.get("pattern", "")).split(".")
            if len(pattern_parts) != len(actual_parts):
                continue
            matches = all(
                part == actual or
                (part.startswith("<") and part.endswith(">") and bool(actual))
                for part, actual in zip(pattern_parts, actual_parts)
            )
            if matches:
                return rule["scope"], rule["pattern"]
        return None, None

class Validator:
    def __init__(self, registry):
        self.registry = registry

    def validate_update(self, rec, user_correction=False):
        missing = [f for f in REQUIRED_UPDATE if f not in rec or not rec[f]]
        if missing:
            return "reject", "missing fields: " + ",".join(missing)
        known = set(REQUIRED_UPDATE) | {"entity","links","source","reveal_condition","known_by",
                                        "visibility","epistemic_role"}
        unknown = set(rec.keys()) - known
        if unknown:
            return "quarantine", "unknown fields: " + ",".join(sorted(unknown))
        if rec["certainty"] not in CERTAINTY:
            return "reject", "bad certainty"
        if rec["status"] not in ASSERTION:
            return "reject", "bad assertion status"
        if rec["scope"] not in SCOPE:
            return "reject", "bad scope"
        if rec["type"] not in REC_TYPES:
            return "reject", "bad type"
        if not re.match(r"^E\d+$", rec["ref"]):
            return "reject", "bad ref"
        for f in ("cause","was","now"):
            if len(rec[f]) > 2000:
                return "reject", "field too long: " + f
        scope, norm = self.registry.resolve(rec["type"], rec["field"])
        if scope is None:
            return "quarantine", "field not in registry: " + rec["field"]
        if scope == "immutable" and not user_correction:
            return "conflict", "immutable field requires user correction: " + norm
        if rec["scope"] != scope:
            return "quarantine", "scope mismatch for " + norm
        if rec["type"] in ("secret","knowledge","clue") and not rec.get("source"):
            return "reject", "secret/knowledge/clue requires source"
        if rec["type"] == "secret":
            if not rec.get("reveal_condition"):
                return "reject", "secret requires reveal_condition"
            if not parse_known(rec.get("known_by")):
                return "reject", "secret requires non-empty known_by"
        visibility = rec.get("visibility", "character")
        epistemic_role = rec.get("epistemic_role", "unspecified")
        if not isinstance(visibility, str) or visibility not in VISIBILITY:
            return "reject", "bad visibility"
        if not isinstance(epistemic_role, str) or epistemic_role not in EPISTEMIC_ROLES:
            return "reject", "bad epistemic_role"
        if (visibility == "author_only") != (epistemic_role == "author_knowledge"):
            return "reject", "author_only visibility and author_knowledge role must be paired"
        if epistemic_role == "author_knowledge" and not user_correction:
            return "reject", "author_knowledge requires explicit author correction"
        if epistemic_role in ("character_belief", "rumor"):
            if rec["type"] not in RESTRICTED_KNOWLEDGE_TYPES:
                return "reject", "character_belief/rumor requires secret, knowledge or clue type"
            if not parse_known(rec.get("known_by")):
                return "reject", "character_belief/rumor requires non-empty known_by"
        return "accept", norm

# ---------- трёхосевой ACL ----------
class KnowledgeAccessController:
    def __init__(self, pov_mode="limited"):
        self.pov_mode = pov_mode

    @staticmethod
    def _policy_valid(rec):
        visibility = rec.get("visibility", "character")
        role = rec.get("epistemic_role", "unspecified")
        if (not isinstance(visibility, str) or visibility not in VISIBILITY or
                not isinstance(role, str) or role not in EPISTEMIC_ROLES):
            return False
        return (visibility == "author_only") == (role == "author_knowledge")

    @staticmethod
    def _author_only(rec):
        return rec.get("visibility", "character") == "author_only"

    @staticmethod
    def _restricted_knowledge(rec):
        return (rec.get("rec_type") in RESTRICTED_KNOWLEDGE_TYPES or
                rec.get("epistemic_role") in ("character_belief", "rumor"))

    def can_inject(self, rec, pov_char, participants):
        if not isinstance(rec, dict) or not isinstance(rec.get("rec_type"), str):
            return False, "invalid_record"
        if not self._policy_valid(rec):
            return False, "invalid_visibility_or_epistemic_role"
        if self._author_only(rec):
            return False, "author_only"
        if not self._restricted_knowledge(rec):
            return True, ""
        known = parse_known(rec.get("known_by"))
        if isinstance(pov_char, str) and pov_char in known:
            return True, ""
        if self.pov_mode == "omniscient":
            return True, "omniscient pov"
        return False, "pov_filtered"

    def can_act_on(self, rec, character_uid):
        if not isinstance(rec, dict) or not isinstance(rec.get("rec_type"), str):
            return False
        if not self._policy_valid(rec) or self._author_only(rec):
            return False
        if not self._restricted_knowledge(rec):
            return True
        return isinstance(character_uid, str) and character_uid in parse_known(rec.get("known_by"))

    def can_narrate(self, rec, pov_char):
        if not isinstance(rec, dict) or not isinstance(rec.get("rec_type"), str):
            return False
        if not self._policy_valid(rec) or self._author_only(rec):
            return False
        if not self._restricted_knowledge(rec):
            return True
        if self.pov_mode == "omniscient":
            return True
        return isinstance(pov_char, str) and pov_char in parse_known(rec.get("known_by"))

# ---------- хранилище ----------
class SQLiteStore:
    def __init__(self, path):
        # isolation_level=None -> manual BEGIN IMMEDIATE transaction ownership.
        # Python 3.12 added Connection.autocommit; pin legacy transaction control
        # explicitly so a future default change cannot silently disable this mode.
        # On Python 3.11 the parameter/constant do not exist, so isolation_level=None
        # retains the same explicit-transaction behavior.
        connect_options = {"check_same_thread": False, "isolation_level": None}
        legacy_control = getattr(sqlite3, "LEGACY_TRANSACTION_CONTROL", None)
        if legacy_control is not None:
            connect_options["autocommit"] = legacy_control
        self._maintenance_lease = MaintenanceLease(path)
        try:
            self.conn = sqlite3.connect(path, **connect_options)
        except BaseException:
            self._maintenance_lease.close()
            raise
        try:
            self._configure_connection()
        except BaseException:
            try:
                self.conn.close()
            finally:
                self._maintenance_lease.close()
            raise
        self.lock = threading.RLock()
        self._transaction_state = threading.local()
        self._broken_reason = None
        self._closed = False

    def _configure_connection(self):
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        # SQLite docs recommend synchronous=NORMAL with WAL: durable across
        # application crashes, and across power loss the database stays
        # consistent (only the most recent transaction may be lost), while
        # avoiding an fsync on every commit.
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        # A silently ignored pragma must not leave relational writes unprotected.
        fk = self.conn.execute("PRAGMA foreign_keys").fetchone()
        if fk is None or fk[0] != 1:
            raise StorageError("SQLite foreign key enforcement is unavailable")
        self.conn.execute("PRAGMA busy_timeout=5000")

    def _ensure_usable(self):
        if self._closed:
            raise StorageError("SQLiteStore is closed")
        if self._broken_reason:
            raise StorageError("SQLiteStore is quarantined after transaction recovery failure: " + self._broken_reason)

    def exec(self, sql, params=()):
        with self.lock:
            self._ensure_usable()
            return self.conn.execute(sql, params)

    def query(self, sql, params=()):
        with self.lock:
            self._ensure_usable()
            return self.conn.execute(sql, params).fetchall()

    def script(self, sql):
        with self.lock:
            self._ensure_usable()
            self.conn.executescript(sql)

    def begin(self):
        # Hold the re-entrant lock for the full transaction, not only BEGIN.
        self.lock.acquire()
        try:
            self._ensure_usable()
            self.conn.execute("BEGIN IMMEDIATE")
            self._transaction_state.active = True
            self._transaction_state.read_only = False
        except Exception:
            self.lock.release()
            raise

    def read_snapshot(self):
        """Borrow the current transaction or own a stable, read-only snapshot.

        The store lock spans the entire read. Never commit or roll back a
        transaction opened by the caller.
        """
        from contextlib import contextmanager

        @contextmanager
        def scope():
            with self.lock:
                self._ensure_usable()
                if self.conn.in_transaction:
                    yield
                    return
                self.begin_read_only()
                try:
                    yield
                except BaseException:
                    self.rollback()
                    raise
                else:
                    self.rollback()
        return scope()

    def begin_read_only(self):
        """Start a stable SQLite read snapshot and prohibit writes on this connection."""
        self.lock.acquire()
        try:
            self._ensure_usable()
            if getattr(self._transaction_state, "active", False):
                raise StorageError("nested SQLite transactions are not supported")
            self.conn.execute("PRAGMA query_only=ON")
            try:
                self.conn.execute("BEGIN")
            except BaseException:
                try:
                    self.conn.execute("PRAGMA query_only=OFF")
                except BaseException as reset_error:
                    self._broken_reason = "%s: %s" % (type(reset_error).__name__, reset_error)
                    raise StorageError(
                        "SQLiteStore quarantined: failed to reset query_only after BEGIN failure") from reset_error
                raise
            self._transaction_state.active = True
            self._transaction_state.read_only = True
        except BaseException:
            self.lock.release()
            raise

    def commit(self):
        if getattr(self._transaction_state, "active", False):
            try:
                self.conn.commit()
            except BaseException as commit_error:
                try:
                    self.conn.rollback()
                except BaseException as rollback_error:
                    self._broken_reason = (
                        "COMMIT: %s: %s; ROLLBACK: %s: %s" %
                        (type(commit_error).__name__, commit_error,
                         type(rollback_error).__name__, rollback_error))
                    raise StorageError(
                        "SQLiteStore quarantined: COMMIT and ROLLBACK failed") from commit_error
                raise
            finally:
                self._transaction_state.active = False
                read_only = getattr(self._transaction_state, "read_only", False)
                self._transaction_state.read_only = False
                try:
                    if read_only:
                        try:
                            self.conn.execute("PRAGMA query_only=OFF")
                        except BaseException as reset_error:
                            reset_reason = "query_only reset: %s: %s" % (
                                type(reset_error).__name__, reset_error)
                            if self._broken_reason:
                                self._broken_reason += "; " + reset_reason
                            else:
                                self._broken_reason = reset_reason
                                raise StorageError(
                                    "SQLiteStore quarantined: failed to reset query_only after COMMIT") from reset_error
                finally:
                    self.lock.release()
        else:
            with self.lock:
                self._ensure_usable()
                self.conn.commit()

    def rollback(self):
        if getattr(self._transaction_state, "active", False):
            try:
                self.conn.rollback()
            except Exception as rollback_error:
                self._broken_reason = "%s: %s" % (type(rollback_error).__name__, rollback_error)
                raise StorageError(
                    "SQLiteStore quarantined: ROLLBACK failed; connection state is unknown") from rollback_error
            finally:
                self._transaction_state.active = False
                read_only = getattr(self._transaction_state, "read_only", False)
                self._transaction_state.read_only = False
                try:
                    if read_only:
                        try:
                            self.conn.execute("PRAGMA query_only=OFF")
                        except BaseException as reset_error:
                            self._broken_reason = "%s: %s" % (type(reset_error).__name__, reset_error)
                            raise StorageError(
                                "SQLiteStore quarantined: failed to reset query_only after ROLLBACK") from reset_error
                finally:
                    self.lock.release()
        else:
            with self.lock:
                self._ensure_usable()
                self.conn.rollback()

    def close(self):
        with self.lock:
            if self._closed:
                return
            try:
                self.conn.close()
            except sqlite3.Error:
                pass
            finally:
                self._closed = True
                self._maintenance_lease.close()

# ---------- Adapter ----------
def _day(when):
    m = re.match(r"^Day (\d+)", when or "")
    return int(m.group(1)) if m else None

def _clock(when):
    m = re.search(r"(\d{2}:\d{2})", when or "")
    return m.group(1) if m else None

# =================== ИНФРАСТРУКТУРНЫЕ ТЕСТЫ ===================

__all__ = [name for name in globals() if not name.startswith('__')]
