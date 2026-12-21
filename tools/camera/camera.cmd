@echo off
setlocal
set "SCRIPT_PATH=%~dp0camera.py"
if not exist "%SCRIPT_PATH%" (
 echo Cannot find camera.py.
 exit /b 2
)
where py >nul 2>nul
if errorlevel 1 goto try_python
py -3 "%SCRIPT_PATH%" %*
exit /b %ERRORLEVEL%
:try_python
where python >nul 2>nul
if errorlevel 1 goto missing_python
python "%SCRIPT_PATH%" %*
exit /b %ERRORLEVEL%
:missing_python
echo Python 3.10 or newer was not found in PATH.
exit /b 2
