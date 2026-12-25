@echo off
rem Double-click to start. Runs the project from the folder above this one, using uv.
setlocal
title Cookie Clicker Automation
set "PYTHONUTF8=1"
rem A uv that was only just installed isn't on the PATH until the next sign-in.
set "PATH=%PATH%;%USERPROFILE%\.local\bin;%LOCALAPPDATA%\Microsoft\WinGet\Links"

pushd "%~dp0.."
if errorlevel 1 goto nofolder
if not exist pyproject.toml goto nofolder
where uv >nul 2>nul
if errorlevel 1 goto nouv

echo Starting. The first time takes a few minutes, because uv fetches the parts it needs.
uv run --frozen --no-dev cookie-clicker-automation-v1 %*
if errorlevel 1 goto failed
popd
exit /b 0

:nouv
echo.
echo This needs uv, a free tool that runs Python programs. It isn't installed yet.
echo.
echo   1. Open Terminal or PowerShell from the Start menu.
echo   2. Type this and press Enter:   winget install --id=astral-sh.uv -e
echo   3. Double-click this file again.
echo.
echo Other ways to get it: https://docs.astral.sh/uv/getting-started/installation/
goto wait

:nofolder
echo.
echo Can't find the project. Keep this file in its launchers folder.
echo If you opened it inside a zip file, extract the whole zip first.
goto wait

:failed
echo.
echo It stopped with a problem. The lines above say what went wrong.

:wait
echo.
pause
exit /b 1
