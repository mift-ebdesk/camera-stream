@echo off
setlocal
set "SCRIPT_PATH=%~dp0rly.ps1"
if not exist "%SCRIPT_PATH%" (
 echo Tidak dapat menemukan rly.ps1.
 exit /b 2
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_PATH%" %*
exit /b %ERRORLEVEL%
