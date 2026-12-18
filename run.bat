@echo off
setlocal EnableExtensions
pushd "%~dp0" || exit /b 1
title MotionLab Camera Studio

set "VENV_PY=.venv\Scripts\python.exe"
if not exist "%VENV_PY%" goto :no_venv
"%VENV_PY%" -c "import struct,sys; assert sys.version_info[:2] in ((3,10),(3,11),(3,12)) and struct.calcsize('P') == 8" >nul 2>&1
if errorlevel 1 goto :bad_venv

"%VENV_PY%" -m desktop %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" goto :app_failed
popd
exit /b 0

:no_venv
py -3.11 --version >nul 2>&1
if not errorlevel 1 goto :setup_required
python --version >nul 2>&1
if not errorlevel 1 goto :setup_required
echo Python was not found. Install 64-bit Python 3.11, then double-click setup.bat.
goto :setup_failed

:setup_required
echo MotionLab needs a virtual environment. Double-click setup.bat once, then run.bat again.
goto :setup_failed

:bad_venv
echo The Python in .venv cannot run or is unsupported. Recreate the environment with setup.bat and 64-bit Python 3.11. See run.md.

:setup_failed
set "RESULT=1"
goto :pause_and_exit

:app_failed
echo MotionLab exited with error %RESULT%. Run run_dev.bat and check logs\motionlab.log or see run.md.

:pause_and_exit
pause
popd
exit /b %RESULT%