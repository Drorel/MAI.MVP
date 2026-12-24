@echo off
rem Opens a new Claude conversation in this folder, with a first question to send or replace.
setlocal
set "HELP=%~dp0."
if not exist "%~dp0AGENTS.md" goto notextracted
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0open-help.ps1" -Folder "%HELP%" %*
if errorlevel 1 goto failed
exit /b 0

:notextracted
echo Extract the whole zip file first: right-click it and choose Extract All.
echo Then run this file from the extracted folder.
echo.
pause
exit /b 1

:failed
echo.
echo Claude could not be opened from here. Open the Claude app yourself, start a new
echo conversation in the Code tab, and choose this folder:
echo "%~dp0"
echo.
pause
exit /b 1
