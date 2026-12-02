@echo off
rem ============================================================================
rem  EAIP deploy - build and start the full Docker stack, then migrate.
rem
rem  Usage: deploy.bat [--pull] [--no-build] [--no-migrate]
rem
rem  Starts: postgres, valkey, seaweedfs, keycloak, litellm, docling,
rem          superset, temporal (+ UI/worker), eaip-api and eaip-web.
rem  Optional Langfuse is env-only (LANGFUSE_*); not a compose service.
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "PULL=0"
set "DO_BUILD=1"
set "DO_MIGRATE=1"
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--pull" set "PULL=1"
  if /i "%%~A"=="--no-build" set "DO_BUILD=0"
  if /i "%%~A"=="--no-migrate" set "DO_MIGRATE=0"
)

call "%EAIP_LIB%" title "EAIP deploy - full Docker stack"
call "%EAIP_LIB%" require_docker
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" ensure_env_file
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" load_db_env

call "%EAIP_LIB%" any_full_containers
if not errorlevel 1 goto :ports_ok
for %%P in (8000 3000 8080 8088 8233) do (
  call "%EAIP_LIB%" port_free %%P
  if errorlevel 1 (
    echo [ERROR] Host port %%P is already in use.
    echo         Stop the conflicting service before deploying eaip-stack.
    exit /b 1
  )
)
:ports_ok

if "%PULL%"=="1" (
  echo [INFO] Pulling images ...
  %DC_FULL% pull
  if errorlevel 1 echo [WARN] Some images could not be pulled; continuing with local images.
)

echo [INFO] Starting eaip-stack ...
if "%DO_BUILD%"=="1" (
  %DC_FULL% up -d --build --remove-orphans
) else (
  %DC_FULL% up -d --remove-orphans
)
if errorlevel 1 (
  echo [ERROR] docker compose up failed.
  exit /b 1
)

echo [INFO] Waiting for eaip-api ...
call "%EAIP_LIB%" wait_http "http://localhost:%EAIP_API_PORT%/health" 90 "eaip-api"
if errorlevel 1 (
  echo [ERROR] eaip-api did not become healthy.
  echo ----- eaip-api logs -----
  %DC_FULL% logs --tail=80 eaip-api
  exit /b 1
)

if "%DO_MIGRATE%"=="1" (
  echo [INFO] Preparing database extensions and migration privileges ...
  call "%EAIP_LIB%" precreate_uuid_extension
  if errorlevel 1 echo [WARN] Could not prepare uuid-ossp / database CREATE privilege; migration may fail.
  echo [INFO] Applying Alembic migrations ...
  %DC_FULL% exec -T eaip-api alembic -c database/alembic.ini upgrade head
  if errorlevel 1 (
    echo [ERROR] Database migration failed.
    exit /b 1
  )
  echo [OK] Database schema is up to date.
) else (
  echo [SKIP] Database migrations (--no-migrate)
)

echo [INFO] Waiting for eaip-web ...
call "%EAIP_LIB%" wait_http "http://localhost:%EAIP_WEB_PORT%/" 45 "eaip-web"
if errorlevel 1 echo [WARN] eaip-web is not reachable yet; check logs with: logs.bat eaip-web

echo [INFO] Waiting for Temporal UI ...
call "%EAIP_LIB%" wait_http "http://localhost:8233/" 45 "temporal-ui"
if errorlevel 1 echo [WARN] Temporal UI is not reachable yet; check logs with: logs.bat temporal-ui

echo.
echo [DONE] EAIP stack is running:
echo   Web         http://localhost:%EAIP_WEB_PORT%
echo   API         http://localhost:%EAIP_API_PORT%
echo   API docs    http://localhost:%EAIP_API_PORT%/docs
echo   Keycloak    http://localhost:8080
echo   Superset    http://localhost:8088
echo   Temporal UI http://localhost:8233
echo.
echo Optional: set LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY in deploy\docker\.env
echo for eval/LLM traces ^(no local Langfuse container^).
echo.
echo Operations:
echo   scripts\windows\status.bat             Show containers and endpoints
echo   scripts\windows\healthcheck.bat        Fail-fast health probe
echo   scripts\windows\logs.bat -f             Follow all logs
echo   scripts\windows\logs.bat eaip-temporal-worker -f
echo   scripts\windows\backup.bat             Dump PostgreSQL databases
echo   scripts\windows\stop.bat               Stop the stack, keep volumes
exit /b 0


:usage
echo.
echo Usage: deploy.bat [options]
echo.
echo   --pull         Pull container images before starting.
echo   --no-build     Do not rebuild eaip-api / eaip-web images.
echo   --no-migrate   Skip Alembic migrations after startup.
echo.
echo Requires Docker Desktop and deploy\docker\.env.
echo The .env file is created from .env.example with demo secrets on first run.
exit /b 0
