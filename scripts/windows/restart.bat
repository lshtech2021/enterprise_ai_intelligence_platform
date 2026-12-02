@echo off
rem ============================================================================
rem  EAIP restart - restart all services or one service in a compose stack.
rem
rem  Usage: restart.bat [--spike] [service]
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "STACK=full"
set "SERVICE="
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--spike" set "STACK=spike"
  if /i not "%%~A"=="--spike" if /i not "%%~A"=="--help" if /i not "%%~A"=="-h" set "SERVICE=%%~A"
)

call "%EAIP_LIB%" title "EAIP restart"
call "%EAIP_LIB%" require_docker
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" ensure_env_file
if errorlevel 1 exit /b 1

set "DC=%DC_FULL%"
if /i "%STACK%"=="spike" set "DC=%DC_SPIKE%"

if /i "%STACK%"=="spike" (
  call "%EAIP_LIB%" any_spike_containers
) else (
  call "%EAIP_LIB%" any_full_containers
)
if errorlevel 1 (
  echo [ERROR] No %STACK% containers exist yet.
  echo         Deploy first with deploy.bat or start the spike with spike.bat up.
  exit /b 1
)

if "%SERVICE%"=="" (
  echo [INFO] Restarting all services in the %STACK% stack ...
  %DC% restart
) else (
  echo [INFO] Restarting %SERVICE% in the %STACK% stack ...
  %DC% restart %SERVICE%
)
if errorlevel 1 (
  echo [ERROR] Restart failed. Is the stack deployed? Run deploy.bat or spike.bat up.
  exit /b 1
)
echo [OK] Restart requested.
if /i "%STACK%"=="full" echo Run scripts\windows\healthcheck.bat to verify readiness.
exit /b 0


:usage
echo.
echo Usage: restart.bat [--spike] [service]
echo.
echo   --spike    Operate on the spike stack instead of eaip-stack.
echo   service    Compose service name, e.g. eaip-api, postgres, superset,
echo              temporal, eaip-temporal-worker.
echo.
echo Examples:
echo   restart.bat
echo   restart.bat eaip-api
echo   restart.bat eaip-temporal-worker
echo   restart.bat --spike docling-serve
exit /b 0
