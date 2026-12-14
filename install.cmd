@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
set "runner=py -3"
py -3 -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto run
set "runner=python"
python -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto run
echo Python 3.11+ required. https://www.python.org/downloads/
pause
exit /b 1
:run
(
  %runner% -I -B -X utf8 "%~dp0install.py" %*
  if errorlevel 1 (
    pause
    exit /b 1
  )
  if "%~1"=="" pause
  exit /b 0
)
