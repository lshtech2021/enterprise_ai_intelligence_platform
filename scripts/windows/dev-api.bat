@echo off
rem ============================================================================
rem  EAIP API - run the FastAPI control plane on the host with hot reload.
rem
rem  Settings are read from the repository-root .env (see .env.example).
rem  Port override:  set EAIP_API_PORT=8001  (before running this script)
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
)

call "%EAIP_LIB%" title "EAIP API - local dev"
call "%EAIP_LIB%" find_venv_python
if errorlevel 1 exit /b 1
call "%EAIP_LIB%" ensure_root_env_file

pushd "%EAIP_ROOT%"
echo API:  http://localhost:%EAIP_API_PORT%
echo Docs: http://localhost:%EAIP_API_PORT%/docs
echo Settings: %EAIP_ROOT%\.env
echo Press Ctrl+C to stop.
echo.
"%PYTHON_EXE%" -m uvicorn eaip_api.main:app --reload --host 0.0.0.0 --port %EAIP_API_PORT%
set "RC=%ERRORLEVEL%"
popd
if not "%RC%"=="0" (
  echo.
  echo [ERROR] uvicorn exited with code %RC%.
  pause
)
exit /b %RC%


:usage
echo.
echo Usage: dev-api.bat
echo.
echo Runs uvicorn with --reload on port %%EAIP_API_PORT%% (default 8000).
echo Requires scripts\windows\setup.bat and a repository-root .env.
echo.
echo To use non-default ports, set EAIP_API_PORT before running this script.
exit /b 0
