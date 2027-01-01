@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0.." || exit /b 2
set "MODE=%~1"
set "STROOT=%~2"
set "RC=0"
set "INTERACTIVE=0"
if not defined MODE (
  set "INTERACTIVE=1"
  echo 1. Registry tests
  echo 2. KoboldCPP live smoke
  echo 3. Isolated SillyTavern runtime smoke
  echo 4. Registry + KoboldCPP
  choice /c 1234 /n /m "Select: "
  if errorlevel 4 goto choose4
  if errorlevel 3 goto choose3
  if errorlevel 2 goto choose2
  set "MODE=registry"
  goto selected
)
goto selected
:choose4
set "MODE=both"
goto selected
:choose3
set "MODE=st"
goto selected
:choose2
set "MODE=kobold"
:selected
where node >nul 2>&1 || (echo ERROR: Node.js not found.& exit /b 2)
if not defined NF_SMOKE_LOG_DIR set "NF_SMOKE_LOG_DIR=%CD%\logs\local-smoke"
if not defined NF_KOBOLD_URL set "NF_KOBOLD_URL=http://127.0.0.1:5001"
if not exist "%NF_SMOKE_LOG_DIR%" mkdir "%NF_SMOKE_LOG_DIR%"
if not exist "%NF_SMOKE_LOG_DIR%\" (echo ERROR: Cannot create log directory.& exit /b 2)
if /i "%MODE%"=="registry" goto registry
if /i "%MODE%"=="kobold" goto kobold
if /i "%MODE%"=="both" goto both
if /i "%MODE%"=="st" goto st
echo Usage: %~nx0 [registry^|kobold^|both^|st] [disposable-ST-path]
exit /b 2
:both
call :registry
if not "%RC%"=="0" goto finish
call :kobold
goto finish
:registry
echo Running registry tests. Log: %NF_SMOKE_LOG_DIR%\registry-path.log
node --test tests/test_world_info_registry_path.mjs > "%NF_SMOKE_LOG_DIR%\registry-path.log" 2>&1
set "RC=%errorlevel%"
type "%NF_SMOKE_LOG_DIR%\registry-path.log"
goto finish
:kobold
echo Running live KoboldCPP smoke at %NF_KOBOLD_URL%
node tools/test_local_koboldcpp.mjs
set "RC=%errorlevel%"
goto finish
:st
if defined STROOT goto strootready
if not "%INTERACTIVE%"=="1" (echo ERROR: Pass disposable ST path as second argument.& set "RC=2"& goto finish)
set /p "STROOT=Path to DISPOSABLE patched SillyTavern checkout: "
:strootready
if not defined STROOT (set "RC=2"& goto finish)
if not exist "%STROOT%\server.js" (echo ERROR: server.js missing.& set "RC=2"& goto finish)
if not exist "%STROOT%\package.json" (set "RC=2"& goto finish)
for %%I in ("%STROOT%") do set "STROOT=%%~fI"
for %%I in ("%CD%") do set "REPOROOT=%%~fI"
if /i "%STROOT%"=="%REPOROOT%" (echo ERROR: disposable checkout required.& set "RC=2"& goto finish)
echo WARNING: Use a disposable patched ST checkout, never daily-use installation.
if "%INTERACTIVE%"=="1" goto stconfirm
if not "%NF_CONFIRM_DISPOSABLE_ST%"=="YES" (echo ERROR: Set NF_CONFIRM_DISPOSABLE_ST=YES for unattended ST smoke.& set "RC=2"& goto finish)
goto strun
:stconfirm
choice /c YN /n /m "Continue? "
if errorlevel 2 (set "RC=2"& goto finish)
:strun
node tools/test_sillytavern_runtime.mjs "%STROOT%" > "%NF_SMOKE_LOG_DIR%\st-runtime.log" 2>&1
set "RC=%errorlevel%"
type "%NF_SMOKE_LOG_DIR%\st-runtime.log"
:finish
echo Result: %RC%
echo Logs: %NF_SMOKE_LOG_DIR%
if "%INTERACTIVE%"=="1" pause
exit /b %RC%
