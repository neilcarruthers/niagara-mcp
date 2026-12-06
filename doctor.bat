@echo off
rem Checks every layer of the setup (Python, config, poller, station, Claude Desktop)
rem and says how to fix anything that is wrong.  doctor.bat --offline skips the network.
cd /d "%~dp0"
".venv\Scripts\python.exe" niagara_setup.py doctor %*
pause
