@echo off
setlocal EnableExtensions
pushd "%~dp0" || exit /b 1
title MotionLab Camera Studio - Windows EXE Build

call "%~dp0setup.bat" --no-pause || goto :failed
set "VENV_PY=.venv\Scripts\python.exe"
"%VENV_PY%" -m pip install -r requirements-build.txt || goto :failed
"%VENV_PY%" -m PyInstaller --clean --noconfirm --distpath release --workpath build\pyinstaller packaging\motionlab.spec || goto :failed
if not exist "release\MotionLab\MotionLab Camera Studio.exe" goto :failed
start "" /wait "%CD%\release\MotionLab\MotionLab Camera Studio.exe" --check
if errorlevel 1 goto :failed
copy /y README.md "release\MotionLab\README.md" >nul || goto :failed
copy /y run.md "release\MotionLab\run.md" >nul || goto :failed
echo.
echo Built release\MotionLab\MotionLab Camera Studio.exe
echo Distribute the entire release\MotionLab folder, including _internal.
if /I not "%~1"=="--no-pause" pause
popd
exit /b 0

:failed
echo MotionLab packaging did not complete. See the error above and run.md.
if /I not "%~1"=="--no-pause" pause
popd
exit /b 1