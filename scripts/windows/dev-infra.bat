@echo off
rem ============================================================================
rem  EAIP dev infrastructure - start the Docker dependencies with localhost
rem  port mappings so host-run API/Web/Alambic can reach them.
rem
rem  Usage: dev-infra.bat [--minimal] [--no-migrate]
rem
rem  --minimal      Start only postgres, valkey, seaweedfs and docling.
rem                 Suitable for the fake-LLM / fake-Superset local slice.
rem  --no-migrate   Do not run Alembic after the services are up.
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "MINIMAL=0"
set "DO_MIGRATE=1"
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--minimal" set "MINIMAL=1"
  if /i "%%~A"=="--no-migrate" set "DO_MIGRATE=0"
)

call "%EAIP_LIB%" title "EAIP local dev infrastructure"
call "%EAIP_LIB%" require_docker
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" ensure_env_file
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" load_db_env

call "%EAIP_LIB%" full_service_running eaip-api
if not errorlevel 1 (
  echo [ERROR] The containerized eaip-api is already running.
  echo         Stop the stack with stop.bat before using host-run development.
  exit /b 1
)

if not exist "%DEV_PORTS_COMPOSE%" (
  echo [ERROR] Missing %DEV_PORTS_COMPOSE%.
  exit /b 1
)

set "SERVICES=postgres valkey seaweedfs keycloak litellm docling-serve docling-worker superset temporal temporal-ui eaip-temporal-worker"
if "%MINIMAL%"=="1" set "SERVICES=postgres valkey seaweedfs docling-serve docling-worker"

call "%EAIP_LIB%" any_full_containers
if not errorlevel 1 goto :ports_ok
call "%EAIP_LIB%" any_spike_containers
if not errorlevel 1 goto :ports_ok
set "PORTS=5432 %VALKEY_HOST_PORT% 8333 5001"
if not "%MINIMAL%"=="1" set "PORTS=5432 %VALKEY_HOST_PORT% 8333 5001 4000 8080 8088 7233 8233"
for %%P in (%PORTS%) do (
  call "%EAIP_LIB%" port_free %%P
  if errorlevel 1 (
    echo [ERROR] Host port %%P is already in use.
    echo         Stop the conflicting service, set EAIP_DEV_VALKEY_PORT in
    echo         deploy\docker\.env, or change the mapping and URLs in .env.
    exit /b 1
  )
)
:ports_ok

echo [INFO] Starting Docker services with 127.0.0.1 port mappings.
echo [INFO] Services: %SERVICES%
%DC_DEV% up -d --remove-orphans %SERVICES%
if errorlevel 1 (
  echo [ERROR] docker compose up failed.
  exit /b 1
)

echo [INFO] Waiting for PostgreSQL ...
for /l %%I in (1,1,60) do (
  %DC_DEV% exec -T postgres pg_isready -h 127.0.0.1 -U "%PG_ROOT_USER%" -d eaip_core >nul 2>nul
  if not errorlevel 1 goto :pg_ready
  timeout /t 2 /nobreak >nul
)
echo [ERROR] PostgreSQL did not become ready.
%DC_DEV% logs --tail=60 postgres
exit /b 1
:pg_ready
echo [OK] PostgreSQL is accepting connections.

call "%EAIP_LIB%" precreate_uuid_extension
if errorlevel 1 echo [WARN] Could not prepare uuid-ossp / database CREATE privilege.

if "%DO_MIGRATE%"=="1" (
  call "%EAIP_LIB%" locate_venv
  if errorlevel 1 (
    echo [WARN] Python virtualenv not found; run setup.bat and then migrate.bat.
  ) else (
    echo [INFO] Applying database migrations ...
    call "%SCRIPTS_DIR%migrate.bat" --host --yes
    if errorlevel 1 (
      echo [ERROR] Database migration failed. Inspect the output above.
      set "MIGRATION_FAILED=1"
    )
  )
) else (
  echo [SKIP] Database migrations (--no-migrate)
)

echo [INFO] Ensuring local DevAuth tenant/workspaces ...
call "%SCRIPTS_DIR%seed-dev.bat"
if errorlevel 1 echo [WARN] Dev seed failed. Run migrate.bat, then seed-dev.bat.

echo.
echo [DONE] Local dev infrastructure is available:
echo   PostgreSQL   127.0.0.1:5432
echo   Valkey       127.0.0.1:%VALKEY_HOST_PORT%
echo   SeaweedFS    127.0.0.1:8333
echo   Docling      http://localhost:5001
if not "%MINIMAL%"=="1" echo   Keycloak     http://localhost:8080
if not "%MINIMAL%"=="1" echo   LiteLLM      http://localhost:4000
if not "%MINIMAL%"=="1" echo   Superset     http://localhost:8088
if not "%MINIMAL%"=="1" echo   Temporal     127.0.0.1:7233  ^(set TEMPORAL_HOST=localhost:7233 in root .env^)
if not "%MINIMAL%"=="1" echo   Temporal UI  http://localhost:8233
if "%MINIMAL%"=="1" echo   Keycloak / LiteLLM / Superset / Temporal are not started in minimal mode.
echo.
echo Docling may continue downloading models after startup; watch logs with:
echo   scripts\windows\logs.bat docling-serve -f
echo.
echo Next:
echo   scripts\windows\dev-api.bat    Start the API on http://localhost:%EAIP_API_PORT%
echo   scripts\windows\dev-web.bat    Start the web UI on http://localhost:%EAIP_WEB_PORT%
echo   scripts\windows\dev-all.bat    Start both in separate windows
if defined MIGRATION_FAILED (
  echo.
  echo [FAILED] Infrastructure is running, but database migrations failed.
  echo          Fix the error above and run scripts\windows\migrate.bat.
  exit /b 1
)
exit /b 0


:usage
echo.
echo Usage: dev-infra.bat [options]
echo.
echo   --minimal      Start only postgres, valkey, seaweedfs, docling-serve,
echo                  docling-worker. Skips Keycloak, LiteLLM, Superset and Temporal.
echo   --no-migrate   Do not run Alembic migrations after startup.
echo.
echo The services are started from docker-compose.yml with
echo docker-compose.dev-ports.yml, so private ports bind to 127.0.0.1.
exit /b 0
