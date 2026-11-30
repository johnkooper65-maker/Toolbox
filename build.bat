@echo off
rem The libraries need Python 3.11 or newer - look for one (the "py" launcher can hold several)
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

if not exist staging mkdir staging
set NEEDPIP=1
if not "%~1"=="upgrade" (
  %PY% installer\build_helper.py deps requirements.txt "%CD%\staging\deps.stamp" && set NEEDPIP=
)
if defined NEEDPIP (
  echo Installing libraries...
  %PY% -m pip install --upgrade -r requirements.txt
  if errorlevel 1 goto pipfail
  %PY% installer\build_helper.py mark-deps requirements.txt "%CD%\staging\deps.stamp"
) else (
  echo Libraries are already installed - skipping the check. ^(build.bat upgrade updates them^)
)

for /f "delims=" %%i in ('%PY% -c "import deno;print(deno.find_deno_bin())"') do set DENO=%%i
if not exist "%DENO%" goto denofail

rem the embedded web view (textadventures games in the story reader) is optional: used only when pywebview is installed
set "WEBVIEW="
%PY% -c "import webview" 2>nul && set "WEBVIEW=--collect-all webview --collect-all clr_loader --collect-all pythonnet --hidden-import webview.platforms.edgechromium --hidden-import webview.platforms.winforms"

echo Building executable (this can take a few minutes)...
%PY% -m PyInstaller --onefile --windowed --name Toolbox --collect-all yt_dlp --collect-all yt_dlp_ejs --add-binary "%DENO%;." --collect-all imageio_ffmpeg --collect-all pymupdf --collect-all pdf2docx --collect-all py7zr --collect-all rarfile --collect-all Cryptodome --collect-all pyppmd --collect-all pybcj --collect-all inflate64 --collect-all multivolumefile --collect-all brotli --collect-all texttable --collect-all backports.zstd --collect-all mammoth --collect-all docx --collect-all openpyxl --collect-all markdown --collect-all pillow_heif --collect-all pyaudiowpatch --collect-all mcstatus --collect-submodules dns --collect-submodules pynput --collect-submodules pystray --collect-submodules cryptography --collect-submodules paramiko --collect-all nacl --collect-all bcrypt --collect-all oxipng --collect-all mozjpeg_lossless_optimization --collect-all curl_cffi --collect-submodules cffi --hidden-import _cffi_backend --hidden-import speedtest --hidden-import hid --hidden-import psutil --collect-all zxingcpp --collect-all tkinterdnd2 --collect-all pyvirtualcam --collect-submodules win32com --hidden-import pythoncom --hidden-import pywintypes --hidden-import win32clipboard --hidden-import winerror --hidden-import win32com.shell.shell %WEBVIEW% main.py
if errorlevel 1 goto buildfail

echo.
echo Done! Your program is in the dist folder: dist\Toolbox.exe
pause
exit /b 0

:nopython
echo.
echo No Python 3.11 or newer was found. Toolbox needs it (older versions like 3.9 can't install
echo the newest yt-dlp / YouTube support). Install the latest Python from python.org
echo (tick "Add Python to PATH"), then run build.bat again. Older Pythons can stay installed.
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
echo Building the program failed. Scroll up to see the error message.
pause
exit /b 1
