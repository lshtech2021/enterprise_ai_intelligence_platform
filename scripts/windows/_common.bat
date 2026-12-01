@echo off
rem ============================================================================
rem  EAIP Windows scripts - shared configuration and helper routines.
rem
rem  Initialize from a script with:
rem      call "%~dp0_common.bat"
rem
rem  Call a helper with:
rem      call "%EAIP_LIB%" title "text"
rem      call "%EAIP_LIB%" load_db_env
rem
rem  Batch labels are file-scoped, so helpers are dispatched by name here.
rem  Do not run this file directly.
rem ============================================================================

rem --- Paths -----------------------------------------------------------------
for %%I in ("%~dp0..\..") do set "EAIP_ROOT=%%~fI"
set "SCRIPTS_DIR=%~dp0"
set "EAIP_LIB=%SCRIPTS_DIR%_common.bat"
set "COMPOSE_DIR=%EAIP_ROOT%\deploy\docker"
set "ENV_FILE=%COMPOSE_DIR%\.env"
set "ENV_EXAMPLE=%COMPOSE_DIR%\.env.example"
set "FULL_COMPOSE=%COMPOSE_DIR%\docker-compose.yml"
set "SPIKE_COMPOSE=%COMPOSE_DIR%\docker-compose.spike.yml"
set "DEV_PORTS_COMPOSE=%COMPOSE_DIR%\docker-compose.dev-ports.yml"
set "WEB_DIR=%EAIP_ROOT%\apps\web"
set "BACKUP_ROOT=%EAIP_ROOT%\backups"

if defined EAIP_VENV (
  set "VENV_DIR=%EAIP_VENV%"
) else (
  set "VENV_DIR=%EAIP_ROOT%\.venv"
)
if not defined EAIP_PYTHON set "EAIP_PYTHON=python"

rem --- Compose prefixes ------------------------------------------------------
set "DC_FULL=docker compose --env-file "%ENV_FILE%" -f "%FULL_COMPOSE%""
set "DC_SPIKE=docker compose --env-file "%ENV_FILE%" -f "%SPIKE_COMPOSE%""
set "DC_DEV=docker compose --env-file "%ENV_FILE%" -f "%FULL_COMPOSE%" -f "%DEV_PORTS_COMPOSE%""

rem --- Defaults --------------------------------------------------------------
if not defined EAIP_API_PORT set "EAIP_API_PORT=8000"
if not defined EAIP_WEB_PORT set "EAIP_WEB_PORT=3000"
if not defined EAIP_LOG_TAIL set "EAIP_LOG_TAIL=200"

rem --- Dispatcher -------------------------------------------------------------
if "%~1"=="" exit /b 0
set "EAIP_FN=%~1"
shift

if /i "%EAIP_FN%"=="title" goto :eaip_title
if /i "%EAIP_FN%"=="require_docker" goto :eaip_require_docker
if /i "%EAIP_FN%"=="ensure_env_file" goto :eaip_ensure_env_file
if /i "%EAIP_FN%"=="ensure_root_env_file" goto :eaip_ensure_root_env_file
if /i "%EAIP_FN%"=="locate_venv" goto :eaip_locate_venv
if /i "%EAIP_FN%"=="find_venv_python" goto :eaip_find_venv_python
if /i "%EAIP_FN%"=="load_db_env" goto :eaip_load_db_env
if /i "%EAIP_FN%"=="full_service_running" goto :eaip_full_service_running
if /i "%EAIP_FN%"=="spike_service_running" goto :eaip_spike_service_running
if /i "%EAIP_FN%"=="any_full_containers" goto :eaip_any_full_containers
if /i "%EAIP_FN%"=="any_spike_containers" goto :eaip_any_spike_containers
if /i "%EAIP_FN%"=="http_code" goto :eaip_http_code
if /i "%EAIP_FN%"=="wait_http" goto :eaip_wait_http
if /i "%EAIP_FN%"=="port_free" goto :eaip_port_free
if /i "%EAIP_FN%"=="timestamp" goto :eaip_timestamp
if /i "%EAIP_FN%"=="precreate_uuid_extension" goto :eaip_precreate_uuid_extension

echo [ERROR] Unknown _common helper: %EAIP_FN%
exit /b 2


rem ===========================================================================
rem  Output helpers
rem ===========================================================================

:eaip_title
echo.
echo ============================================================
echo  %~1
echo ============================================================
echo.
exit /b 0


rem ===========================================================================
rem  Tool checks
rem ===========================================================================

:eaip_require_docker
where docker >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Docker CLI was not found on PATH.
  echo         Install Docker Desktop and reopen this terminal.
  exit /b 1
)
docker compose version >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Docker Compose v2 is not available.
  echo         Update Docker Desktop or install the compose plugin.
  exit /b 1
)
docker info --format "{{.ServerVersion}}" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] The Docker daemon is not running.
  echo         Start Docker Desktop and wait until it reports that it is running.
  exit /b 1
)
exit /b 0


rem ===========================================================================
rem  Environment files
rem ===========================================================================

:eaip_ensure_env_file
if exist "%ENV_FILE%" exit /b 0
if not exist "%ENV_EXAMPLE%" (
  echo [ERROR] Missing %ENV_FILE% and %ENV_EXAMPLE%.
  exit /b 1
)
copy /y "%ENV_EXAMPLE%" "%ENV_FILE%" >nul
echo [WARN] Created deploy\docker\.env from .env.example using demo secrets.
echo [WARN] Change the passwords before any shared or remote deployment.
exit /b 0

:eaip_ensure_root_env_file
if exist "%EAIP_ROOT%\.env" exit /b 0
if not exist "%EAIP_ROOT%\.env.example" (
  echo [WARN] Missing .env.example at the repo root; skipping local .env creation.
  exit /b 0
)
copy /y "%EAIP_ROOT%\.env.example" "%EAIP_ROOT%\.env" >nul
echo [INFO] Created local .env from .env.example.
exit /b 0


rem ===========================================================================
rem  Python virtualenv
rem ===========================================================================

:eaip_locate_venv
set "PYTHON_EXE="
set "VENV_ACTIVATE="
if exist "%VENV_DIR%\Scripts\python.exe" (
  set "PYTHON_EXE=%VENV_DIR%\Scripts\python.exe"
  set "VENV_ACTIVATE=%VENV_DIR%\Scripts\activate.bat"
)
if not defined PYTHON_EXE if exist "%EAIP_ROOT%\venv\Scripts\python.exe" (
  set "PYTHON_EXE=%EAIP_ROOT%\venv\Scripts\python.exe"
  set "VENV_ACTIVATE=%EAIP_ROOT%\venv\Scripts\activate.bat"
)
if not defined PYTHON_EXE exit /b 1
exit /b 0

:eaip_find_venv_python
call :eaip_locate_venv
if errorlevel 1 (
  echo [ERROR] Python virtual environment not found.
  echo         Run scripts\windows\setup.bat first.
  exit /b 1
)
exit /b 0


rem ===========================================================================
rem  deploy\docker\.env values needed by the scripts
rem ===========================================================================

:eaip_load_db_env
set "PG_ROOT_USER=eaip_admin"
set "EAIP_APP_PASSWORD=eaip_app_dev_change_me"
set "VALKEY_PASSWORD=valkey_dev_change_me"
set "VALKEY_HOST_PORT=6379"
if not exist "%ENV_FILE%" exit /b 0
for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%ENV_FILE%") do (
  if /i "%%A"=="PG_ROOT_USER" set "PG_ROOT_USER=%%B"
  if /i "%%A"=="EAIP_APP_PASSWORD" set "EAIP_APP_PASSWORD=%%B"
  if /i "%%A"=="VALKEY_PASSWORD" set "VALKEY_PASSWORD=%%B"
  if /i "%%A"=="EAIP_DEV_VALKEY_PORT" if not "%%B"=="" set "VALKEY_HOST_PORT=%%B"
)
exit /b 0


rem ===========================================================================
rem  Docker service state
rem ===========================================================================

:eaip_full_service_running
%DC_FULL% ps --status running --services 2>nul | findstr /i /c:"%~1" >nul
exit /b %ERRORLEVEL%

:eaip_spike_service_running
%DC_SPIKE% ps --status running --services 2>nul | findstr /i /c:"%~1" >nul
exit /b %ERRORLEVEL%

:eaip_any_full_containers
%DC_FULL% ps --status running --services 2>nul | findstr . >nul
exit /b %ERRORLEVEL%

:eaip_any_spike_containers
%DC_SPIKE% ps --status running --services 2>nul | findstr . >nul
exit /b %ERRORLEVEL%


rem ===========================================================================
rem  HTTP helpers
rem ===========================================================================

:eaip_http_code
rem Returns the HTTP status code in _code; 000 when unreachable.
set "_code=000"
where curl.exe >nul 2>nul
if errorlevel 1 exit /b 0
for /f "usebackq delims=" %%H in (`curl.exe -s -o nul -w "%%{http_code}" --max-time 5 "%~1" 2^>nul`) do set "_code=%%H"
exit /b 0

:eaip_wait_http
rem %1 = URL, %2 = attempts, %3 = display name. Sleeps 2s between attempts.
set "_url=%~1"
set "_attempts=%~2"
for /l %%I in (1,1,%_attempts%) do (
  curl.exe -fsS --max-time 3 "%_url%" >nul 2>nul
  if not errorlevel 1 (
    echo [OK] %~3 is reachable.
    exit /b 0
  )
  timeout /t 2 /nobreak >nul
)
echo [WARN] %~3 did not become ready: %~1
exit /b 1


rem ===========================================================================
rem  Ports
rem ===========================================================================

:eaip_port_free
rem Returns 0 when %1 is free, 1 when a listener already owns the port.
netstat -ano | findstr /c:":%~1 " | findstr /i "LISTENING" >nul
if errorlevel 1 exit /b 0
exit /b 1


rem ===========================================================================
rem  Misc
rem ===========================================================================

:eaip_timestamp
set "STAMP="
for /f "usebackq delims=" %%T in (`powershell -NoProfile -Command "Get-Date -Format 'yyyyMMdd-HHmmss'" 2^>nul`) do set "STAMP=%%T"
if not defined STAMP set "STAMP=backup"
exit /b 0

:eaip_precreate_uuid_extension
rem Migration 001 needs CREATE EXTENSION IF NOT EXISTS "uuid-ossp", and
rem migration 002 creates the analytics schema. The eaip_app role cannot create
rem untrusted extensions or schemas without database-level CREATE, so grant
rem both as the Postgres superuser before Alembic runs as eaip_app.
rem Returns 0 on success or when no container is available, 1 on error.
call :eaip_load_db_env
set "_ext_sql=CREATE EXTENSION IF NOT EXISTS "uuid-ossp"; GRANT CREATE ON DATABASE eaip_core TO eaip_app;"
call :eaip_full_service_running postgres
if errorlevel 1 goto :eaip_precreate_spike
echo %_ext_sql% | %DC_FULL% exec -T postgres psql -U "%PG_ROOT_USER%" -d eaip_core -v ON_ERROR_STOP=1 >nul 2>&1
if errorlevel 1 exit /b 1
exit /b 0
:eaip_precreate_spike
call :eaip_spike_service_running postgres
if errorlevel 1 exit /b 0
echo %_ext_sql% | %DC_SPIKE% exec -T postgres psql -U "%PG_ROOT_USER%" -d eaip_core -v ON_ERROR_STOP=1 >nul 2>&1
if errorlevel 1 exit /b 1
exit /b 0
