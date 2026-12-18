@echo off
setlocal EnableExtensions
pushd "%~dp0" || exit /b 1
title MotionLab Camera Studio - Setup

where npm.cmd >nul 2>&1 || goto :no_node
set "VENV_PY=.venv\Scripts\python.exe"
if exist "%VENV_PY%" goto :check_venv

echo Creating the MotionLab virtual environment...
py -3.11 -c "import struct; assert struct.calcsize('P') == 8" >nul 2>&1
if not errorlevel 1 goto :make_with_py
python -c "import struct,sys; assert sys.version_info[:2] in ((3,10),(3,11),(3,12)) and struct.calcsize('P') == 8" >nul 2>&1
if errorlevel 1 goto :no_python
python -m venv .venv || goto :failed
goto :check_venv

:make_with_py
py -3.11 -m venv .venv || goto :failed

:check_venv
"%VENV_PY%" -c "import struct,sys; assert sys.version_info[:2] in ((3,10),(3,11),(3,12)) and struct.calcsize('P') == 8" >nul 2>&1
if errorlevel 1 goto :bad_venv
"%VENV_PY%" -m pip install -r requirements.txt || goto :failed
"%VENV_PY%" -m scripts.setup_models || goto :failed
call npm ci || goto :failed
call npm run build || goto :failed
"%VENV_PY%" -m desktop --check || goto :failed
echo.
echo Setup complete. Double-click run.bat to open MotionLab.
if /I not "%~1"=="--no-pause" pause
popd
exit /b 0

:no_node
echo Node.js and npm are needed for source setup. Install Node.js 22.12 or newer, then reopen setup.bat.
goto :failed
:no_python
echo Install 64-bit Python 3.11 with the Windows Python launcher or enable Python on PATH.
goto :failed
:bad_venv
echo The .venv environment is broken or uses an unsupported Python. Remove .venv and retry with 64-bit Python 3.11.

:failed
echo MotionLab setup did not complete. See the error above and run.md.
if /I not "%~1"=="--no-pause" pause
popd
exit /b 1