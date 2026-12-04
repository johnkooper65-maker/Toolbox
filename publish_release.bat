@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
rem ============================================================================
rem  Publishes dist\Toolbox Setup.exe (the full installer) as a GitHub release - together with the small
rem  "Toolbox Update from <version>.exe" and its .json file list when make_installer.bat made them - so installed
rem  copies of Toolbox can update themselves. Run it after make_installer.bat.
rem  One-time setup:  1) install the GitHub CLI (https://cli.github.com)  2) run:  gh auth login
rem                   3) put your repository ("owner/name") in UPDATE_REPO in toolbox_app\about.py
rem  Optional: write release notes in release_notes.txt next to this file (shown in the update window).
rem ============================================================================
if not exist "dist\Toolbox Setup.exe" goto nosetup
where gh >nul 2>nul
if errorlevel 1 goto nogh

set PY=py
%PY% --version >nul 2>nul || set PY=python
for /f "delims=" %%i in ('%PY% -c "from toolbox_app.about import VERSION; print(VERSION)"') do set VER=%%i
for /f "delims=" %%i in ('%PY% -c "from toolbox_app.about import UPDATE_REPO; print(UPDATE_REPO)"') do set REPO=%%i
if "%VER%"=="" goto novalues
if "%REPO%"=="" goto norepo

set ASSETS="dist\Toolbox Setup.exe"
for %%F in ("dist\Toolbox Update from *.exe" "dist\Toolbox Update from *.json") do (
  if exist "%%~F" set ASSETS=!ASSETS! "%%~F"
)

echo Publishing Toolbox v%VER% to %REPO% ...
if exist release_notes.txt (
  gh release create "v%VER%" %ASSETS% -R "%REPO%" --title "Toolbox v%VER%" --notes-file release_notes.txt
) else (
  gh release create "v%VER%" %ASSETS% -R "%REPO%" --title "Toolbox v%VER%" --notes "Toolbox v%VER%"
)
if errorlevel 1 goto failed
echo.
echo Done. Installed copies will offer this update the next time they start. The full installer and, when
echo make_installer.bat made one, the small update file were published together.
pause
exit /b 0

:nosetup
echo Build the installer first: run make_installer.bat
pause
exit /b 1

:nogh
echo The GitHub CLI ("gh") was not found. Install it from https://cli.github.com and run:  gh auth login
echo Or upload "dist\Toolbox Setup.exe" by hand: GitHub ^> your repository ^> Releases ^> Draft a new release,
echo tag it v%VER% (must match the version in toolbox_app\about.py) and attach the file.
pause
exit /b 1

:novalues
echo Couldn't read the version number from toolbox_app\about.py.
pause
exit /b 1

:norepo
echo Set UPDATE_REPO (for example "yourname/toolbox") in toolbox_app\about.py, then build the installer again.
pause
exit /b 1

:failed
echo.
echo Publishing failed. Scroll up to see the error (is the tag v%VER% already released? did you run gh auth login?).
pause
exit /b 1
