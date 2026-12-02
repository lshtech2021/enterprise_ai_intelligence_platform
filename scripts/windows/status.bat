@echo off
rem ============================================================================
rem  EAIP status - human-readable overview of containers and endpoints.
rem  This script always exits 0; use healthcheck.bat for pass/fail checks.
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
)

call "%EAIP_LIB%" title "EAIP status"
call "%EAIP_LIB%" load_db_env

where docker >nul 2>nul
if errorlevel 1 (
  echo [INFO] Docker CLI not found; showing HTTP probes only.
  goto :http_probes
)
docker info --format "{{.ServerVersion}}" >nul 2>nul
if errorlevel 1 (
  echo [INFO] Docker daemon is not reachable; showing HTTP probes only.
  goto :http_probes
)

call "%EAIP_LIB%" ensure_env_file
echo Docker Compose projects:
docker compose ls --filter name=eaip
echo.
echo eaip-stack containers:
%DC_FULL% ps
echo.
echo eaip-spike containers:
%DC_SPIKE% ps

:http_probes
echo.
echo HTTP endpoints:
call :probe "API        " "http://localhost:%EAIP_API_PORT%/health"
call :probe "API docs   " "http://localhost:%EAIP_API_PORT%/docs"
call :probe "Web        " "http://localhost:%EAIP_WEB_PORT%/"
call :probe "Keycloak   " "http://localhost:8080/realms/eaip/.well-known/openid-configuration"
call :probe "Superset   " "http://localhost:8088/health"
call :probe "Docling    " "http://localhost:5001/health"
call :probe "Temporal UI" "http://localhost:8233/"
call :probe "Edge       " "http://localhost:8085/"

echo.
echo Host-published ports (dev-infra / spike; Temporal UI also on full stack):
call :port_state "PostgreSQL" 5432
call :port_state "Valkey    " %VALKEY_HOST_PORT%
call :port_state "SeaweedFS " 8333
call :port_state "Temporal  " 7233
call :port_state "TemporalUI" 8233

echo.
echo Use healthcheck.bat for an exit-code based probe.
exit /b 0


rem ============================================================================
rem  Helpers
rem ============================================================================

:probe
call "%EAIP_LIB%" http_code "%~2"
if "%_code%"=="000" (
  echo   [DOWN] %~1 %~2
  exit /b 0
)
echo   [ OK ] %~1 HTTP %_code%
exit /b 0

:port_state
netstat -ano | findstr ":%~2 " | findstr /i "LISTENING" >nul
if errorlevel 1 (
  echo   [DOWN] %~1 localhost:%~2
) else (
  echo   [ OK ] %~1 localhost:%~2
)
exit /b 0


:usage
echo.
echo Usage: status.bat
echo.
echo Shows compose projects, container state and HTTP/port probes.
echo Never fails; use healthcheck.bat for automation.
exit /b 0
