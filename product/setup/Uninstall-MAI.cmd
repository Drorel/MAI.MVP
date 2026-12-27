@echo off
rem Removes MAI from the projects the user chooses: one, several or all.
setlocal
set "SETUP=%~dp0MAI\product\setup\mai_setup.py"
set "PY=%~dp0MAI\python\python.exe"
if not exist "%SETUP%" goto notextracted
if not exist "%PY%" goto notextracted
"%PY%" -I "%SETUP%" uninstall %*
set "CODE=%ERRORLEVEL%"
echo.
pause
exit /b %CODE%

:notextracted
echo The MAI folder is missing next to this file, or part of it. Extract the whole zip file first.
echo.
pause
exit /b 1
