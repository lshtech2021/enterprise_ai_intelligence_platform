@echo off
rem ============================================================================
rem  EAIP healthcheck - pass/fail probe suitable for scripts and monitoring.
rem
rem  Exit code 0 = all expected checks passed, 1 = at least one failure.
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
)

call "%EAIP_LIB%" title "EAIP health check"
call "%EAIP_LIB%" ensure_env_file
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" load_db_env

set "FULL_UP=0"
set "SPIKE_UP=0"
where docker >nul 2>nul
if errorlevel 1 goto :state_done
docker info --format "{{.ServerVersion}}" >nul 2>nul
if errorlevel 1 goto :state_done
call "%EAIP_LIB%" any_full_containers
if not errorlevel 1 set "FULL_UP=1"
call "%EAIP_LIB%" any_spike_containers
if not errorlevel 1 set "SPIKE_UP=1"

:state_done
set "ANY_RUNNING=0"
if "%FULL_UP%"=="1" set "ANY_RUNNING=1"
if "%SPIKE_UP%"=="1" set "ANY_RUNNING=1"
call "%EAIP_LIB%" http_code "http://localhost:%EAIP_API_PORT%/health"
if not "%_code%"=="000" set "ANY_RUNNING=1"
call "%EAIP_LIB%" http_code "http://localhost:%EAIP_WEB_PORT%/"
if not "%_code%"=="000" set "ANY_RUNNING=1"

if "%FULL_UP%"=="1" echo [INFO] eaip-stack containers detected.
if "%SPIKE_UP%"=="1" echo [INFO] eaip-spike containers detected.
if "%FULL_UP%%SPIKE_UP%"=="00" echo [INFO] No Docker stack detected; probing host ports.
echo.

set "FAILED="
call :check_api
if errorlevel 1 set "FAILED=1"
call :check_web
if errorlevel 1 set "FAILED=1"
call :check_keycloak
if errorlevel 1 set "FAILED=1"
call :check_superset
if errorlevel 1 set "FAILED=1"
call :check_docling
if errorlevel 1 set "FAILED=1"
call :check_temporal
if errorlevel 1 set "FAILED=1"
call :check_dependencies
if errorlevel 1 set "FAILED=1"

echo.
if defined FAILED (
  echo [FAILED] One or more EAIP checks failed.
  exit /b 1
)
if "%ANY_RUNNING%"=="0" (
  echo [FAILED] No EAIP services detected.
  echo          Start the stack with deploy.bat or dev-all.bat.
  exit /b 1
)
echo [OK] All expected EAIP checks passed.
exit /b 0


rem ============================================================================
rem  Individual checks
rem ============================================================================

:check_api
call "%EAIP_LIB%" full_service_running eaip-api
if errorlevel 1 goto :check_api_local
call :strict_http "API" "http://localhost:%EAIP_API_PORT%/health"
exit /b %ERRORLEVEL%

:check_api_local
call "%EAIP_LIB%" http_code "http://localhost:%EAIP_API_PORT%/health"
if "%_code%"=="200" goto :check_api_ok
if "%FULL_UP%"=="1" (
  echo [FAIL] eaip-stack is up but eaip-api is not running or not healthy.
  exit /b 1
)
echo [WARN] API is not running at http://localhost:%EAIP_API_PORT%/health
exit /b 0
:check_api_ok
echo [OK]   API HTTP 200
exit /b 0

:check_web
call "%EAIP_LIB%" full_service_running eaip-web
if errorlevel 1 goto :check_web_local
call :any_http "Web" "http://localhost:%EAIP_WEB_PORT%/"
exit /b %ERRORLEVEL%

:check_web_local
call "%EAIP_LIB%" http_code "http://localhost:%EAIP_WEB_PORT%/"
if not "%_code%"=="000" (
  echo [OK]   Web reachable with HTTP %_code%
  exit /b 0
)
if "%FULL_UP%"=="1" (
  echo [FAIL] eaip-stack is up but eaip-web is not running.
  exit /b 1
)
echo [WARN] Web is not running at http://localhost:%EAIP_WEB_PORT%/
exit /b 0

:check_keycloak
call "%EAIP_LIB%" full_service_running keycloak
if errorlevel 1 (
  echo [SKIP] Keycloak container is not running.
  exit /b 0
)
call :strict_http "Keycloak" "http://localhost:8080/realms/eaip/.well-known/openid-configuration"
exit /b %ERRORLEVEL%

:check_superset
call "%EAIP_LIB%" full_service_running superset
if errorlevel 1 (
  echo [SKIP] Superset container is not running.
  exit /b 0
)
call :strict_http "Superset" "http://localhost:8088/health"
exit /b %ERRORLEVEL%

:check_docling
rem Prefer /ready (models + RQ worker). Fall back to /health for older images.
call "%EAIP_LIB%" http_code "http://localhost:5001/ready"
if "%_code%"=="000" goto :check_docling_down
if "%_code%"=="404" goto :check_docling_health
if "%_code%"=="200" (
  echo [OK]   Docling ready HTTP 200
  exit /b 0
)
echo [FAIL] Docling not ready HTTP %_code% at http://localhost:5001/ready
echo        Ensure docling-serve AND docling-worker are running ^(RQ engine^).
exit /b 1
:check_docling_health
call "%EAIP_LIB%" http_code "http://localhost:5001/health"
if "%_code%"=="200" (
  echo [OK]   Docling health HTTP 200 ^(no /ready endpoint^)
  exit /b 0
)
if "%_code%"=="000" goto :check_docling_down
echo [FAIL] Docling returned HTTP %_code% at http://localhost:5001/health
exit /b 1
:check_docling_down
if "%SPIKE_UP%"=="1" (
  echo [FAIL] eaip-spike is up but docling-serve port 5001 is not reachable.
  exit /b 1
)
echo [SKIP] Docling is not exposed on localhost:5001.
exit /b 0

:check_temporal
call "%EAIP_LIB%" full_service_running temporal
if errorlevel 1 (
  echo [SKIP] Temporal server container is not running.
  goto :check_temporal_ui
)
echo [OK]   Temporal server container is running.
call "%EAIP_LIB%" full_service_running eaip-temporal-worker
if errorlevel 1 (
  echo [FAIL] temporal is up but eaip-temporal-worker is not running.
  exit /b 1
)
echo [OK]   eaip-temporal-worker container is running.
:check_temporal_ui
call "%EAIP_LIB%" full_service_running temporal-ui
if errorlevel 1 (
  echo [SKIP] Temporal UI container is not running.
  exit /b 0
)
call :any_http "Temporal UI" "http://localhost:8233/"
exit /b %ERRORLEVEL%

:check_dependencies
if "%FULL_UP%%SPIKE_UP%"=="00" (
  echo [SKIP] No Docker stack detected for dependency checks.
  exit /b 0
)
set "DC=%DC_FULL%"
if "%FULL_UP%"=="0" set "DC=%DC_SPIKE%"

%DC% exec -T postgres pg_isready -h 127.0.0.1 -U "%PG_ROOT_USER%" -d eaip_core >nul 2>nul
if errorlevel 1 (
  echo [FAIL] PostgreSQL is not accepting connections.
  exit /b 1
)
echo [OK]   PostgreSQL is accepting connections.

%DC% exec -T valkey valkey-cli -a "%VALKEY_PASSWORD%" ping 2>nul | findstr /i "PONG" >nul
if errorlevel 1 (
  echo [FAIL] Valkey did not answer PING.
  exit /b 1
)
echo [OK]   Valkey answered PING.
exit /b 0


rem ============================================================================
rem  Shared helpers
rem ============================================================================

:strict_http
call "%EAIP_LIB%" http_code "%~2"
if "%_code%"=="200" (
  echo [OK]   %~1 HTTP 200
  exit /b 0
)
echo [FAIL] %~1 returned HTTP %_code% at %~2
exit /b 1

:any_http
call "%EAIP_LIB%" http_code "%~2"
if "%_code%"=="000" (
  echo [FAIL] %~1 is not reachable at %~2
  exit /b 1
)
echo [OK]   %~1 reachable with HTTP %_code%
exit /b 0


:usage
echo.
echo Usage: healthcheck.bat
echo.
echo Probes the services expected for whichever stack is running and exits:
echo   0  all expected checks passed
echo   1  at least one check failed, or no EAIP services were detected
exit /b 0
