@echo off
setlocal
set "SCRIPT_PATH=%~dp0..\rx.py"
if not exist "%SCRIPT_PATH%" (
 echo Tidak dapat menemukan rx.py.
 exit /b 2
)
py "%SCRIPT_PATH%" %*
exit /b %ERRORLEVEL%
