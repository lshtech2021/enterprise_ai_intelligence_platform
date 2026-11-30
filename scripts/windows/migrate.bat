@echo off
rem ============================================================================
rem  EAIP migrate - run Alembic in the API container or on the host.
rem
rem  Usage:
rem      migrate.bat [--host^|--docker] [--yes] [action] [arg]
rem
rem  Actions:
rem      upgrade [rev]     alembic upgrade head (default) or the given revision
rem      current           alembic current
rem      history           alembic history --verbose
rem      down [rev]        alembic downgrade -1 or the given revision
rem      revision "msg"    create a new migration
rem
rem  Mode is auto-detected: the eaip-api container when running, otherwise host.
rem  Host mode needs .venv and PostgreSQL published on localhost:5432.
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "MODE=auto"
set "ASSUME_YES=0"
set "ACTION="
set "ARG="
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--host" set "MODE=host"
  if /i "%%~A"=="--docker" set "MODE=docker"
  if /i "%%~A"=="--yes" set "ASSUME_YES=1"
  if /i "%%~A"=="upgrade" set "ACTION=upgrade"
  if /i "%%~A"=="current" set "ACTION=current"
  if /i "%%~A"=="history" set "ACTION=history"
  if /i "%%~A"=="down" set "ACTION=down"
  if /i "%%~A"=="revision" set "ACTION=revision"
  if /i "%%~A"=="head" set "ARG=head"
  if /i not "%%~A"=="--host" if /i not "%%~A"=="--docker" if /i not "%%~A"=="--yes" if /i not "%%~A"=="--help" if /i not "%%~A"=="-h" if /i not "%%~A"=="upgrade" if /i not "%%~A"=="current" if /i not "%%~A"=="history" if /i not "%%~A"=="down" if /i not "%%~A"=="revision" if /i not "%%~A"=="head" set "ARG=%%~A"
)

call "%EAIP_LIB%" title "EAIP database migrations"
call "%EAIP_LIB%" ensure_env_file
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" load_db_env

if "%ACTION%"=="" set "ACTION=upgrade"
if /i "%ACTION%"=="upgrade" if "%ARG%"=="" set "ARG=head"
if /i "%ACTION%"=="down" if "%ARG%"=="" set "ARG=-1"
if /i "%ACTION%"=="revision" if "%ARG%"=="" (
  echo [ERROR] revision requires a message.
  echo         Example: migrate.bat revision "add document metadata column"
  exit /b 1
)

set "ALEMBIC_CMD="
if /i "%ACTION%"=="upgrade" set "ALEMBIC_CMD=upgrade %ARG%"
if /i "%ACTION%"=="current" set "ALEMBIC_CMD=current"
if /i "%ACTION%"=="history" set "ALEMBIC_CMD=history --verbose"
if /i "%ACTION%"=="down" set "ALEMBIC_CMD=downgrade %ARG%"
if /i "%ACTION%"=="revision" set "ALEMBIC_CMD=revision -m "%ARG%""

set "NEED_CONFIRM=0"
if /i "%ACTION%"=="down" if "%ASSUME_YES%"=="0" set "NEED_CONFIRM=1"
if "%NEED_CONFIRM%"=="1" (
  call :confirm_down
  if errorlevel 1 (
    echo Cancelled.
    exit /b 0
  )
)

if /i "%MODE%"=="auto" (
  set "MODE=host"
  %DC_FULL% ps --status running -q eaip-api 2>nul | findstr . >nul
  if not errorlevel 1 set "MODE=docker"
)

if /i "%MODE%"=="docker" goto :run_docker

rem --- Host mode --------------------------------------------------------------
call "%EAIP_LIB%" find_venv_python
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" precreate_uuid_extension
if errorlevel 1 echo [WARN] Could not prepare uuid-ossp / database CREATE privilege; migration may fail.

set "_DB_URL="
if exist "%EAIP_ROOT%\.env" (
  for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%EAIP_ROOT%\.env") do (
    if /i "%%A"=="DATABASE_URL" set "_DB_URL=%%B"
  )
)
if not defined _DB_URL set "_DB_URL=postgresql+asyncpg://eaip_app:%EAIP_APP_PASSWORD%@localhost:5432/eaip_core"

echo [INFO] Mode: host
echo [INFO] Alembic command: %ALEMBIC_CMD%
echo [INFO] Requires PostgreSQL on localhost:5432. Start dev-infra.bat or spike.bat first.
pushd "%EAIP_ROOT%"
set "DATABASE_URL=%_DB_URL%"
"%PYTHON_EXE%" -m alembic -c database/alembic.ini %ALEMBIC_CMD%
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%

rem --- Docker mode ------------------------------------------------------------
:run_docker
call "%EAIP_LIB%" full_service_running eaip-api
if errorlevel 1 (
  echo [ERROR] The eaip-api container is not running.
  echo         Start it with deploy.bat, or force host mode with --host.
  exit /b 1
)
call "%EAIP_LIB%" precreate_uuid_extension
if errorlevel 1 echo [WARN] Could not prepare uuid-ossp / database CREATE privilege; migration may fail.

echo [INFO] Mode: docker
echo [INFO] Alembic command: %ALEMBIC_CMD%
%DC_FULL% exec -T eaip-api alembic -c database/alembic.ini %ALEMBIC_CMD%
exit /b %ERRORLEVEL%


:confirm_down
set "CONFIRM="
echo [WARNING] Downgrading the database schema may destroy data.
set /p "CONFIRM=Type DOWN to continue: "
if /i not "%CONFIRM%"=="DOWN" exit /b 1
exit /b 0


:usage
echo.
echo Usage: migrate.bat [--host^|--docker] [--yes] [action] [arg]
echo.
echo   --host       Run Alembic on the host (requires .venv and localhost:5432).
echo   --docker     Run Alembic inside the eaip-api container.
echo   --yes        Skip the downgrade confirmation prompt.
echo.
echo Actions:
echo   upgrade [rev]      Apply migrations up to head (default) or rev.
echo   current            Show the current revision.
echo   history            Show migration history.
echo   down [rev]         Downgrade one revision (default) or to rev.
echo   revision "msg"     Create a new migration script.
echo.
echo Examples:
echo   migrate.bat
echo   migrate.bat current
echo   migrate.bat down -1 --yes
echo   migrate.bat --host revision "add analytics index"
exit /b 0
