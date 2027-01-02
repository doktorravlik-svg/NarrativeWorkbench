"""Regression checks for the SQLite-only workspace footer indicator."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUSBOARD = (ROOT / "novelforge_runtime/web/modules/statusboard.js").read_text(encoding="utf-8")
WEB_READS = (ROOT / "novelforge_runtime/web_reads.py").read_text(encoding="utf-8")


def test_footer_uses_explicit_storage_probe_not_provider_state():
    assert 'storage.kind === "sqlite" && storage.ok === true' in STATUSBOARD
    assert 'storage.kind === "sqlite" && storage.ok === false' in STATUSBOARD
    assert 'h?.adapter === "ready"' in STATUSBOARD  # backwards-compatible payload
    assert "renderWorkspaceStatus(h)" in STATUSBOARD
    assert "provider.ok" not in STATUSBOARD[STATUSBOARD.index("function renderWorkspaceStatus"):STATUSBOARD.index("function renderWorkspaceChecking")]


def test_footer_distinguishes_unknown_from_database_failure():
    assert 't("app.databaseUnknown"' in STATUSBOARD
    assert 't("app.databaseUnavailable"' in STATUSBOARD
    assert "databaseRuntimeUnavailable" in STATUSBOARD
    assert "workspaceStatusSeq" in STATUSBOARD
    assert "renderWorkspaceChecking()" in STATUSBOARD


def test_health_endpoint_probes_adapter_sqlite_with_a_read():
    assert 'branch_count = len(adapter.list_branches())' in WEB_READS
    assert '"storage": storage_status' in WEB_READS
    assert 'storage_status["error_type"] = type(exc).__name__' in WEB_READS
    assert '"adapter": adapter_status' in WEB_READS
