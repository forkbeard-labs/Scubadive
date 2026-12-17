@echo off
setlocal
cd /d "%~dp0"
where.exe uv.exe >nul 2>&1
if not errorlevel 1 goto launch
echo Scubadive needs uv to install a local Python environment.
where.exe winget.exe >nul 2>&1
if errorlevel 1 goto missing
choice /m "Install uv with Windows Package Manager"
if "%errorlevel%"=="1" goto install
exit /b 1

:install
winget.exe install --exact --id astral-sh.uv --source winget
if errorlevel 1 goto missing
set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
where.exe uv.exe >nul 2>&1
if not errorlevel 1 goto launch
echo Close this window and run Start Scubadive again to refresh PATH.
pause
exit /b 1

:missing
echo Install uv from https://docs.astral.sh/uv/getting-started/installation/
echo Then open Start Scubadive again.
pause
exit /b 1

:launch
echo Preparing Scubadive. The first launch downloads Python and dependencies.
uv.exe sync --locked --inexact --no-dev --python 3.12
if errorlevel 1 goto failed
if not exist ".venv\Scripts\pythonw.exe" goto failed
set "MODE="
if /i "%~1"=="--ollama" set "MODE=--ollama"
start "Scubadive" ".venv\Scripts\pythonw.exe" -m scubadive %MODE%
exit /b 0

:failed
echo Setup failed. See the details above.
pause
exit /b 1
