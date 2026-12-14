@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
py -3 -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 (
  py -3 -B -X utf8 -m vault_relay.menu
  goto done
)
python -c "import sys; sys.exit(sys.version_info < (3,11))" >nul 2>&1
if errorlevel 1 (
  echo Установите Python 3.11 или новее с python.org и запустите Start.cmd ещё раз.
  pause
  exit /b 1
)
python -B -X utf8 -m vault_relay.menu
:done
if errorlevel 1 pause
