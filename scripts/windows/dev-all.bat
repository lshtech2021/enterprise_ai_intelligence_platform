@echo off
rem ============================================================================
rem  EAIP dev all - start dev infrastructure, then API and Web in new windows.
rem
rem  Usage: dev-all.bat [--no-infra] [--minimal]
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

set "START_INFRA=1"
set "INFRA_ARGS="
for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
  if /i "%%~A"=="--no-infra" set "START_INFRA=0"
  if /i "%%~A"=="--minimal" set "INFRA_ARGS=--minimal"
)

call "%EAIP_LIB%" title "EAIP local dev - API and Web"
if "%START_INFRA%"=="1" (
  call "%~dp0dev-infra.bat" %INFRA_ARGS%
  if errorlevel 1 (
    echo [ERROR] Dev infrastructure failed; not starting API and Web.
    echo         Fix the error above or rerun with --no-infra.
    exit /b 1
  )
) else (
  echo [SKIP] Dev infrastructure (--no-infra)
)

echo [INFO] Starting API and Web in separate windows ...
start "EAIP API" "%ComSpec%" /k ""%~dp0dev-api.bat""
start "EAIP Web" "%ComSpec%" /k ""%~dp0dev-web.bat""
echo [OK] Windows started. Keep this window for reference or close it.
echo      Web: http://localhost:%EAIP_WEB_PORT%
echo      API: http://localhost:%EAIP_API_PORT%
exit /b 0


:usage
echo.
echo Usage: dev-all.bat [options]
echo.
echo   --no-infra   Do not start Docker infrastructure first.
echo   --minimal    Start only the minimal dev infrastructure subset.
echo.
echo Opens dev-api.bat and dev-web.bat in separate console windows.
exit /b 0
