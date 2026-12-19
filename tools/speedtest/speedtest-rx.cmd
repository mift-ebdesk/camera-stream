@echo off
setlocal
set "SCRIPT_PATH=%~dp0receiver\rx.py"
if not exist "%SCRIPT_PATH%" set "SCRIPT_PATH=%CD%\tools\speedtest\receiver\rx.py"
if not exist "%SCRIPT_PATH%" set "SCRIPT_PATH=%CD%\receiver\rx.py"
if not exist "%SCRIPT_PATH%" (
 echo Tidak dapat menemukan receiver\rx.py.
 exit /b 2
)
py "%SCRIPT_PATH%" %*
exit /b %ERRORLEVEL%
