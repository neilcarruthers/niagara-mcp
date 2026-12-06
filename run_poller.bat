@echo off
rem Runs the poller in this window so you can watch it. Ctrl+C stops it.
rem With several stations in config.yaml, name the one to poll:
rem     run_poller.bat plant        (same as: run_poller.bat --station plant)
rem Run one window (or one scheduled task) per station.
cd /d "%~dp0"
set "FIRST=%~1"
if not defined FIRST goto plain
if "%FIRST:~0,1%"=="-" goto plain
".venv\Scripts\python.exe" poller.py --station %*
pause
exit /b
:plain
".venv\Scripts\python.exe" poller.py %*
pause
