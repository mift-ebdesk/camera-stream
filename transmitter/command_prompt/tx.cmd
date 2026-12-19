@echo off
setlocal
set "ARGS="
:loop
if "%~1"=="" goto run
set "ARG=%~1"
if /i "%ARG%"=="--dry-run" (set "ARG=-DryRun") else if /i "%ARG%"=="--broadcast-address" (set "ARG=-BroadcastAddress") else if /i "%ARG:~0,2%"=="--" set "ARG=-%ARG:~2%"
set "ARGS=%ARGS% "%ARG%""
shift
goto loop
:run
set "SCRIPT_PATH=%~dp0tx.ps1"
if not exist "%SCRIPT_PATH%" if exist "%CD%\tx.ps1" set "SCRIPT_PATH=%CD%\tx.ps1"
if not exist "%SCRIPT_PATH%" if exist "%CD%\transmitter\command_prompt\tx.ps1" set "SCRIPT_PATH=%CD%\transmitter\command_prompt\tx.ps1"
if not exist "%SCRIPT_PATH%" (
 echo Tidak dapat menemukan tx.ps1.
 exit /b 2
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_PATH%" %ARGS%
exit /b %ERRORLEVEL%
