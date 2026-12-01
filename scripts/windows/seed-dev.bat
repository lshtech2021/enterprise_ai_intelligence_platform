@echo off
rem ============================================================================
rem  EAIP seed-dev - create the local DevAuth tenant and workspaces.
rem
rem  The web app's DevAuth provider uses fixed tenant/workspace UUIDs
rem  (apps/web/src/lib/auth.ts). These rows must exist before uploading.
rem
rem  Usage: seed-dev.bat
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
)

call "%EAIP_LIB%" title "EAIP dev tenant/workspace seed"
call "%EAIP_LIB%" require_docker
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" ensure_env_file
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" load_db_env

set "DC="
set "STACK=full"
call "%EAIP_LIB%" full_service_running postgres
if not errorlevel 1 (
  set "DC=%DC_FULL%"
) else (
  call "%EAIP_LIB%" spike_service_running postgres
  if not errorlevel 1 (
    set "DC=%DC_SPIKE%"
    set "STACK=spike"
  )
)
if not defined DC (
  echo [ERROR] No EAIP PostgreSQL container is running.
  echo         Start the stack with deploy.bat or dev-infra.bat first.
  exit /b 1
)

%DC% exec -T postgres pg_isready -h 127.0.0.1 -U "%PG_ROOT_USER%" -d eaip_core >nul 2>nul
if errorlevel 1 (
  echo [ERROR] PostgreSQL is not accepting connections.
  exit /b 1
)

echo [INFO] Seeding local DevAuth tenant/workspaces into the %STACK% stack ...
%DC% exec -T postgres psql -U "%PG_ROOT_USER%" -d eaip_core -v ON_ERROR_STOP=1 -c "INSERT INTO tenants (id, name) VALUES ('00000000-0000-4000-8000-000000000001', 'EAIP Dev Tenant') ON CONFLICT (id) DO NOTHING; INSERT INTO workspaces (id, tenant_id, name) VALUES ('00000000-0000-4000-8000-0000000000a1', '00000000-0000-4000-8000-000000000001', 'Operations'), ('00000000-0000-4000-8000-0000000000a2', '00000000-0000-4000-8000-000000000001', 'Finance') ON CONFLICT (id) DO NOTHING;"
if errorlevel 1 (
  echo [ERROR] Seed failed. Make sure migrations have created the tables:
  echo         scripts\windows\migrate.bat
  exit /b 1
)

echo [OK] Dev tenant/workspaces are present.
%DC% exec -T postgres psql -U "%PG_ROOT_USER%" -d eaip_core -c "SELECT id, name FROM tenants ORDER BY id;" -c "SELECT id, tenant_id, name FROM workspaces ORDER BY id;"
exit /b 0


:usage
echo.
echo Usage: seed-dev.bat
echo.
echo Creates the tenant/workspace rows used by the web app DevAuth stub:
echo   tenant    00000000-0000-4000-8000-000000000001  EAIP Dev Tenant
echo   workspace 00000000-0000-4000-8000-0000000000a1  Operations
echo   workspace 00000000-0000-4000-8000-0000000000a2  Finance
echo.
echo Idempotent: existing IDs are left unchanged.
echo Requires a running PostgreSQL container and completed migrations.
exit /b 0
