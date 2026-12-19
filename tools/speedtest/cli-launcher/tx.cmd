@echo off
setlocal
set "SCRIPT_PATH=%~dp0..\tx.py"
if not exist "%SCRIPT_PATH%" (
 echo Tidak dapat menemukan tx.py.
 exit /b 2
)
py "%SCRIPT_PATH%" %*
exit /b %ERRORLEVEL%
