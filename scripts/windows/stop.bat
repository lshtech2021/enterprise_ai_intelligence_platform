@echo off
rem ============================================================================
rem  EAIP stop - stop the Docker stacks.
rem
rem  Usage: stop.bat [--wipe]
rem
rem  --wipe   Also delete all EAIP Docker volumes (PostgreSQL, Valkey,
rem           SeaweedFS and Docling model data). Requires typed confirmation.
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "WIPE=0"
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--wipe" set "WIPE=1"
  if /i "%%~A"=="--volumes" set "WIPE=1"
)

call "%EAIP_LIB%" title "EAIP stop"
call "%EAIP_LIB%" require_docker
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" ensure_env_file
if errorlevel 1 exit /b 1

if "%WIPE%"=="1" (
  echo [WARNING] --wipe removes ALL EAIP Docker volumes:
  echo           PostgreSQL data, Valkey data, SeaweedFS objects, Docling models.
  echo           Host backups under %BACKUP_ROOT% are NOT removed.
  call :confirm_wipe
  if errorlevel 1 (
    echo Cancelled.
    exit /b 0
  )
)

echo [INFO] Stopping eaip-stack ...
if "%WIPE%"=="1" (
  %DC_FULL% down --remove-orphans --volumes
) else (
  %DC_FULL% down --remove-orphans
)
echo [INFO] Stopping eaip-spike ...
if "%WIPE%"=="1" (
  %DC_SPIKE% down --remove-orphans --volumes
) else (
  %DC_SPIKE% down --remove-orphans
)
echo [OK] EAIP containers stopped.
if "%WIPE%"=="1" echo [INFO] Stack volumes were deleted.
exit /b 0


:confirm_wipe
set "CONFIRM="
set /p "CONFIRM=Type WIPE to delete the EAIP volumes: "
if /i not "%CONFIRM%"=="WIPE" exit /b 1
exit /b 0


:usage
echo.
echo Usage: stop.bat [--wipe]
echo.
echo Stops the eaip-stack and eaip-spike compose projects.
echo   --wipe      Also delete named volumes after typed confirmation.
echo.
echo Data located in host backups (backups\) is never removed by this script.
exit /b 0
