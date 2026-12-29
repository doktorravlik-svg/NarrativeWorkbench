# Local Acceptance — Windows / KoboldCPP / SillyTavern

Run from the NarrativeWorkbench repository root. The launcher creates a timestamped console log under logs/local-acceptance/. The existing Python runner creates structured reports, per-step logs, sanitized diagnostics and a ZIP under data/local_test_runs/.

## Offline full regression (default)
Double-click tools\\run_local_acceptance.bat or run:
```bat
tools\\run_local_acceptance.bat
```
No model request is sent and the user's story database is not modified. Review console.log, report.json, individual step logs and the ZIP path printed by the runner.

## Quick offline regression
```bat
tools\\run_local_acceptance.bat quick
```

## Live KoboldCPP (opt-in)
Start KoboldCPP and wait for the intended model to load:
```bat
set NF_KOBOLD_URL=http://127.0.0.1:5001
tools\\run_local_acceptance.bat live
```
This sends a short local loopback generation request and uses a temporary SQLite sandbox. No production story DB is used. Do not configure credentials or public network URLs.

## Isolated SillyTavern runtime (opt-in)
Use a disposable copy of SillyTavern 1.20.1 with the required NovelForge patch. Never use the daily installation.
```bat
tools\\run_local_acceptance.bat st "D:\\Tests\\SillyTavern-disposable"
```
Unattended:
```bat
set NF_CONFIRM_DISPOSABLE_ST=YES
tools\\run_local_acceptance.bat st "D:\\Tests\\SillyTavern-disposable"
```
This may start/stop ST and write test files in that disposable checkout.

## Focused registry/Kobold checks
```bat
tools\\run_local_st_kobold_smoke.bat registry
tools\\run_local_st_kobold_smoke.bat both
tools\\run_local_st_kobold_smoke.bat kobold
```

## Logs
- logs/local-acceptance/<timestamp>/console.log — launcher console output.
- data/local_test_runs/local-test-<timestamp>/report.json — structured result.
- data/local_test_runs/local-test-<timestamp>/logs/ — individual command logs.
- data/local_test_runs/local-test-<timestamp>/diagnostics.sanitized.jsonl — allowlisted diagnostics.
- data/local_test_runs/local-test-<timestamp>/*.zip — sanitized evidence bundle.
- logs/local-smoke/ — focused registry/ST/Kobold logs.

Keep logs private until inspected. Do not upload raw runtime logs, DBs, settings, provider config or story content.

## Interpretation
Offline PASS applies only to named commands and recorded source revision. Loopback fixtures do not prove live model operation. Live KoboldCPP proves endpoint/model response, not narrative quality or ST authorization. ST smoke on disposable checkout does not prove production browser ACL unless that path is explicitly exercised. Browser visual checks require the separate Playwright workflow and screenshots. Record SHA, mode, timestamp, exit code and skipped checks. Skipped/manual is never PASS.
