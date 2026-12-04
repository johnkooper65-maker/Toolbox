@echo off
setlocal
cd /d "%~dp0"
rem ============================================================================
rem  Builds  dist\Toolbox Setup.exe  - the file you share with other people (fresh installs) - and a small
rem  "Toolbox Update from <earlier version>.exe" that installed copies of that version update with.
rem  They just double-click it: a normal installer with a progress bar. They do not
rem  need Python, and no command window appears on their PC.
rem  (Only YOU run this file, once per new version.)
rem ============================================================================

rem The libraries need Python 3.11 or newer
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
%PY% --version

rem  Usage:  make_installer.bat            normal build (skips everything that is already up to date)
rem          make_installer.bat upgrade    also updates the libraries (do this now and then, e.g. for a newer yt-dlp)
rem          make_installer.bat clean      upgrade + throw away every cached build step and redo all of it
set "ST=%CD%\staging"
set "FORCE="
set "CLEAN="
if /i "%~1"=="upgrade" set FORCE=1
if /i "%~1"=="clean" set FORCE=1
if /i "%~1"=="clean" set CLEAN=--clean
if not exist staging mkdir staging

rem --- libraries: only installed when they are not installed yet (no network check on a normal build)
set NEEDPIP=1
if not defined FORCE (
  %PY% installer\build_helper.py deps requirements.txt "%ST%\deps.stamp" && set NEEDPIP=
)
if defined NEEDPIP (
  echo [0/5] Installing libraries...
  %PY% -m pip install --upgrade -r requirements.txt
  if errorlevel 1 goto pipfail
  %PY% installer\build_helper.py mark-deps requirements.txt "%ST%\deps.stamp"
) else (
  echo [0/5] Libraries are already installed - skipping the check.
)

for /f "delims=" %%i in ('%PY% -c "import deno;print(deno.find_deno_bin())"') do set DENO=%%i
if not exist "%DENO%" goto denofail

rem --- icon: only redrawn when its drawing code changed
set "ICO=%ST%\toolbox.ico"
if defined CLEAN del "%ST%\icon.stamp" 2>nul
%PY% installer\build_helper.py fresh "%ST%\icon.stamp" "%ICO%" toolbox_app\appicon.py installer\make_icon.py
if errorlevel 1 (
  %PY% installer\make_icon.py "%ICO%"
  if errorlevel 1 goto buildfail
  %PY% installer\build_helper.py mark "%ST%\icon.stamp" toolbox_app\appicon.py installer\make_icon.py
)


set "APPIN=main.py toolbox_app requirements.txt installer\build_helper.py"
if defined CLEAN del "%ST%\app.stamp" 2>nul
%PY% installer\build_helper.py fresh "%ST%\app.stamp" "%CD%\dist\Toolbox\Toolbox.exe" %APPIN%
if not errorlevel 1 (
  echo [1/5] The program has not changed since the last build - skipping.
  goto step2
)
del "%ST%\app.stamp" 2>nul
echo [1/5] Building the program (this takes a few minutes)...
%PY% -m PyInstaller --noconfirm %CLEAN% --onedir --windowed --name Toolbox --icon "%ICO%" --add-data "%ICO%;." --specpath "%ST%" --workpath "%ST%\work_app" --distpath "%CD%\dist" --collect-submodules toolbox_app --collect-all yt_dlp --collect-all yt_dlp_ejs --add-binary "%DENO%;." --add-data "%CD%\vendor;vendor" --collect-all imageio_ffmpeg --collect-all pymupdf --collect-all pdf2docx --collect-all py7zr --collect-all rarfile --collect-all Cryptodome --collect-all pyppmd --collect-all pybcj --collect-all inflate64 --collect-all multivolumefile --collect-all brotli --collect-all texttable --collect-all backports.zstd --collect-all mammoth --collect-all docx --collect-all openpyxl --collect-all markdown --collect-all pillow_heif --collect-all pyaudiowpatch --collect-all mcstatus --collect-submodules dns --collect-submodules pynput --collect-submodules pystray --collect-submodules cryptography --collect-submodules paramiko --collect-all nacl --collect-all bcrypt --collect-all oxipng --collect-all mozjpeg_lossless_optimization --collect-all curl_cffi --collect-submodules cffi --hidden-import _cffi_backend --hidden-import speedtest --hidden-import hid --hidden-import psutil --collect-all zxingcpp --collect-all tkinterdnd2 --collect-all pyvirtualcam --collect-all tkwry --collect-submodules win32com --hidden-import pythoncom --hidden-import pywintypes --hidden-import win32clipboard --hidden-import winerror --hidden-import win32com.shell.shell main.py
if errorlevel 1 goto buildfail
%PY% installer\build_helper.py mark "%ST%\app.stamp" %APPIN%

:step2
if defined CLEAN del "%ST%\uninst.stamp" 2>nul
%PY% installer\build_helper.py fresh "%ST%\uninst.stamp" "%ST%\uninst\Uninstall Toolbox.exe" installer toolbox_app\about.py toolbox_app\i18n.py toolbox_app\locales "%ICO%"
if not errorlevel 1 (
  echo [2/5] The uninstaller has not changed - skipping.
  goto step3
)
del "%ST%\uninst.stamp" 2>nul
echo [2/5] Building the uninstaller...
%PY% -m PyInstaller --noconfirm --onefile --windowed --name "Uninstall Toolbox" --icon "%ICO%" --add-data "%ICO%;." --paths "%CD%" --specpath "%ST%" --workpath "%ST%\work_un" --distpath "%ST%\uninst" installer\setup_app.py
if errorlevel 1 goto buildfail
%PY% installer\build_helper.py mark "%ST%\uninst.stamp" installer toolbox_app\about.py toolbox_app\i18n.py toolbox_app\locales "%ICO%"

:step3
echo [3/5] Packing the program for the installer...
%PY% installer\make_payload.py "%CD%\dist\Toolbox" "%ST%\uninst\Uninstall Toolbox.exe" "%ST%\payload.zip"
if errorlevel 1 goto buildfail

echo [4/5] Building the installer...
%PY% -m PyInstaller --noconfirm --onefile --windowed --name "Toolbox Setup" --icon "%ICO%" --add-data "%ICO%;." --add-data "%ST%\payload.zip;." --paths "%CD%" --specpath "%ST%" --workpath "%ST%\work_setup" --distpath "%CD%\dist" installer\setup_app.py
if errorlevel 1 goto buildfail

rem --- the small update file: only what changed since the newest earlier version (installed copies of that exact
rem     version download this instead of the whole installer)
for /f "delims=" %%i in ('%PY% -c "from toolbox_app.about import VERSION; print(VERSION)"') do set VER=%%i
set "UPDFILE="
echo [5/5] Building the small update file...
%PY% installer\make_payload.py seed "%CD%\.." "%ST%\manifests" %VER%
%PY% installer\make_payload.py delta "%CD%\dist\Toolbox" "%ST%\uninst\Uninstall Toolbox.exe" "%ST%\update_payload.zip" "%ST%\manifests" %VER%
set RC=%errorlevel%
if "%RC%"=="3" goto nodelta
if not "%RC%"=="0" goto buildfail
set /p FROMVER=<"%ST%\update_payload.from"
if not exist "%ST%\upd" mkdir "%ST%\upd"
copy /y "%ST%\update_payload.zip" "%ST%\upd\payload.zip" >nul
del "%CD%\dist\Toolbox Update from *.exe" 2>nul
del "%CD%\dist\Toolbox Update from *.json" 2>nul
%PY% -m PyInstaller --noconfirm --onefile --windowed --name "Toolbox Update from %FROMVER%" --icon "%ICO%" --add-data "%ICO%;." --add-data "%ST%\upd\payload.zip;." --paths "%CD%" --specpath "%ST%" --workpath "%ST%\work_update" --distpath "%CD%\dist" installer\setup_app.py
if errorlevel 1 goto buildfail
copy /y "%ST%\update_payload.json" "%CD%\dist\Toolbox Update from %FROMVER%.json" >nul
set "UPDFILE=dist\Toolbox Update from %FROMVER%.exe"
:nodelta
rem the list of this version's files, kept so the NEXT version can make its update file against it
%PY% installer\make_payload.py manifest "%CD%\dist\Toolbox" "%ST%\uninst\Uninstall Toolbox.exe" "%ST%\manifests\%VER%.json"
if errorlevel 1 goto buildfail

echo.
echo Done!  Files in the dist folder:
echo    dist\Toolbox Setup.exe          - the full installer (new installs)
if defined UPDFILE (
  echo    %UPDFILE%   - the small update file for installed copies of %FROMVER%
  echo    dist\Toolbox Update from %FROMVER%.json  - its file list ^(publish it with the others^)
) else (
  echo    ^(no small update file this time: there is no earlier built version to compare with^)
)
echo Run publish_release.bat to put them on GitHub.
pause
exit /b 0

:nopython
echo.
echo No Python 3.11 or newer was found. Install the latest Python from python.org
echo (tick "Add Python to PATH"), then run this file again.
pause
exit /b 1

:pipfail
echo.
echo Installing the libraries failed. Scroll up to see the error message.
pause
exit /b 1

:denofail
echo.
echo Could not find the Deno runtime that YouTube downloads need.
pause
exit /b 1

:buildfail
echo.
echo Building failed. Scroll up to see the error message.
pause
exit /b 1
