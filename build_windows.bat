@echo off
rem Finds Python and starts windows\build.py, which does all the work.
chcp 65001 >nul
cd /d "%~dp0"

if not exist "windows\build.py" (
  echo Unpack the whole archive first, then start this file again.
  echo Сначала распакуйте архив целиком, потом запустите этот файл ещё раз.
  pause
  exit /b 1
)

rem The Python manager must not install anything by itself
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PY="
if not defined PY (py -3.13 -c "pass" >nul 2>&1 && set "PY=py -3.13")
if not defined PY (py -3.12 -c "pass" >nul 2>&1 && set "PY=py -3.12")
if not defined PY (python -c "import sys; sys.exit(sys.version_info[:2] not in ((3, 12), (3, 13)))" >nul 2>&1 && set "PY=python")

if defined PY (
  %PY% windows\build.py
) else (
  type windows\no_python.txt
  type windows\no_python.txt >build-log.txt
  py --list >>build-log.txt 2>&1
  python --version >>build-log.txt 2>&1
)
echo.
pause
