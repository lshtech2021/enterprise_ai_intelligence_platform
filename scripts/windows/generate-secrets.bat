@echo off
rem ============================================================================
rem  EAIP generate-secrets - write new deploy\docker\.env secrets.
rem
rem  Usage:
rem      generate-secrets.bat [-SyncConfigs] [-DryRun] [-Yes] [-Help]
rem
rem  The implementation is generate-secrets.ps1 next to this file.
rem  Both --DryRun and -DryRun style options are accepted.
rem ============================================================================
setlocal EnableExtensions EnableDelayedExpansion

set "SCRIPT_DIR=%~dp0"
set "PS_ARGS="
for %%A in (%*) do (
  set "ARG=%%~A"
  set "PROBE=!ARG!"
  if "!PROBE:~0,2!"=="--" set "PROBE=!PROBE:~2!"
  set "PROBE=!PROBE:-=!"
  set "MAPPED="
  if /i "!PROBE!"=="syncconfigs" (
    set "PS_ARGS=!PS_ARGS! -SyncConfigs"
    set "MAPPED=1"
  )
  if /i "!PROBE!"=="dryrun" (
    set "PS_ARGS=!PS_ARGS! -DryRun"
    set "MAPPED=1"
  )
  if /i "!PROBE!"=="yes" (
    set "PS_ARGS=!PS_ARGS! -Yes"
    set "MAPPED=1"
  )
  if /i "!PROBE!"=="help" (
    set "PS_ARGS=!PS_ARGS! -Help"
    set "MAPPED=1"
  )
  if /i "!PROBE!"=="h" (
    set "PS_ARGS=!PS_ARGS! -Help"
    set "MAPPED=1"
  )
  if not defined MAPPED set "PS_ARGS=!PS_ARGS! !ARG!"
)

where pwsh.exe >nul 2>nul
if errorlevel 1 goto :use_windows_powershell
pwsh.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%generate-secrets.ps1" !PS_ARGS!
goto :done

:use_windows_powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%generate-secrets.ps1" !PS_ARGS!

:done
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo [ERROR] Secret generation failed with exit code %RC%.
  exit /b %RC%
)
exit /b 0
