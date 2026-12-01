@echo off
rem ============================================================================
rem  EAIP Docling spike - manage the SPIKE-01 compose subset and benchmark.
rem
rem  Usage:
rem      spike.bat            Start the spike stack, wait, run the benchmark
rem      spike.bat up         Start the spike stack and wait for docling
rem      spike.bat bench      Run scripts\spike_benchmark.py only
rem      spike.bat status     Show spike containers
rem      spike.bat down       Stop the spike stack
rem      spike.bat down --wipe  Stop and delete spike volumes
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "ACTION=up"
set "WIPE=0"
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="up" set "ACTION=up"
  if /i "%%~A"=="down" set "ACTION=down"
  if /i "%%~A"=="bench" set "ACTION=bench"
  if /i "%%~A"=="status" set "ACTION=status"
  if /i "%%~A"=="--down" set "ACTION=down"
  if /i "%%~A"=="--wipe" set "WIPE=1"
)

call "%EAIP_LIB%" title "EAIP Docling spike"

if /i "%ACTION%"=="down" (
  call "%EAIP_LIB%" require_docker
  if errorlevel 1 exit /b 1
  call "%EAIP_LIB%" ensure_env_file
  if "%WIPE%"=="1" (
    echo [WARNING] --wipe removes the spike PostgreSQL, Valkey, SeaweedFS and model volumes.
    call :confirm_wipe
    if errorlevel 1 (
      echo Cancelled.
      exit /b 0
    )
    %DC_SPIKE% down --remove-orphans --volumes
  ) else (
    %DC_SPIKE% down --remove-orphans
  )
  echo [OK] Spike stack stopped.
  exit /b 0
)

if /i "%ACTION%"=="status" (
  call "%EAIP_LIB%" require_docker
  if errorlevel 1 exit /b 1
  call "%EAIP_LIB%" ensure_env_file
  %DC_SPIKE% ps
  exit /b 0
)

if /i "%ACTION%"=="bench" goto :benchmark

call "%EAIP_LIB%" require_docker
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" ensure_env_file
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" load_db_env

call "%EAIP_LIB%" any_spike_containers
if not errorlevel 1 goto :ports_ok
for %%P in (5432 %VALKEY_HOST_PORT% 8333 5001) do (
  call "%EAIP_LIB%" port_free %%P
  if errorlevel 1 (
    echo [ERROR] Host port %%P is already in use.
    echo         Stop the conflicting service before starting eaip-spike.
    echo         A local PostgreSQL on 5432 or Redis on 6379 is a common cause.
    echo         Set EAIP_DEV_VALKEY_PORT in deploy\docker\.env to remap Valkey.
    exit /b 1
  )
)
:ports_ok

echo [INFO] Starting eaip-spike ...
%DC_SPIKE% up -d --remove-orphans
if errorlevel 1 (
  echo [ERROR] docker compose up failed.
  exit /b 1
)

echo [INFO] Waiting for docling-serve on http://localhost:5001/health
echo [INFO] First run downloads models and can take several minutes.
for /l %%I in (1,1,60) do (
  curl.exe -fsS --max-time 5 "http://localhost:5001/health" >nul 2>nul
  if not errorlevel 1 goto :docling_ready
  set /p "=." <nul
  timeout /t 10 /nobreak >nul
)
echo.
echo [WARN] docling-serve did not become ready within 10 minutes.
echo        Inspect logs with: scripts\windows\logs.bat --spike docling-serve
exit /b 1

:docling_ready
echo.
echo [OK] docling-serve is ready.

:benchmark
call :run_benchmark
exit /b %ERRORLEVEL%


:run_benchmark
call "%EAIP_LIB%" locate_venv
if errorlevel 1 (
  where python >nul 2>nul
  if errorlevel 1 (
    echo [ERROR] Python not found. Run setup.bat or install Python 3.12+.
    exit /b 1
  )
  set "PYTHON_RUN=python"
) else (
  set "PYTHON_RUN=%PYTHON_EXE%"
)
if not defined DOCLING_BASE_URL set "DOCLING_BASE_URL=http://localhost:5001"
echo [INFO] Running SPIKE-01 benchmark against %DOCLING_BASE_URL% ...
pushd "%EAIP_ROOT%"
"%PYTHON_RUN%" scripts\spike_benchmark.py
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%


:confirm_wipe
set "CONFIRM="
set /p "CONFIRM=Type WIPE to delete the spike volumes: "
if /i not "%CONFIRM%"=="WIPE" exit /b 1
exit /b 0


:usage
echo.
echo Usage: spike.bat [up^|down^|bench^|status] [--wipe]
echo.
echo   (no action)   Start the spike stack, wait for docling, run the benchmark.
echo   up            Start the spike stack and wait for docling-serve.
echo   bench         Run scripts\spike_benchmark.py only.
echo   status        Show eaip-spike containers.
echo   down          Stop the spike stack.
echo   --wipe        With down: also delete spike volumes, after confirmation.
echo.
echo The spike stack publishes PostgreSQL 5432, Valkey 6379 (or EAIP_DEV_VALKEY_PORT),
echo SeaweedFS 8333 and docling-serve 5001 on the host.
exit /b 0
