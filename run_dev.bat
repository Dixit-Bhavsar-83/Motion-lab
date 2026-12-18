@echo off
setlocal EnableExtensions
call "%~dp0run.bat" --diagnostics %*
exit /b %ERRORLEVEL%