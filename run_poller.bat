@echo off
rem Runs the poller in this window so you can watch it. Ctrl+C stops it.
cd /d "%~dp0"
".venv\Scripts\python.exe" poller.py %*
pause
