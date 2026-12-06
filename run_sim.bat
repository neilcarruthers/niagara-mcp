@echo off
rem Simulated JACE on 127.0.0.1:47809. Leave this window open, then run run_poller_sim.bat.
cd /d "%~dp0"
".venv\Scripts\python.exe" sim_jace.py
pause
