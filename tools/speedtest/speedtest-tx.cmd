@echo off
setlocal
set "SCRIPT_PATH=%~dp0transmitter\tx.py"
if not exist "%SCRIPT_PATH%" set "SCRIPT_PATH=%CD%\tools\speedtest\transmitter\tx.py"
if not exist "%SCRIPT_PATH%" set "SCRIPT_PATH=%CD%\transmitter\tx.py"
if not exist "%SCRIPT_PATH%" (
 echo Tidak dapat menemukan transmitter\tx.py.
 exit /b 2
)
py "%SCRIPT_PATH%" %*
exit /b %ERRORLEVEL%
