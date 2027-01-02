@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0.." || exit /b 2
set "MODE=%~1"
set "STROOT=%~2"
if not defined PYTHON_EXE if exist "runtime_py\python.exe" set "PYTHON_EXE=%CD%\runtime_py\python.exe"
if exist "novelforge.local.bat" call "novelforge.local.bat"
if not defined PYTHON_EXE if exist ".venv\Scripts\python.exe" set "PYTHON_EXE=%CD%\.venv\Scripts\python.exe"
if not defined PYTHON_EXE set "PYTHON_EXE=python"
if not defined MODE set "MODE=full"
for /f %%I in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss-fff"') do set "STAMP=%%I"
if not defined STAMP set "STAMP=run-%RANDOM%-%RANDOM%"
set "RUNLOG=%CD%\logs\local-acceptance\%STAMP%"
if not exist "%RUNLOG%" mkdir "%RUNLOG%"
if not exist "%RUNLOG%\" (echo ERROR: Cannot create log directory.& exit /b 2)
set "NF_SMOKE_LOG_DIR=%RUNLOG%"
echo NarrativeWorkbench Local Acceptance
echo Mode: %MODE%
echo Logs: %RUNLOG%
echo Started: %DATE% %TIME%
echo Source:
git rev-parse HEAD 2>nul
if /i "%MODE%"=="quick" goto offline_quick
if /i "%MODE%"=="full" goto offline_full
if /i "%MODE%"=="live" goto live
if /i "%MODE%"=="st" goto st
echo Usage: %~nx0 [quick^|full^|live^|st] [disposable-ST-path]
exit /b 2

:offline_quick
"%PYTHON_EXE%" tools\local_test_runner.py --suite quick > "%RUNLOG%\console.log" 2>&1
set "RC=%errorlevel%"
goto finish

:offline_full
"%PYTHON_EXE%" tools\local_test_runner.py --suite full > "%RUNLOG%\console.log" 2>&1
set "RC=%errorlevel%"
goto finish

:live
"%PYTHON_EXE%" tools\local_test_runner.py --suite full --live-generation > "%RUNLOG%\console.log" 2>&1
set "RC=%errorlevel%"
goto finish

:st
if not defined STROOT (echo ERROR: Pass path to a disposable patched SillyTavern checkout.& exit /b 2)
call tools\run_local_st_kobold_smoke.bat st "%STROOT%" > "%RUNLOG%\console.log" 2>&1
set "RC=%errorlevel%"
goto finish

:finish
type "%RUNLOG%\console.log"
echo.
echo Exit code: %RC%
echo Console log: %RUNLOG%\console.log
echo Structured reports: %CD%\data\local_test_runs
echo Finished: %DATE% %TIME%
exit /b %RC%
