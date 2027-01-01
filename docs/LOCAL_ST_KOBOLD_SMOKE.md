# Local SillyTavern / KoboldCPP smoke (Windows PowerShell)

Run from the NarrativeWorkbench checkout on the working branch. Use Node 22.
Never point the isolated ST runtime harness at your daily-use installation: it writes config.yaml and plugin directories in the supplied checkout. Use a disposable clone of pinned ST 1.20.1, install dependencies and apply the repository patch according to patches/sillytavern-1.20.1/README.md before running:

```powershell
$ErrorActionPreference = 'Stop'
$env:NF_SMOKE_LOG_DIR = Join-Path (Get-Location) 'logs/local-smoke'
New-Item -ItemType Directory -Force $env:NF_SMOKE_LOG_DIR | Out-Null
node --check tools/test_sillytavern_runtime.mjs
node --check tools/test_local_koboldcpp.mjs
node --test tests/test_world_info_registry_path.mjs 2>&1 | Tee-Object -FilePath (Join-Path $env:NF_SMOKE_LOG_DIR 'registry-path.log')
if ($LASTEXITCODE -ne 0) { throw 'Registry tests failed' }
node tools/test_sillytavern_runtime.mjs C:\path\to\disposable\SillyTavern 2>&1 | Tee-Object -FilePath (Join-Path $env:NF_SMOKE_LOG_DIR 'st-runtime.log')
if ($LASTEXITCODE -ne 0) { throw 'ST smoke failed' }
```

The ST harness uses an isolated data root but modifies its supplied checkout. It uses a synthetic authorization fixture and a mock provider; this is not browser or real SQLite ACL acceptance. Its console log may contain operational details; inspect before sharing. It is not wired to NF_SMOKE_LOG_DIR internally; PowerShell captures stdout/stderr.

For an already-running local KoboldCPP with a loaded model, separately run:

```powershell
$env:NF_KOBOLD_URL = 'http://127.0.0.1:5001'
node tools/test_local_koboldcpp.mjs
if ($LASTEXITCODE -ne 0) { throw 'KoboldCPP smoke failed' }
```

This performs a model-presence query and one short non-streaming generation. It writes a timestamped JSON report with statuses and durations, no generated text, credentials or model name. Do not use a public endpoint. A successful Kobold smoke does not prove ST integration, streaming, production ACL, or provider-wire enforcement. Do not run concurrent tests against the same GPU without considering model resource usage.

## Windows batch entry point

Double-click `local_test_runner.bat` and select **7**, then choose registry, KoboldCPP, isolated ST, or registry + KoboldCPP. Direct commands from repository root:

```bat
local_test_runner.bat --st-kobold registry
local_test_runner.bat --st-kobold kobold
local_test_runner.bat --st-kobold both
local_test_runner.bat --st-kobold st "C:\path\to\disposable\SillyTavern"
```

The dedicated launcher is `tools\run_local_st_kobold_smoke.bat`. Direct modes return nonzero on failure. The `both` mode stops if registry fails. Live ST mode always asks for confirmation, including direct invocation. Console logs for registry/ST are overwritten on rerun; Kobold JSON logs are timestamped. No actual Windows execution has been recorded for this launcher.
