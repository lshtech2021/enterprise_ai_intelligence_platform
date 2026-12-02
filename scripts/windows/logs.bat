@echo off
rem ============================================================================
rem  EAIP logs - show or follow compose logs.
rem
rem  Usage: logs.bat [-f] [--spike] [service]
rem         set EAIP_LOG_TAIL=500 to change the default tail count.
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "FOLLOW="
set "STACK=full"
set "SERVICE="
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="-f" set "FOLLOW=--follow"
  if /i "%%~A"=="--follow" set "FOLLOW=--follow"
  if /i "%%~A"=="--spike" set "STACK=spike"
  if /i not "%%~A"=="-f" if /i not "%%~A"=="--follow" if /i not "%%~A"=="--spike" if /i not "%%~A"=="--help" if /i not "%%~A"=="-h" set "SERVICE=%%~A"
)

call "%EAIP_LIB%" title "EAIP logs"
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
  echo [WARN] No %STACK% containers exist yet.
  echo        Start them with deploy.bat or spike.bat.
  exit /b 1
)

if "%SERVICE%"=="" (
  echo [INFO] Showing last %EAIP_LOG_TAIL% lines for the %STACK% stack.
) else (
  echo [INFO] Showing last %EAIP_LOG_TAIL% lines for %SERVICE%.
)
%DC% logs --tail=%EAIP_LOG_TAIL% %FOLLOW% %SERVICE%
exit /b %ERRORLEVEL%


:usage
echo.
echo Usage: logs.bat [-f] [--spike] [service]
echo.
echo   -f, --follow   Stream new log lines until Ctrl+C.
echo   --spike        Read logs from the spike stack.
echo   service        Compose service name, e.g. eaip-api, postgres,
echo                  temporal, eaip-temporal-worker.
echo.
echo Tail length defaults to 200; override with: set EAIP_LOG_TAIL=500
exit /b 0
