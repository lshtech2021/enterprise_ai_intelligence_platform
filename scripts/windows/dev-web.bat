@echo off
rem ============================================================================
rem  EAIP Web - run the Next.js UI on the host with hot reload.
rem
rem  Port override:  set EAIP_WEB_PORT=3001  (before running this script)
rem  Note: the API CORS allow-list is http://localhost:3000, so non-default
rem        ports need a matching API change for browser requests.
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
)

call "%EAIP_LIB%" title "EAIP Web - local dev"
where node >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Node.js was not found. Install Node.js 20+ and reopen this terminal.
  exit /b 1
)
if not exist "%WEB_DIR%\node_modules" (
  echo [ERROR] apps\web\node_modules is missing.
  echo         Run scripts\windows\setup.bat first.
  exit /b 1
)
if not exist "%WEB_DIR%\.env.local" if exist "%WEB_DIR%\.env.example" (
  copy /y "%WEB_DIR%\.env.example" "%WEB_DIR%\.env.local" >nul
  echo [INFO] Created apps\web\.env.local from .env.example.
)

pushd "%WEB_DIR%"
echo Web: http://localhost:%EAIP_WEB_PORT%
echo Press Ctrl+C to stop.
echo.
call npm run dev -- -p %EAIP_WEB_PORT% %*
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
  echo.
  echo [ERROR] next dev exited with code %RC%.
  pause
)
exit /b %RC%


:usage
echo.
echo Usage: dev-web.bat [next-dev-options]
echo.
echo Runs `npm run dev -- -p %%EAIP_WEB_PORT%%` in apps\web (default port 3000).
echo Extra options are passed to `next dev`.
exit /b 0
