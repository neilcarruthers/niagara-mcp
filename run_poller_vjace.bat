@echo off
rem Poller against the virtual JACE (config.vjace.yaml, separate database data\vjace.db).
cd /d "%~dp0"
set NIAGARA_MCP_CONFIG=%~dp0niagara_mcp\configs\config.vjace.yaml
".venv\Scripts\python.exe" poller.py %*
pause
