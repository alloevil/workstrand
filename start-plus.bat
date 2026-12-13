@echo off
setlocal
cd /d "%~dp0"
set "SERVER=fastapi"
set "AGENT_RUNTIME=microsoft"
set "PY=.venv-plus\Scripts\python.exe"
if not exist "%PY%" (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv .venv-plus
  ) else (
    py -3.12 -m venv .venv-plus
  )
)
if not exist "%PY%" goto fail
if not exist "wheels\windows.lock" goto offline
"%PY%" -c "import sys,platform;assert sys.version_info[:2]==(3,12) and platform.machine().lower() in ('amd64','x86_64') and sys.maxsize>2**32" || goto fail
"%PY%" -m pip install --disable-pip-version-check --no-index --find-links=wheels --require-hashes -r windows.lock || goto fail
:offline
"%PY%" -m pip check || goto fail
"%PY%" -c "import enhanced, agent_framework_openai, mcp, pypdf, docx, openpyxl" || goto fail
"%PY%" configure.py --zh
if errorlevel 1 goto fail
exit /b 0
:fail
echo Install CPython 3.12 x64 and extract the offline wheels folder next to this script.
echo The standard edition is available via settings.bat.
pause
exit /b 1
