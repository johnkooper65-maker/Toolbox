@echo off
setlocal
cd /d "%~dp0"
rem ============================================================================
rem  Makes the front page of the GitHub repository: a README with a description of Toolbox, what it can do and
rem  pictures of it, and (if you say yes) uploads it. Only for this folder: it is not part of an update.
rem  Needs Python 3.11+ with the libraries build.bat installs and, for the upload, the GitHub CLI + git (gh auth login).
rem ============================================================================
set PY=
for %%V in (3.14 3.13 3.12 3.11) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>nul && set PY=py -%%V
  )
)
if not defined PY (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)" >nul 2>nul && set PY=python
)
if not defined PY goto nopython
%PY% -c "import PIL, requests" >nul 2>nul
if errorlevel 1 goto nolibs
set REPO=
for /f "delims=" %%i in ('%PY% github_page\build_page.py --repo') do set REPO=%%i
if "%REPO%"=="" goto norepo

if exist "github_page\site" rmdir /s /q "github_page\site"
%PY% github_page\build_page.py "github_page\site"
if errorlevel 1 goto failed
echo.
echo The page is ready in github_page\site (open README.md to look at it).
echo.
choice /c YN /m "Upload it to https://github.com/%REPO% now (replaces the README there)"
if errorlevel 2 goto done

where gh >nul 2>nul || goto nogh
where git >nul 2>nul || goto nogit
set CLONE=%TEMP%\toolbox_page_repo
if exist "%CLONE%" rmdir /s /q "%CLONE%"
gh repo clone "%REPO%" "%CLONE%" -- --depth 1
if errorlevel 1 goto failed
copy /y "github_page\site\README.md" "%CLONE%\README.md" >nul
if not exist "%CLONE%\docs\screenshots" mkdir "%CLONE%\docs\screenshots"
xcopy /y /q "github_page\site\docs\screenshots\*.png" "%CLONE%\docs\screenshots\" >nul 2>nul
git -C "%CLONE%" add README.md docs
git -C "%CLONE%" diff --cached --quiet && goto unchanged
git config --global user.name >nul 2>nul || git -C "%CLONE%" config user.name "Toolbox page"
git config --global user.email >nul 2>nul || git -C "%CLONE%" config user.email "toolbox-page@users.noreply.github.com"
git -C "%CLONE%" commit -m "Update the front page"
if errorlevel 1 goto failed
git -C "%CLONE%" push
if errorlevel 1 goto failed
rmdir /s /q "%CLONE%"
echo.
echo Done! The front page is live at https://github.com/%REPO%
goto done

:unchanged
echo The repository already has this page.
rmdir /s /q "%CLONE%"
goto done

:done
pause
exit /b 0

:norepo
echo Couldn't read UPDATE_REPO from toolbox_app\about.py. Run build.bat once first, it installs the libraries Toolbox needs.
pause
exit /b 1

:nopython
echo Python 3.11 or newer was not found. Install it from https://www.python.org/downloads/ and run build.bat once.
pause
exit /b 1

:nolibs
echo The libraries Toolbox needs are missing for %PY%. Run build.bat once (it installs them), then try again.
pause
exit /b 1

:nogh
echo The GitHub CLI ("gh") was not found. Install it from https://cli.github.com and run:  gh auth login
echo Or copy the files in github_page\site into your repository by hand.
pause
exit /b 1

:nogit
echo git was not found. Run install_git.bat (next to this file), then open a new window and try again.
pause
exit /b 1

:failed
echo.
echo Something went wrong. Scroll up to see the error.
pause
exit /b 1
