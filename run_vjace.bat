@echo off
rem Virtual JACE with field controllers on 127.0.0.1:47809 (docs\VIRTUAL_JACE.md). Leave this window open, then run run_poller_vjace.bat.
cd /d "%~dp0"
".venv\Scripts\python.exe" vjace.py %*
pause
