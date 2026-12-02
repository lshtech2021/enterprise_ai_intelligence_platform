@echo off
rem ============================================================================
rem  EAIP db shell - open psql inside the running PostgreSQL container.
rem
rem  Usage: db-shell.bat [--spike] [database]
rem         default database: eaip_core
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "STACK=full"
set "DB=eaip_core"
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--spike" set "STACK=spike"
  if /i not "%%~A"=="--spike" if /i not "%%~A"=="--help" if /i not "%%~A"=="-h" set "DB=%%~A"
)

call "%EAIP_LIB%" title "EAIP database shell"
call "%EAIP_LIB%" require_docker
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" ensure_env_file
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" load_db_env

set "DC=%DC_FULL%"
if /i "%STACK%"=="spike" set "DC=%DC_SPIKE%"

if /i "%STACK%"=="spike" (
  call "%EAIP_LIB%" spike_service_running postgres
) else (
  call "%EAIP_LIB%" full_service_running postgres
)
if errorlevel 1 (
  echo [ERROR] The PostgreSQL container for the %STACK% stack is not running.
  echo         Start it with deploy.bat, dev-infra.bat or spike.bat first.
  exit /b 1
)

echo [INFO] Opening psql as %PG_ROOT_USER% on database %DB% ...
echo        Type \q to exit.
echo.
%DC% exec postgres psql -U "%PG_ROOT_USER%" -d "%DB%"
exit /b %ERRORLEVEL%


:usage
echo.
echo Usage: db-shell.bat [--spike] [database]
echo.
echo   --spike      Use the eaip-spike compose project.
echo   database     Database name (default: eaip_core). Examples:
echo                eaip_core, eaip_analytics, keycloak, litellm, superset,
echo                temporal, temporal_visibility.
echo.
echo Connects as the PostgreSQL superuser from deploy\docker\.env.
exit /b 0
