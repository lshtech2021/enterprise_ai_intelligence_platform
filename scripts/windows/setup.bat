@echo off
rem ============================================================================
rem  EAIP Windows setup - one-time local toolchain and dependency bootstrap.
rem
rem  Usage:
rem      setup.bat [--skip-python] [--skip-web] [--skip-env]
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "SKIP_PYTHON=0"
set "SKIP_WEB=0"
set "SKIP_ENV=0"
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--skip-python" set "SKIP_PYTHON=1"
  if /i "%%~A"=="--skip-web" set "SKIP_WEB=1"
  if /i "%%~A"=="--skip-env" set "SKIP_ENV=1"
)

call "%EAIP_LIB%" title "EAIP setup - Windows"
echo Repository: %EAIP_ROOT%
echo.

rem --- Docker (optional but recommended) --------------------------------------
where docker >nul 2>nul
if errorlevel 1 (
  echo [INFO] Docker CLI not found. Container deployment will be unavailable.
) else (
  docker compose version >nul 2>nul
  if errorlevel 1 (
    echo [INFO] Docker found, but Docker Compose v2 is unavailable.
  ) else (
    docker info --format "{{.ServerVersion}}" >nul 2>nul
    if errorlevel 1 (
      echo [INFO] Docker is installed but the daemon is not running.
    ) else (
      echo [OK] Docker and Docker Compose are available.
    )
  )
)

rem --- Environment files ------------------------------------------------------
if "%SKIP_ENV%"=="1" (
  echo [SKIP] Environment files
) else (
  call :setup_env_files
)

rem --- Python -----------------------------------------------------------------
if "%SKIP_PYTHON%"=="1" (
  echo [SKIP] Python virtualenv and packages
) else (
  call :setup_python
  if errorlevel 1 set "SETUP_FAILED=1"
)

rem --- Web --------------------------------------------------------------------
if "%SKIP_WEB%"=="1" (
  echo [SKIP] Web dependencies
) else (
  call :setup_web
  if errorlevel 1 set "SETUP_FAILED=1"
)

echo.
if defined SETUP_FAILED (
  echo [FAILED] Setup completed with errors. Review the messages above.
  exit /b 1
)
echo [DONE] Setup complete.
echo.
echo Next steps:
echo   scripts\windows\deploy.bat      Deploy the full stack with Docker
echo   scripts\windows\dev-infra.bat   Start local-dev infrastructure on localhost
echo   scripts\windows\dev-all.bat     Start API and Web locally in new windows
echo   scripts\windows\README.md       Full command reference
exit /b 0


rem ============================================================================
rem  Subroutines
rem ============================================================================

:setup_env_files
call "%EAIP_LIB%" ensure_env_file
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" ensure_root_env_file
if not exist "%WEB_DIR%\.env.local" (
  if exist "%WEB_DIR%\.env.example" (
    copy /y "%WEB_DIR%\.env.example" "%WEB_DIR%\.env.local" >nul
    echo [INFO] Created apps\web\.env.local from .env.example.
  )
)
echo [OK] Environment files are ready.
exit /b 0

:setup_python
call "%EAIP_LIB%" locate_venv
if not errorlevel 1 (
  echo [OK] Using existing virtualenv: %PYTHON_EXE%
  "%PYTHON_EXE%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>nul
  if errorlevel 1 (
    echo [ERROR] The existing virtualenv uses an unsupported Python version:
    "%PYTHON_EXE%" --version
    echo         Python 3.12 or newer is required. Remove the virtualenv and rerun setup.bat.
    exit /b 1
  )
  goto :setup_python_install
)

"%EAIP_PYTHON%" --version >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python was not found. Install Python 3.12+ and reopen this terminal.
  echo         Set EAIP_PYTHON to an interpreter path if it is not on PATH.
  exit /b 1
)
"%EAIP_PYTHON%" -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python 3.12 or newer is required. Found:
  "%EAIP_PYTHON%" --version
  exit /b 1
)

echo [INFO] Creating virtualenv at %VENV_DIR% ...
"%EAIP_PYTHON%" -m venv "%VENV_DIR%"
if errorlevel 1 (
  echo [ERROR] Could not create the virtualenv.
  exit /b 1
)
set "PYTHON_EXE=%VENV_DIR%\Scripts\python.exe"
set "VENV_ACTIVATE=%VENV_DIR%\Scripts\activate.bat"
if not exist "%PYTHON_EXE%" (
  echo [ERROR] Virtualenv creation did not produce %PYTHON_EXE%.
  exit /b 1
)

:setup_python_install
pushd "%EAIP_ROOT%"
echo [INFO] Upgrading pip ...
"%PYTHON_EXE%" -m pip install --upgrade pip
if errorlevel 1 (
  echo [ERROR] pip upgrade failed.
  popd
  exit /b 1
)
echo [INFO] Installing EAIP and dev dependencies (pip install -e ".[dev]") ...
"%PYTHON_EXE%" -m pip install -e ".[dev]"
set "PIP_RC=%ERRORLEVEL%"
popd
if not "%PIP_RC%"=="0" (
  echo [ERROR] pip install failed with exit code %PIP_RC%.
  exit /b 1
)
echo [OK] Python environment is ready.
exit /b 0

:setup_web
where node >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js was not found. Install Node.js 20+ and reopen this terminal.
  exit /b 1
)
where npm >nul 2>nul
if errorlevel 1 (
  echo [ERROR] npm was not found. Reinstall Node.js 20+.
  exit /b 1
)

set "NODE_VERSION="
for /f "delims=" %%V in ('node --version 2^>nul') do set "NODE_VERSION=%%V"
if not defined NODE_VERSION (
  echo [ERROR] Could not determine the Node.js version.
  exit /b 1
)
set "NODE_MAJOR=%NODE_VERSION:v=%"
for /f "tokens=1 delims=." %%M in ("%NODE_MAJOR%") do set "NODE_MAJOR=%%M"
if not defined NODE_MAJOR (
  echo [ERROR] Could not parse the Node.js version: %NODE_VERSION%
  exit /b 1
)
if %NODE_MAJOR% LSS 20 (
  echo [ERROR] Node.js 20 or newer is required. Found: %NODE_VERSION%
  exit /b 1
)
echo [OK] Node.js %NODE_VERSION%

if exist "%WEB_DIR%\node_modules" (
  echo [OK] apps\web\node_modules already exists; skipping npm ci.
  exit /b 0
)

pushd "%WEB_DIR%"
echo [INFO] Installing web dependencies with npm ci ...
call npm ci
set "NPM_RC=%ERRORLEVEL%"
popd
if not "%NPM_RC%"=="0" (
  echo [ERROR] npm ci failed with exit code %NPM_RC%.
  exit /b 1
)
echo [OK] Web dependencies installed.
exit /b 0


rem ============================================================================
rem  Usage
rem ============================================================================

:usage
echo.
echo Usage: setup.bat [options]
echo.
echo   --skip-python   Do not create/update the Python virtualenv or packages.
echo   --skip-web      Do not install apps\web dependencies (npm ci).
echo   --skip-env      Do not create .env / deploy\docker\.env / apps\web\.env.local.
echo   --help          Show this help.
echo.
echo Environment overrides:
echo   EAIP_PYTHON     Interpreter used to create the virtualenv (default: python).
echo   EAIP_VENV       Virtualenv directory (default: repo\.venv).
exit /b 0
