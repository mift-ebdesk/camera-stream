@echo off
setlocal
set "ARGS="
:loop
if "%~1"=="" goto run
set "ARG=%~1"
if /i "%ARG:~0,2%"=="--" set "ARG=-%ARG:~2%"
set "ARGS=%ARGS% "%ARG%""
shift
goto loop
:run
set "SCRIPT_PATH=%~dp0udp-test.ps1"
if not exist "%SCRIPT_PATH%" if exist "%CD%\udp-test.ps1" set "SCRIPT_PATH=%CD%\udp-test.ps1"
if not exist "%SCRIPT_PATH%" if exist "%CD%\tools\udp-test.ps1" set "SCRIPT_PATH=%CD%\tools\udp-test.ps1"
if not exist "%SCRIPT_PATH%" (
 echo Tidak dapat menemukan udp-test.ps1.
 exit /b 2
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_PATH%" %ARGS%
exit /b %ERRORLEVEL%
