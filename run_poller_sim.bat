@echo off
rem Poller against the simulated JACE (config.sim.yaml, separate database data\sim.db).
cd /d "%~dp0"
set NIAGARA_MCP_CONFIG=%~dp0niagara_mcp\configs\config.sim.yaml
".venv\Scripts\python.exe" poller.py %*
pause
