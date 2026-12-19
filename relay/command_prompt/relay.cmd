@echo off
setlocal
set "SCRIPT_PATH=%~dp0relay.ps1"
if not exist "%SCRIPT_PATH%" (
 echo Tidak dapat menemukan relay.ps1.
 exit /b 2
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_PATH%" %*
exit /b %ERRORLEVEL%
