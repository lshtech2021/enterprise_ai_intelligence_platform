@echo off
rem ============================================================================
rem  EAIP tests - run the Python test suite and optional quality gates.
rem
rem  Usage: test.bat [--lint] [--web] [--all]
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "DO_LINT=0"
set "DO_WEB=0"
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--lint" set "DO_LINT=1"
  if /i "%%~A"=="--web" set "DO_WEB=1"
  if /i "%%~A"=="--all" (
    set "DO_LINT=1"
    set "DO_WEB=1"
  )
)

call "%EAIP_LIB%" title "EAIP tests"
call "%EAIP_LIB%" find_venv_python
if errorlevel 1 exit /b 1

set "FAILED="
pushd "%EAIP_ROOT%"
if "%DO_LINT%"=="1" (
  echo [INFO] Running ruff ...
  "%PYTHON_EXE%" -m ruff check .
  if errorlevel 1 set "FAILED=1"
)
echo [INFO] Running pytest tests\unit tests\eval ...
"%PYTHON_EXE%" -m pytest tests/unit tests/eval -q
if errorlevel 1 set "FAILED=1"
popd

if "%DO_WEB%"=="1" (
  where node >nul 2>nul
  if errorlevel 1 (
    echo [ERROR] Node.js not found; cannot build apps\web.
    set "FAILED=1"
  ) else (
    if not exist "%WEB_DIR%\node_modules" (
      echo [ERROR] apps\web\node_modules is missing. Run setup.bat first.
      set "FAILED=1"
    ) else (
      echo [INFO] Building apps\web ...
      pushd "%WEB_DIR%"
      call npm run build
      if errorlevel 1 set "FAILED=1"
      popd
    )
  )
)

echo.
if defined FAILED (
  echo [FAILED] One or more checks failed.
  exit /b 1
)
echo [OK] All requested checks passed.
exit /b 0


:usage
echo.
echo Usage: test.bat [options]
echo.
echo   (no option)   Run pytest tests\unit tests\eval.
echo   --lint        Also run ruff check . from the repository root.
echo   --web         Also run the Next.js production build.
echo   --all         Run lint, pytest and the web build.
echo.
echo Requires scripts\windows\setup.bat.
exit /b 0
