@echo off
rem ============================================================================
rem  EAIP backup - dump the PostgreSQL databases into backups\<timestamp>.
rem
rem  Usage: backup.bat [--objects]
rem
rem  --objects   Also archive the SeaweedFS data directory (best effort).
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "WITH_OBJECTS=0"
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--objects" set "WITH_OBJECTS=1"
)

call "%EAIP_LIB%" title "EAIP backup"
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

call "%EAIP_LIB%" timestamp
set "DEST=%BACKUP_ROOT%\%STAMP%"
if exist "%DEST%" set "DEST=%DEST%-%RANDOM%"
if not exist "%BACKUP_ROOT%" mkdir "%BACKUP_ROOT%"
mkdir "%DEST%"
if not exist "%DEST%" (
  echo [ERROR] Could not create backup directory: %DEST%
  exit /b 1
)

echo [INFO] Backup target: %DEST%
echo [INFO] Compose stack: %STACK%
echo.
set "FAILED="
for %%D in (eaip_core eaip_analytics keycloak litellm superset temporal temporal_visibility) do (
  echo [INFO] Dumping %%D ...
  %DC% exec -T postgres pg_dump -U "%PG_ROOT_USER%" -Fc -d %%D > "%DEST%\%%D.dump" 2>"%DEST%\%%D.err"
  if errorlevel 1 (
    echo [ERROR] pg_dump failed for %%D. Error details:
    type "%DEST%\%%D.err"
    set "FAILED=1"
  ) else (
    del "%DEST%\%%D.err" >nul 2>nul
  )
)

echo [INFO] Dumping global roles and tablespaces ...
%DC% exec -T postgres pg_dumpall -U "%PG_ROOT_USER%" --globals-only > "%DEST%\globals.sql" 2>"%DEST%\globals.err"
if errorlevel 1 (
  echo [ERROR] pg_dumpall --globals-only failed:
  type "%DEST%\globals.err"
  set "FAILED=1"
) else (
  del "%DEST%\globals.err" >nul 2>nul
)

for %%F in ("%DEST%\*.dump") do (
  if %%~zF LEQ 0 (
    echo [ERROR] Empty dump file: %%~nxF
    set "FAILED=1"
  )
)

if "%WITH_OBJECTS%"=="1" (
  echo [INFO] Archiving SeaweedFS data, best effort ...
  %DC% exec -T seaweedfs tar -czf - -C /data . > "%DEST%\seaweedfs-data.tar.gz" 2>"%DEST%\seaweedfs.err"
  if errorlevel 1 (
    echo [WARN] SeaweedFS archive failed. See seaweedfs.err
    del "%DEST%\seaweedfs-data.tar.gz" >nul 2>nul
    set "FAILED=1"
  ) else (
    del "%DEST%\seaweedfs.err" >nul 2>nul
  )
)

> "%DEST%\manifest.txt" (
  echo EAIP database backup
  echo Created: %STAMP%
  echo Compose stack: %STACK%
  echo Databases: eaip_core eaip_analytics keycloak litellm superset temporal temporal_visibility
  echo Objects included: %WITH_OBJECTS%
  echo Restore with: scripts\windows\restore.bat "%DEST%"
)

echo.
if defined FAILED (
  echo [FAILED] Backup completed with errors. Inspect files in:
  echo          %DEST%
  exit /b 1
)
echo [DONE] Backup completed: %DEST%
echo        Restore with: scripts\windows\restore.bat "%DEST%"
exit /b 0


:usage
echo.
echo Usage: backup.bat [--objects]
echo.
echo Dumps eaip_core, eaip_analytics, keycloak, litellm, superset, temporal
echo and temporal_visibility with pg_dump -Fc plus global roles (globals.sql) into:
echo   backups\yyyyMMdd-HHmmss\
echo.
echo   --objects   Also archive the SeaweedFS /data directory.
echo               Object archives are not included by default.
echo.
echo The Postgres container must be running. Backups never touch stack volumes.
exit /b 0
