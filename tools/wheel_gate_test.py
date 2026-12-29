#!/usr/bin/env python
"""Wheel packaging gate test — runs outside checkout after wheel install."""

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.request import Request, urlopen

# Make the repository root importable when run directly from tools/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import novelforge_runtime
from novelforge_adapter import Adapter, SCHEMA_VERSION
from novelforge_runtime.presets import PresetStore
from novelforge_runtime.web import create_server

# ---------------------------------------------------------------------------
# Locate the bundled data files (installed wheel package, or dev checkout)
# ---------------------------------------------------------------------------
pkg_dir = Path(novelforge_runtime.__file__).resolve().parent

registry_path = pkg_dir / "data" / "novelforge_fields.registry.json"
if not registry_path.is_file():
    registry_path = pkg_dir.parent / "novelforge_fields.registry.json"

base_preset_path = pkg_dir / "data" / "NovelForge_v2.2.4.json"
if not base_preset_path.is_file():
    base_preset_path = pkg_dir.parent / "NovelForge_v2.2.4.json"

catalog_path = pkg_dir / "presets_catalog.json"
if not catalog_path.is_file():
    catalog_path = pkg_dir.parent / "novelforge_runtime" / "presets_catalog.json"

errors = []


def ok(msg):
    print(f"OK: {msg}")


def fail(msg):
    errors.append(msg)
    print(f"FAIL: {msg}")


# ---------------------------------------------------------------------------
# Part 1 — fresh Adapter on temp DB, verify schema + tables
# ---------------------------------------------------------------------------
def test_fresh_schema():
    print("\n=== Part 1: Fresh Adapter schema verification ===")
    tmpdir = tempfile.mkdtemp()
    db_path = os.path.join(tmpdir, "test.db")

    with open(registry_path, encoding="utf-8") as fh:
        registry_dict = json.load(fh)

    try:
        adapter = Adapter(db_path, registry_dict)
    except Exception as exc:
        fail(f"Adapter creation raised {exc}")
        return

    # schema version
    rows = adapter.db.query("SELECT value FROM meta WHERE key='schema_version'")
    if not rows:
        fail("schema_version meta row not found in fresh DB")
    else:
        sv = rows[0]["value"]
        if sv != SCHEMA_VERSION:
            fail(f"schema_version={sv} != expected {SCHEMA_VERSION}")
        else:
            ok(f"schema_version = {sv}")

    # representative expected tables in a fresh install
    expected_tables = {
        "branches",
        "meta",
        "wal",
        "ledger",
        "messages",
        "summaries",
        "writing_scene_drafts",
        "writing_audit",
        "writing_source_policies",
        "writing_source_policy_audit",
        "branch_summary_taint",
        "branch_summary_taint_audit",
        "writing_canon_proposals",
        "writing_freeform_drafts",
    }
    actual_tables = {
        r["name"]
        for r in adapter.db.query(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'"
        )
    }
    missing = expected_tables - actual_tables
    if missing:
        fail(f"missing tables in fresh DB: {sorted(missing)}")
    else:
        ok(f"expected tables present: {len(expected_tables - missing)}")

    # triggers
    triggers = adapter.db.query("SELECT name FROM sqlite_master WHERE type='trigger'")
    if not triggers:
        fail("no triggers found in fresh DB (may indicate incomplete schema)")
    else:
        ok(f"{len(triggers)} triggers found")

    adapter.close()


# ---------------------------------------------------------------------------
# Part 2 — PresetStore bundled baseline + catalog
# ---------------------------------------------------------------------------
def test_preset_store():
    print("\n=== Part 2: PresetStore bundled baseline + catalog ===")
    tmpdir = tempfile.mkdtemp()
    user_data_dir = os.path.join(tmpdir, "user_presets")
    os.makedirs(user_data_dir, exist_ok=True)

    try:
        store = PresetStore(str(base_preset_path), str(catalog_path), user_data_dir)

        # load base
        base = store.load_base()
        if not base:
            fail("load_base returned empty/None")
        else:
            ok(f"load_base: {len(list(base.keys()))} base presets")

        # load catalog (must contain genre_mixer)
        catalog = store.load_catalog()
        if not catalog:
            fail("load_catalog returned empty/None")
        else:
            gm = catalog.get("genre_mixer")
            if not gm:
                fail("genre_mixer not in loaded catalog")
            else:
                ok(f"catalog genre_mixer keys: {list(gm.keys())}")

        # list presets (baseline + catalog)
        presets = store.list_presets()
        if not presets:
            fail("list_presets returned empty")
        else:
            ok(f"list_presets: {len(presets)} presets available")
    except Exception as exc:
        import traceback
        traceback.print_exc()
        fail(f"PresetStore error: {exc}")


# ---------------------------------------------------------------------------
# Mock adapter/runtime for the HTTP smoke test
# ---------------------------------------------------------------------------
class _FakeClient:
    provider_name = "mock-provider"

    def health(self):
        return {"model": "mock"}


class _FakeRuntime:
    def __init__(self, adapter):
        self.adapter = adapter
        self.client = _FakeClient()
        self.model = "mock-model"
        self.profile = {"temperature": 0.7}
        self.context_budget = 6000

    def _context_text(self, ctx):
        return ""


class _FakeAdapter:
    def get_writing_hierarchy(self, branch_uid):
        return {}

    def list_branches(self):
        return []


def test_http_smoke():
    print("\n=== Part 3: HTTP smoke test ===")
    tmpdir = tempfile.mkdtemp()

    fake_adapter = _FakeAdapter()
    fake_runtime = _FakeRuntime(fake_adapter)

    # Create server and set preset store on server
    server = create_server(fake_adapter, fake_runtime, host="127.0.0.1", port=0)
    store = PresetStore(str(base_preset_path), str(catalog_path),
                        os.path.join(tmpdir, "user_presets_http"))
    server._preset_store = store

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.5)

    base_url = f"http://127.0.0.1:{server.server_address[1]}"

    # GET /
    try:
        resp = urlopen(Request(base_url + "/"), timeout=5)
        if resp.status != 200:
            fail(f"GET / returned {resp.status}")
        else:
            body = resp.read()
            ok(f"GET / returned 200, body length {len(body)}")
    except Exception as exc:
        fail(f"GET / error: {exc}")

    # GET /api/presets?branch_uid=s1
    try:
        resp = urlopen(Request(base_url + "/api/presets?branch_uid=s1"), timeout=5)
        data = json.loads(resp.read())
        if data.get("ok") is not True:
            fail(f"/api/presets ok={data.get('ok')}")
        else:
            n_presets = len(data.get("presets", []))
            has_gm = bool(data.get("genre_mixer"))
            if n_presets == 0:
                fail("/api/presets returned 0 presets")
            else:
                ok(f"/api/presets returned ok=True, presets={n_presets}, genre_mixer={has_gm}")
    except Exception as exc:
        fail(f"/api/presets error: {exc}")

    # GET /api/health
    try:
        resp = urlopen(Request(base_url + "/api/health"), timeout=5)
        data = json.loads(resp.read())
        if not data.get("ok"):
            fail(f"/api/health ok={data.get('ok')}")
        else:
            ok("/api/health returned ok=True")
    except Exception as exc:
        fail(f"/api/health error: {exc}")

    server.shutdown()
    server.server_close()


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------
def main():
    test_fresh_schema()
    test_preset_store()
    test_http_smoke()

    print()
    if errors:
        print(f"=== WHEEL GATE FAILED ({len(errors)} error(s)) ===")
        for e in errors:
            print(f"  {e}")
        sys.exit(1)
    print("=== WHEEL GATE PASSED ===")
    sys.exit(0)


if __name__ == "__main__":
    main()