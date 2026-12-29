@echo off
setlocal
cd /d "%~dp0"
title NovelForge Local Test Runner

rem Interpreter selection follows the main launcher.
if not defined PYTHON_EXE if exist "runtime_py\python.exe" set "PYTHON_EXE=%CD%\runtime_py\python.exe"
if exist "novelforge.local.bat" call "novelforge.local.bat"
if not defined PYTHON_EXE if exist ".venv\Scripts\python.exe" set "PYTHON_EXE=%CD%\.venv\Scripts\python.exe"
if not defined PYTHON_EXE set "PYTHON_EXE=python"
"%PYTHON_EXE%" --version
if errorlevel 1 (
  echo Python not found. Configure PYTHON_EXE or create .venv.
  if "%~1"=="" pause
  exit /b 1
)
if not "%~1"=="" goto direct


:menu
cls
echo ==============================================
echo       NOVELFORGE LOCAL TEST RUNNER
echo ==============================================
echo.
echo 1. Quick automated checks (no model generation)
echo 2. Full automated regression + diagnostics
echo 3. Full checks + LIVE streaming generation in temporary DB
echo 4. Full checks + guided manual checklist
echo 5. Full + LIVE generation + guided manual checklist
echo 6. Discovery audit and loader regressions
echo 7. SillyTavern / KoboldCPP local smoke
echo 0. Exit
echo.
choice /c 12345670 /n /m "Select test mode: "
if errorlevel 8 goto end
if errorlevel 7 goto stsmoke
if errorlevel 6 goto audit
if errorlevel 5 goto liveguided
if errorlevel 4 goto guided
if errorlevel 3 goto live
if errorlevel 2 goto full
if errorlevel 1 goto quick

:stsmoke
call "%CD%\tools\run_local_st_kobold_smoke.bat"
goto menu

:quick
"%PYTHON_EXE%" tools\local_test_runner.py --suite quick
goto result

:full
"%PYTHON_EXE%" tools\local_test_runner.py --suite full
goto result

:live
echo.
echo WARNING: This sends one short streaming prompt to the configured model.
echo The test uses a temporary SQLite database and does not touch your story database.
echo Generated text is not included in the diagnostic report.
choice /c YN /n /m "Continue with live provider test? "
if errorlevel 2 goto menu
"%PYTHON_EXE%" tools\local_test_runner.py --suite full --live-generation
goto result

:guided
"%PYTHON_EXE%" tools\local_test_runner.py --suite full --interactive-manual
goto result

:liveguided
echo.
echo WARNING: This sends one short streaming prompt to the configured model.
echo The test uses a temporary SQLite database and does not touch your story database.
echo Generated text is not included in the diagnostic report.
choice /c YN /n /m "Continue with live provider test and guided checks? "
if errorlevel 2 goto menu
"%PYTHON_EXE%" tools\local_test_runner.py --suite full --live-generation --interactive-manual
goto result

:audit
if not exist "data\local_test_runs" mkdir "data\local_test_runs"
"%PYTHON_EXE%" tests\discovery_audit.py > "data\local_test_runs\test-discovery-report.json"
if errorlevel 1 goto result
"%PYTHON_EXE%" -m unittest discover -s tests -p "test_discovery_audit.py"
if errorlevel 1 goto result
"%PYTHON_EXE%" -m unittest discover -s tests -p "test_adapter_version_hygiene.py"
goto result

:direct
if /i "%~1"=="--st-kobold" goto directst
if /i "%~1"=="--discovery" goto directaudit
"%PYTHON_EXE%" tools\local_test_runner.py %*
exit /b %errorlevel%

:directst
call "%CD%\tools\run_local_st_kobold_smoke.bat" %2 %3
exit /b %errorlevel%

:directaudit
if not exist "data\local_test_runs" mkdir "data\local_test_runs"
"%PYTHON_EXE%" tests\discovery_audit.py > "data\local_test_runs\test-discovery-report.json"
exit /b %errorlevel%

:result
echo.
set "TEST_EXIT=%errorlevel%"
echo Test runner exit code: %TEST_EXIT%
echo Review report.json and the ZIP bundle path printed above.
pause
goto menu

:end
endlocal
