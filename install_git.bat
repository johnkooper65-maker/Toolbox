@echo off
setlocal
title Install Git for Toolbox
echo.
echo  This installs Git for Windows (needed by make_github_page.bat).
echo.

where git >nul 2>nul
if not errorlevel 1 (
    echo  Git is already installed:
    git --version
    goto :done
)
if exist "%ProgramFiles%\Git\cmd\git.exe" (
    echo  Git is already installed in "%ProgramFiles%\Git".
    echo  Close this window and open a new one so Windows finds it.
    goto :done
)

rem ---- 1: winget (built into Windows 10/11)
where winget >nul 2>nul
if not errorlevel 1 (
    echo  Installing with winget...
    winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements
    if not errorlevel 1 goto :installed
    echo  winget did not finish. Trying a direct download instead...
    echo.
)

rem ---- 2: download the installer from the Git for Windows project page on GitHub
echo  Downloading the Git installer...
set "GITEXE=%TEMP%\git-installer.exe"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12;" ^
  "$r=Invoke-RestMethod 'https://api.github.com/repos/git-for-windows/git/releases/latest' -Headers @{'User-Agent'='toolbox'};" ^
  "$a=$r.assets | Where-Object { $_.name -like '*-64-bit.exe' } | Select-Object -First 1;" ^
  "Invoke-WebRequest $a.browser_download_url -OutFile $env:TEMP\git-installer.exe"
if errorlevel 1 goto :manual
if not exist "%GITEXE%" goto :manual
echo  Installing (this takes a minute)...
"%GITEXE%" /VERYSILENT /NORESTART /SP-
if errorlevel 1 goto :manual
del "%GITEXE%" >nul 2>nul
goto :installed

:manual
echo.
echo  Could not install Git automatically.
echo  Opening the download page - run the installer there and keep the default options.
start "" "https://git-scm.com/download/win"
goto :done

:installed
echo.
echo  Git is installed.
echo  Close this window and open a new one (or just run make_github_page.bat again),
echo  so Windows picks up the new Git.

:done
echo.
pause
