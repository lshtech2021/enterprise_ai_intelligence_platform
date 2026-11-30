@echo off
rem ============================================================================
rem  EAIP dev shell - open an interactive cmd with the virtualenv activated.
rem  Mirrors the project's dev_env.bat: double-click to get a ready terminal.
rem ============================================================================
setlocal EnableExtensions
call "%~dp0_common.bat"

for %%A in (%*) do (
  if /i "%%~A"=="--help" goto :usage
  if /i "%%~A"=="-h" goto :usage
)

call "%EAIP_LIB%" title "EAIP dev shell"
call "%EAIP_LIB%" find_venv_python
if errorlevel 1 (
  pause
  exit /b 1
)

pushd "%EAIP_ROOT%"
call "%VENV_ACTIVATE%"
echo Virtualenv: %VIRTUAL_ENV%
echo Working directory: %CD%
echo.
echo Useful commands:
echo   uvicorn eaip_api.main:app --reload --port %EAIP_API_PORT%
echo   cd apps\web  then  npm run dev
echo   scripts\windows\status.bat
echo.
cmd /k
popd
exit /b 0


:usage
echo.
echo Usage: dev-shell.bat
echo.
echo Opens an interactive cmd in the repository root with .venv activated.
echo Run scripts\windows\setup.bat first.
exit /b 0
