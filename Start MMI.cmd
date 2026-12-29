@echo off
rem Double-click to start Monarch Market Intelligence (MMI) on Windows.
title MMI
cd /d "%~dp0"
set PYTHONUTF8=1
set "UV=uv"
where uv >nul 2>nul
if not errorlevel 1 goto ready
set "UV=%CD%\.tools\uv.exe"
if exist "%UV%" goto ready
echo   Getting uv, the tool that sets up MMI. It goes into this folder only.
set "UV_UNMANAGED_INSTALL=%CD%\.tools"
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/0.13.5/install.ps1 | iex" >nul
if not exist "%UV%" (
  echo   uv could not be set up. Check your internet connection and try again.
  goto failed
)
:ready
echo   Setting up. The first time downloads about 130 MB, so it can take a few minutes.
cd backend
"%UV%" sync --locked --no-dev
if errorlevel 1 (
  echo   MMI could not be set up. Check your internet connection and try again.
  goto failed
)
"%UV%" run --no-sync python launch.py %*
if errorlevel 1 goto failed
rem Time to read where the icon is. MMI does not need this window any more.
if "%~1"=="" timeout /t 20 >nul 2>nul
exit /b 0
:failed
echo.
if not "%~1"=="--check" pause
exit /b 1
