@echo off
rem ============================================================================
rem  EAIP restore - restore PostgreSQL databases from a backup.bat directory.
rem
rem  Usage: restore.bat <backup-directory> [--yes]
rem
rem  DESTRUCTIVE: existing database objects are dropped and replaced.
rem  Run backup.bat first if the current data matters.
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "SRC="
set "ASSUME_YES=0"
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--yes" set "ASSUME_YES=1"
  if /i not "%%~A"=="--yes" if /i not "%%~A"=="--help" if /i not "%%~A"=="-h" set "SRC=%%~A"
)
if "%SRC%"=="" (
  echo [ERROR] Backup directory is required.
  echo         Usage: restore.bat ^<backup-directory^> [--yes]
  exit /b 1
)
if not exist "%SRC%\" (
  echo [ERROR] Backup directory not found: %SRC%
  exit /b 1
)
dir /b "%SRC%\*.dump" >nul 2>nul
if errorlevel 1 (
  echo [ERROR] No .dump files found in: %SRC%
  exit /b 1
)

call "%EAIP_LIB%" title "EAIP restore"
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
  echo [ERROR] PostgreSQL is not accepting TCP connections.
  echo         Wait for initialization to finish and try again.
  exit /b 1
)

echo [WARNING] This restores databases from:
echo           %SRC%
echo [WARNING] into the %STACK% stack and REPLACES current objects.
echo.
if "%ASSUME_YES%"=="0" call :confirm_restore
if "%ASSUME_YES%"=="0" if errorlevel 1 (
  echo Cancelled.
  exit /b 0
)

set "RUNNING_FILE=%TEMP%\eaip_restore_running.txt"
if /i "%STACK%"=="full" (
  %DC% ps --status running --services > "%RUNNING_FILE%" 2>nul
  echo [INFO] Stopping application services that use PostgreSQL ...
  %DC% stop eaip-web eaip-api keycloak superset litellm eaip-temporal-worker temporal-ui temporal >nul 2>nul
)

if exist "%SRC%\globals.sql" (
  echo [INFO] Restoring global roles, best effort ...
  %DC% exec -T postgres psql -U "%PG_ROOT_USER%" -d postgres < "%SRC%\globals.sql" >nul 2>nul
  echo [INFO] Existing roles may emit duplicate-role notices; this is expected.
)

set "FAILED="
for %%D in (eaip_core eaip_analytics keycloak litellm superset temporal temporal_visibility) do (
  if exist "%SRC%\%%D.dump" (
    echo [INFO] Restoring %%D ...
    %DC% exec -T postgres pg_restore -U "%PG_ROOT_USER%" -d %%D --clean --if-exists --no-owner < "%SRC%\%%D.dump" > "%TEMP%\eaip_restore_%%D.log" 2>&1
    if errorlevel 1 (
      echo [ERROR] pg_restore reported errors for %%D:
      type "%TEMP%\eaip_restore_%%D.log"
      set "FAILED=1"
    ) else (
      del "%TEMP%\eaip_restore_%%D.log" >nul 2>nul
    )
  ) else (
    echo [SKIP] No %%D.dump in the backup directory.
  )
)

if /i "%STACK%"=="full" (
  echo [INFO] Restarting services that were running before the restore ...
  for /f "usebackq delims=" %%S in ("%RUNNING_FILE%") do (
    if /i not "%%~S"=="postgres" (
      echo   - %%S
      %DC% start %%S
      if errorlevel 1 echo [WARN] Could not start %%S. Run deploy.bat to reconcile.
    )
  )
  del "%RUNNING_FILE%" >nul 2>nul
)

echo.
if defined FAILED (
  echo [FAILED] Restore completed with errors. Review the messages above.
  exit /b 1
)
echo [DONE] Restore completed. Verify with scripts\windows\healthcheck.bat
exit /b 0


:confirm_restore
set "CONFIRM="
set /p "CONFIRM=Type RESTORE to overwrite the databases: "
if /i not "%CONFIRM%"=="RESTORE" exit /b 1
exit /b 0


:usage
echo.
echo Usage: restore.bat ^<backup-directory^> [--yes]
echo.
echo Restores eaip_core.dump, eaip_analytics.dump, keycloak.dump,
echo litellm.dump, superset.dump, temporal.dump and temporal_visibility.dump
echo when present. Missing dumps are skipped.
echo.
echo   --yes     Skip the typed RESTORE confirmation.
echo.
echo WARNINGS:
echo   - Existing database objects are dropped and replaced.
echo   - Create a fresh backup first if current data matters.
echo   - Full-stack application services are stopped during restore and restarted after.
exit /b 0
