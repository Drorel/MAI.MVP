@echo off
rem Installs MAI, or updates it, and opens the MAI window.
rem It runs on the Python inside this package: the computer needs no Python of its own (D-OWN-49).
setlocal
set "SETUP=%~dp0MAI\product\setup\mai_setup.py"
set "PY=%~dp0MAI\python\python.exe"
if not exist "%SETUP%" goto notextracted
if not exist "%PY%" goto notextracted
"%PY%" -I "%SETUP%" install %*
set "CODE=%ERRORLEVEL%"
echo.
pause
exit /b %CODE%

:notextracted
echo The MAI folder is missing next to this file, or part of it.
echo Extract the whole zip file first: right-click it and choose Extract All.
echo Then run Install-MAI.cmd from the extracted folder.
echo.
pause
exit /b 1
