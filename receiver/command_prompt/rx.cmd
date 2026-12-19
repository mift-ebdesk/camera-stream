@echo off
setlocal
set "ARGS="
:loop
if "%~1"=="" goto run
set "ARG=%~1"
if /i "%ARG%"=="--fullscreen" (set "ARG=-Fullscreen") else if /i "%ARG%"=="--headless" (set "ARG=-Headless") else if /i "%ARG:~0,2%"=="--" set "ARG=-%ARG:~2%"
set "ARGS=%ARGS% "%ARG%""
shift
goto loop
:run
set "SCRIPT_PATH=%~dp0rx.ps1"
if not exist "%SCRIPT_PATH%" if exist "%CD%\rx.ps1" set "SCRIPT_PATH=%CD%\rx.ps1"
if not exist "%SCRIPT_PATH%" if exist "%CD%\receiver\command_prompt\rx.ps1" set "SCRIPT_PATH=%CD%\receiver\command_prompt\rx.ps1"
if not exist "%SCRIPT_PATH%" (
 echo Tidak dapat menemukan rx.ps1.
 exit /b 2
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_PATH%" %ARGS%
exit /b %ERRORLEVEL%
