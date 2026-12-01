@echo off
rem Removes the __pycache__ folders in this folder (Python rebuilds them when Toolbox starts). Add --dry-run to only count.
cd /d "%~dp0"
where py >nul 2>nul && (py clean_cache.py %* & goto :done)
python clean_cache.py %*
:done
pause
